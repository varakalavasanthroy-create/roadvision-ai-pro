"""Stage a private, input-free Run 10G notebook and compare completed T4 results."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

PIN = "3b3f0934a4b13e2114ea7624dec2b0e0c0124b25e435e07c13859ba145eb1ef6"
NAME = "RoadVision_Glare_T4x2.ipynb"
TITLE = "RoadVision Run10G Glare T4x2 B7C5CEA"
SLUG = TITLE.lower().replace(" ", "-")
ARMS = ("control", "glare")


def stage(folder: Path, owner: str) -> None:

    if not re.fullmatch(r"[a-zA-Z0-9_-]{3,50}", owner):
        raise ValueError("Kaggle account name required")
    body = (Path(__file__).resolve().parents[1] / "notebooks" / NAME).read_bytes()
    if hashlib.sha256(body).hexdigest() != PIN:
        raise ValueError("Run 10G notebook differs from the reviewed revision")
    meta = dict(
        id=f"{owner}/{SLUG}",
        title=TITLE,
        code_file=NAME,
        language="python",
        kernel_type="notebook",
        is_private=True,
        enable_gpu=True,
        enable_internet=True,
        dataset_sources=[],
        competition_sources=[],
        kernel_sources=[],
        model_sources=[],
    )
    folder.mkdir(mode=0o700, exist_ok=False)
    (folder / NAME).write_bytes(body)
    (folder / "kernel-metadata.json").write_text(json.dumps(meta, indent=2))


def compare(report: dict[str, Any], audit: dict[str, Any]) -> dict[str, Any]:
    """Never score a small CPU rehearsal, a single arm or mismatched denominators."""
    mode = "SYNTHETIC_GLARE_ONLY"
    arms = report["models"]
    if (
        report["scope"] != mode
        or audit["mode"] != mode
        or audit["public_images"] != 0
        or report["baseline_loaded"] is not False
        or audit["baseline_loaded"] is not False
        or report["release"] != "EXPERIMENTAL_ONLY"
        or set(arms) != set(ARMS)
        or [audit["splits"][s]["per_class"] for s in ("train", "calibration", "evaluation")]
        != [180, 30, 120]
        or arms["control"]["initial_sha256"] != arms["glare"]["initial_sha256"]
        or audit["training"]["control"]["positives_sha256"]
        != audit["training"]["glare"]["positives_sha256"]
        or audit["training"]["control"]["sha256"] == audit["training"]["glare"]["sha256"]
    ):
        raise ValueError("unmatched experiments or unexpected data")
    result: dict[str, Any] = {}
    for index, arm in enumerate(ARMS):
        r = arms[arm]
        selected = audit["training"][arm]
        if (
            r["model"] != arm
            or r["scope"] != mode
            or r["epochs"] != 24
            or r["architecture"] != "YOLOX-S"
            or r["initialization"] != "scratch"
            or r["device"] != "cuda"
            or "T4" not in str(r["gpu"])
            or r["gpu_index"] != str(index)
            or r["run_sha256"] != report["run_sha256"]
            or not isinstance(r["onnx"], dict)
            or selected["empty_condition"] != ("clear", "glare")[index]
            or selected["unique_frames"] != 1260
            or selected["empty_frames"] != 180
            or r["data"] != dict(audit["splits"], train=selected)
        ):
            raise ValueError("incomplete T4 run")
        d = r["test"]["diagnostics"]
        empty = d["empty"]["glare"]
        people = d["pedestrian"]
        hits = d["pedestrian_hits"]
        any_alerts = empty["any_alerts"]
        p_alerts = empty["pedestrian_alerts"]
        if (
            d["confidence"] != 0.25
            or d["iou"] != 0.5
            or d["pedestrian_frames"] != 120
            or empty["frames"] != 120
            or set(people) != {"clear", "fog", "rain", "night", "glare"}
            or any(
                v["frames"] != 24 or type(v["hits"]) is not int or not 0 <= v["hits"] <= 24
                for v in people.values()
            )
            or any(type(n) is not int for n in (hits, any_alerts, p_alerts))
            or hits != sum(v["hits"] for v in people.values())
            or not 0 <= p_alerts <= any_alerts <= 120
        ):
            raise ValueError("invalid held-out counts")
        result[arm] = dict(
            hits=hits,
            recall_pct=100 * hits / 120,
            glare_hits=people["glare"]["hits"],
            empty_glare_alerts=any_alerts,
            empty_glare_pedestrian_alerts=p_alerts,
        )
    result["glare_minus_control"] = {
        k: result["glare"][k] - v for k, v in result["control"].items()
    }
    return result


def submit(api: Any, folder: Path, owner: str) -> str:
    """Create one new private notebook. Never retry an ambiguous submission automatically."""
    if api.config_values.get(api.CONFIG_NAME_USER) != owner:
        raise ValueError("Kaggle account mismatch")
    ref = f"{owner}/{SLUG}"
    rows = api.kernels_list(mine=True, search="roadvision", page_size=200)
    if (
        rows is None
        or len(rows) >= 200
        or any(not row or "glare" in row.ref.lower() or "run10g" in row.ref.lower() for row in rows)
    ):
        raise ValueError("inspect existing RoadVision jobs before submitting")
    try:
        api.kernels_status(ref)
    except Exception as exc:
        if getattr(getattr(exc, "response", None), "status_code", None) != 404:
            raise
    else:
        raise FileExistsError("notebook already exists")
    # This folder also serves as a local interlock if the API is interrupted.
    stage(folder, owner)
    result = api.kernels_push(str(folder), acc="NvidiaTeslaT4")
    if not result or result.error or not result.versionNumber:
        raise RuntimeError("Kaggle did not confirm submission")
    return f"{ref}/{int(result.versionNumber)}"


def watch(api: Any, ref: str, dest: Path) -> dict[str, Any]:
    """Restrict output to count reports. Never return raw notebook logs or download weights."""
    import time
    from tempfile import TemporaryDirectory

    if not re.fullmatch(r"[a-zA-Z0-9_-]{3,50}/" + SLUG + r"/[1-9][0-9]*", ref):
        raise ValueError("expected an exact Run 10G version")
    if api.config_values.get(api.CONFIG_NAME_USER) != ref.split("/")[0]:
        raise ValueError("Kaggle account mismatch")
    while True:
        state = api.kernels_status(ref).status.name
        if state == "COMPLETE":
            break
        if state not in {"QUEUED", "NEW_SCRIPT", "RUNNING"}:
            raise RuntimeError("Kaggle session failed or cancelled")
        progress: dict[str, int] = {}
        if state == "RUNNING":
            logs = api.kernels_logs(ref) or ""
            for arm, n in re.findall(r"\b(control|glare)\s+(\d{1,2})\s+loss\b", logs):
                progress[arm] = max(progress.get(arm, 0), int(n))
        print(json.dumps({"state": state, "epochs_observed": progress}), flush=True)
        time.sleep(45)
    dest.mkdir(mode=0o700, exist_ok=False)
    # The CLI also writes a raw session log even with a file filter.
    with TemporaryDirectory(dir=dest) as tmp:
        api.kernels_output(
            ref,
            tmp,
            file_pattern=r"^roadvision_run10g/(comparison|data_audit|sha256)\.json$",
            quiet=True,
        )
        output = Path(tmp) / "roadvision_run10g"
        hashes = json.loads((output / "sha256.json").read_bytes())
        checked = []
        for name in ("comparison.json", "data_audit.json"):
            data = (output / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != hashes[name]:
                raise ValueError("Kaggle report digest mismatch")
            checked.append(json.loads(data))
        result = compare(checked[0], checked[1])
        for name in ("comparison.json", "data_audit.json", "sha256.json"):
            (output / name).rename(dest / name)
        return result


def online(args: argparse.Namespace) -> None:
    from contextlib import redirect_stderr, redirect_stdout
    from importlib import import_module
    from io import StringIO

    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            api = import_module("kaggle").api
            if not api.config_values.get(api.CONFIG_NAME_USER):
                raise PermissionError("authenticate using the Kaggle CLI")
            ref = submit(api, args.folder, args.owner) if args.action == "submit" else args.ref
        print("Kaggle version", ref, flush=True)
        if args.action == "watch":
            print(json.dumps(watch(api, ref, args.folder), indent=2))
    except (Exception, SystemExit) as exc:
        raise SystemExit(
            f"Kaggle {args.action} stopped ({type(exc).__name__}). Check CLI sign-in, account and existing versions before retrying."
        ) from None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("stage")
    p.add_argument("folder", type=Path)
    p.add_argument("owner")
    p = sub.add_parser("submit")
    p.add_argument("folder", type=Path)
    p.add_argument("owner")
    p = sub.add_parser("watch")
    p.add_argument("folder", type=Path)
    p.add_argument("ref")
    p = sub.add_parser("compare")
    p.add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.action in {"submit", "watch"}:
        online(args)
    elif args.action == "stage":
        stage(args.folder, args.owner)
    else:
        print(
            json.dumps(
                compare(
                    json.loads((args.folder / "comparison.json").read_bytes()),
                    json.loads((args.folder / "data_audit.json").read_bytes()),
                ),
                indent=2,
            )
        )
