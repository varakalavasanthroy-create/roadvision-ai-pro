"""Run from the checkout root with python -m ml.training.roadvision_train_pipeline."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

from scripts.check_license_firewall import guard_training_source, scan, training_self_test

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "build/run10b"
LOCK = ROOT / "ml/training/sources.lock.json"
SOURCES = frozenset(
    [
        "lyuwenyu/RT-DETR",
        "roboflow/rf-detr",
        "Megvii-BaseDetection/YOLOX",
        "roboflow/trackers",
        "cfzd/Ultra-Fast-Lane-Detection",
        "Turoad/lanedet",
        "lucastabelini/LaneATT",
        "hailo-ai/hailo_model_zoo",
        "carla-simulator/carla",
    ]
)
WEIGHTS = frozenset(
    [
        "PekingU/rtdetr_v2_r18vd",
        "PekingU/rtdetr_v2_r50vd",
        "depth-anything/Depth-Anything-V2-Small-hf",
    ]
)


def preflight() -> None:
    print(f"Rejected {training_self_test()} prohibited aliases. Positive controls passed.")
    errors = scan(ROOT, strict=True)
    if errors:
        raise ValueError(errors)


def approved(row: dict[str, Any]) -> None:
    name = row["name"]
    guard_training_source(name)
    if row["license"] not in {"Apache-2.0", "MIT"} or not re.fullmatch(
        "[a-f0-9]{40}", row["revision"]
    ):
        raise ValueError("missing grant or pinned revision")
    if (
        name in SOURCES
        and row["scope"] == "CODE_ONLY"
        and row["kind"] == "source"
        and (name != "hailo-ai/hailo_model_zoo" or row["ref"] == "v2.20.0")
    ):
        return
    if (
        name in WEIGHTS
        and row["scope"] == "LOCAL_EVALUATION_ONLY"
        and row["kind"] == "weights"
        and set(row["files"]) == {"model.safetensors", "config.json", "preprocessor_config.json"}
    ):
        return
    raise ValueError("source outside approved scope")


def pins() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = json.loads(LOCK.read_text())["sources"]
    return rows


def safe_directory(path: Path) -> Path:
    if (
        not path.is_relative_to(OUT)
        or path.resolve() != path
        or not OUT.resolve().is_relative_to(ROOT)
    ):
        raise ValueError("unexpected cache path")
    path.mkdir(parents=True, exist_ok=True)
    return path


def clone(row: dict[str, Any]) -> None:
    approved(row)
    name, rev = row["name"], row["revision"]
    remote = "https://github.com/" + name + ".git"
    folder = safe_directory(OUT / "code" / name)

    def git(*args: str) -> str:
        return subprocess.check_output(
            ["git", "-C", str(folder), *args],
            text=True,
            env={**os.environ, "GIT_LFS_SKIP_SMUDGE": "1", "GIT_TERMINAL_PROMPT": "0"},
        ).strip()

    if not (folder / ".git").exists():
        git("init", "-q")
        git("remote", "add", "origin", remote)
    if git("remote", "get-url", "origin") != remote:
        raise ValueError("unexpected origin")
    if not (folder / ".git/index").exists():
        git("fetch", "--quiet", "--no-tags", "--depth=1", "--filter=blob:none", "origin", rev)
        # No dataset archives, binaries, submodules, weights or notebook execution.
        git(
            "sparse-checkout",
            "set",
            "--no-cone",
            "/LICENSE*",
            "/README*",
            "*.py",
            "!**/datasets/**",
            "!**/data/**",
            "!**/examples/**",
            "!**/tests/**",
        )
        git("checkout", "--quiet", "--detach", rev)
    if git("rev-parse", "HEAD") != rev or git("status", "--porcelain"):
        raise ValueError(f"unreviewed revision in {folder}")
    license_file = folder / Path(row["license_url"]).name
    content = license_file.read_bytes().replace(b"\r\n", b"\n")
    if (
        hashlib.sha256(git_bytes(folder, rev, license_file.name, content)).hexdigest()
        != row["license_sha256"]
    ):
        raise ValueError("license mismatch")


def git_bytes(folder: Path, rev: str, name: str, content: bytes) -> bytes:
    original = subprocess.check_output(["git", "-C", str(folder), "show", f"{rev}:{name}"])
    if original.replace(b"\r\n", b"\n") != content:
        raise ValueError("modified grant")
    return original


def verify_blob(path: Path, pin: dict[str, Any]) -> None:
    if path.is_symlink() or path.stat().st_size != pin["bytes"]:
        raise ValueError("file size or path changed")
    if "sha256" in pin:
        with path.open("rb") as handle:
            actual = hashlib.file_digest(handle, "sha256").hexdigest()
        if actual != pin["sha256"]:
            raise ValueError("model digest mismatch")
    else:
        # Reconstruct the public Git object ID for small configuration files.
        data = path.read_bytes()
        if (
            hashlib.sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False).hexdigest()
            != pin["git_blob"]
        ):
            raise ValueError("config differs from pinned Git blob")


def pull(row: dict[str, Any]) -> None:
    approved(row)
    name, rev = row["name"], row["revision"]
    folder = safe_directory(OUT / "hf" / name)
    for file, pin in sorted(row["files"].items()):
        path = folder / file
        if not path.exists():
            url = f"https://huggingface.co/{name}/resolve/{rev}/{file}"
            with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmpfile:
                tmp = Path(tmpfile.name)
            try:
                with urllib.request.urlopen(url, timeout=100) as r, tmp.open("wb") as stream:
                    while block := r.read(1024 * 1024):
                        stream.write(block)
                        if stream.tell() > pin["bytes"]:
                            raise ValueError("oversized response")
                verify_blob(tmp, pin)
                tmp.replace(path)
            finally:
                tmp.unlink(missing_ok=True)
        verify_blob(path, pin)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    for option in (
        "check-firewall",
        "clone-repos",
        "pull-hf",
        "train-rtdetr",
        "train-yolox",
        "export-onnx",
    ):
        p.add_argument("--" + option, action="store_true")
    p.add_argument("--release", help="Independently reviewed release ID. Omit for trace fixtures.")
    p.add_argument("--epochs", type=int, default=2)
    p.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    p.add_argument("--size", type=int, default=256)
    args = p.parse_args()
    preflight()
    failed = []
    for row in pins():
        if (row["kind"] == "source" and args.clone_repos) or (
            row["kind"] == "weights" and args.pull_hf
        ):
            if row["scope"].startswith("HOLD"):
                print("HELD", row["name"])
                continue
            try:
                (clone if row["kind"] == "source" else pull)(row)
                print("VERIFIED", row["name"], row["revision"], flush=True)
            except (OSError, ValueError, subprocess.CalledProcessError) as exc:
                print("BLOCKED", row["name"], str(exc)[:160], flush=True)
                failed.append(row["name"])
    if failed:
        raise SystemExit(f"Unverified resources: {failed}")
    if args.train_rtdetr or args.train_yolox or args.export_onnx:
        if args.train_rtdetr == args.train_yolox:
            p.error("select one training architecture for this run")
        from ml.training.detector import run

        run(args)


if __name__ == "__main__":
    main()
