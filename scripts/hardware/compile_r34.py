"""Compile only reviewed R34 inputs and measure held-out accuracy on a real Hailo device."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from time import perf_counter_ns
from typing import Any

import yaml
from PIL import Image

from ml.training.r34 import FILES, PRIMARY, REV, static_check
from ml.training.r34_data import fleet
from ml.training.r34_train import recall
from ml.training.synthetic import CLASSES, ROOT, Row, digest
from pod.bench import edge
from scripts.hardware.indian_data import example, replay_review


def verify_pack(folder: Path, model: Path, recipe: Path, pin: str) -> Row:
    data: Row = json.loads((folder / "manifest.json").read_bytes())
    records = data["records"]
    files = {f.name for f in (folder / "png").iterdir()}
    if (
        data["graph_sha256"] != digest(model.read_bytes())
        or data["recipe_sha256"] != digest(recipe.read_bytes())
        or data["registry_sha256"] != pin
        or (data["dfc"], data["model_zoo"]) != ("3.34.0", "2.20.0")
        or {r["source"] for r in records} != {"indian", "glare", "fog"}
        or len(set(r["sha256"] for r in records)) != len(records)
        or files != {r["file"] for r in records}
    ):
        raise ValueError("calibration or recipe mismatch")
    for r in records:
        p = folder / "png" / r["file"]
        if p.is_symlink() or digest(p.read_bytes()) != r["sha256"]:
            raise ValueError("changed calibration pixels")
        with Image.open(p) as im:
            if im.size != (640, 640) or im.mode != "RGB":
                raise ValueError("640 RGB required")
            im.verify()
    return data


def measure(engine: edge.Engine, rows: list[Row]) -> Row:
    results = []
    times = []
    for row in rows:
        if row["split"] != "evaluation" or row["source"] != "proprietary_fleet":
            raise ValueError("holdout only")
        image, _ = example(row)
        try:
            start = perf_counter_ns()
            boxes = edge.detect(image, edge.R34, engine)
            times.append((perf_counter_ns() - start) / 1e6)
            results.append(
                [
                    [*(z / 640 for z in b.xyxy), b.score, float(CLASSES.index(b.label))]
                    for b in boxes
                ]
            )
        finally:
            image.fill(0)
    stats = recall(rows, results)
    if not all(stats["targets"]):
        raise ValueError("missing evaluation class")
    mean = sum(times) / len(times)
    return dict(**stats, mean_ms=mean, fps=1000 / mean, max_ms=max(times))


def validate_export(report: bytes, graph_sha: str) -> None:
    """Bind the independently reviewed report to the full FP32 export contract."""
    proof = json.loads(report)

    def six_matches(rows: object) -> bool:
        return (
            isinstance(rows, list)
            and len(rows) == 6
            and all(isinstance(row, dict) and row.get("raw_allclose") is True for row in rows)
        )

    if (
        not isinstance(proof, dict)
        or not isinstance(proof.get("static_check"), dict)
        or proof["static_check"].get("sha256") != graph_sha
        or proof.get("primary") != PRIMARY
        or proof.get("revision") != REV
        or proof.get("source_sha256") != FILES
        or proof.get("classes") != list(CLASSES)
        or proof.get("mode") != "ACCELERATOR_CANDIDATE"
        or proof.get("ort_optimizations") != "ORT_DISABLE_ALL"
        or proof.get("raw_tensor_parity_frames") != 6
        or not six_matches(proof.get("prediction_parity"))
        or not six_matches(proof.get("cpu_oracle_parity"))
    ):
        raise ValueError("exact deployment graph parity required")


def execute(a: argparse.Namespace) -> dict[str, Any]:
    m = yaml.safe_load((ROOT / "deploy/hailo/r34vd_calib_manifest.yaml").read_bytes())
    if m["model"] != PRIMARY or m["precision"] != "INT8" or m["arch"] != "hailo8l":
        raise ValueError("unexpected target")
    graph = static_check(a.model)
    command = [
        sys.executable,
        str(ROOT / "tools/run10c/hailo8l.py"),
        str(a.model),
        "--zoo",
        str(a.zoo),
    ]
    if a.check_inputs:
        subprocess.run([*command, "--check-inputs"], check=True)
        return graph
    if not all(
        (a.recipe, a.pack, a.pin, a.data, a.registry, a.approval, a.out, a.heads, a.export_report)
    ):
        raise ValueError("complete D4, recipe, calibration, heads and holdout inputs required")
    pack = verify_pack(a.pack, a.model, a.recipe, a.pin)
    from datasets.commercial.public_detection import original_review

    records = original_review(a.registry.read_bytes(), a.pin)
    report = a.export_report.read_bytes()
    validate_export(report, graph["sha256"])
    approval = digest(a.approval.read_bytes())
    if any(
        g.get("hef_approval_sha256") != approval
        or g.get("int8_calibration") is not True
        or g.get("export_report_sha256") != digest(report)
        or g.get("calibration_records_sha256")
        != digest(json.dumps(pack["records"], sort_keys=True, separators=(",", ":")).encode())
        for g in records.values()
    ):
        raise ValueError("missing exact compilation review")
    replay_review(a.registry, a.pin, "int8_calibration", pack["replay_sha256"])
    replay = next(iter(records.values()))["synthetic_replay"]["mixed_training"]
    parts = fleet(a.data, a.registry, a.pin, replay, set())
    if {r["sha"] for r in parts["calibration"]} != {
        r["input_sha256"] for r in pack["records"] if r["source"] == "indian"
    }:
        raise ValueError("calibration split drift")
    subprocess.run(
        [
            *command,
            "--recipe",
            str(a.recipe),
            "--calib",
            str(a.pack / "png"),
            "--compile",
            "--out",
            str(a.out),
            "--approval",
            str(a.approval),
        ],
        check=True,
    )
    (hef,) = a.out.glob("*.hef")
    sha = digest(hef.read_bytes())
    baseline = measure(edge.onnx(a.model, graph["sha256"], edge.R34), parts["evaluation"])
    with edge.hef(hef, sha, edge.R34, a.heads) as infer:
        quant = measure(infer, parts["evaluation"])
    ok = (
        quant["mean_ms"] < 30
        and quant["fps"] >= 25
        and quant["extras"] <= baseline["extras"]
        and all(x >= y > 0 for x, y in zip(quant["hits"], baseline["hits"], strict=True))
    )
    result = dict(
        onnx=baseline, hef=quant, hef_sha256=sha, screen_passed=ok, status="PHYSICAL_GATE_OPEN"
    )
    (a.out / "verification.json").write_text(json.dumps(result, indent=2))
    if not ok:
        raise RuntimeError("throughput or held-out regression")
    return result


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("model", "zoo", "recipe", "pack", "registry", "approval", "out", "data"):
        p.add_argument("--" + k, type=Path, required=k in {"model", "zoo"})
    p.add_argument("--check-inputs", action="store_true")
    p.add_argument("--pin")
    p.add_argument("--export-report", type=Path)
    p.add_argument("--heads", nargs=2)
    print(json.dumps(execute(p.parse_args())))


if __name__ == "__main__":
    main()
