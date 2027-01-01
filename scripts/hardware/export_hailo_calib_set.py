"""Offline DFC 3.34.0 handoff. No compilation, installation or release approval."""

import argparse
import json
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from ml.training import glare
from ml.training.synthetic import ROOT, digest
from pod.bench.edge import allowed_path
from scripts.hardware.indian_data import example, replay_review, reviewed

SDK = "BLOCKED_SDK_UNAVAILABLE"


def _pack(
    rows: list[dict[str, Any]], out: Path, model: Path, recipe: Path, registry_pin: str
) -> dict[str, Any]:
    """Calibration partition only. The CLI reviews the source registry before calling this."""
    if (
        out.exists()
        or out.is_symlink()
        or not rows
        or any(r["split"] != "calibration" or "condition" in r for r in rows)
    ):
        raise ValueError("fresh destination and real calibration split required")
    allowed_path(model)
    allowed_path(recipe)
    model_pin = digest(model.read_bytes())
    recipe_pin = digest(recipe.read_bytes())
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        base = Path(temp).resolve()
        stage = base / "pack"
        pictures = stage / "png"
        tensors = stage / "normalized"
        pictures.mkdir(parents=True)
        tensors.mkdir()
        cache = base / "synth"
        audit = glare.prepare(cache, [5, 10, 5])
        synthetic = glare.select(cache, audit, "glare")["calibration"]
        items = [("indian", r) for r in rows] + [
            (r["condition"], r) for r in synthetic if r["condition"] in ("fog", "glare")
        ]
        if {k for k, _ in items} != {"indian", "glare", "fog"}:
            raise ValueError("missing representative stratum")
        hashes: set[str] = set()
        records = []
        for i, (name, row) in enumerate(items):
            rgb, _ = example(row)
            raw = digest(rgb.tobytes())
            if raw in hashes:
                raise ValueError("duplicate calibration frame")
            hashes.add(raw)
            key = f"{i:06d}_{name}"
            png = pictures / (key + ".png")
            array = tensors / (key + ".npy")
            Image.fromarray(rgb).save(png)
            np.save(array, rgb.astype(np.float32) / np.float32(255), allow_pickle=False)
            records.append(
                dict(
                    source=name,
                    input_sha256=row["sha"],
                    file=png.name,
                    sha256=digest(png.read_bytes()),
                    normalized_sha256=digest(array.read_bytes()),
                )
            )
        command = [
            "hailomz",
            "compile",
            "--yaml",
            str(recipe.resolve()),
            "--ckpt",
            str(model.resolve()),
            "--calib-path",
            str(out.resolve() / "png"),
            "--hw-arch",
            "hailo8l",
        ]
        result = dict(
            hef=SDK,
            physical="PHYSICAL_GATE_OPEN",
            model_zoo="2.20.0",
            dfc="3.34.0",
            graph_sha256=model_pin,
            recipe_sha256=recipe_pin,
            registry_sha256=registry_pin,
            replay_sha256=audit["index_sha256"],
            normalized="HWC RGB float32 640x640 [0,1]",
            records=records,
            **{"compile_after_independent_review": shlex.join(command)},
        )
        (stage / "manifest.json").write_text(json.dumps(result, indent=2))
        stage.rename(out)
    return result


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "registry", "out", "model", "recipe", "zoo"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--pin", required=True)
    p.add_argument("--model-sha256", required=True)
    p.add_argument("--recipe-sha256", required=True)
    p.add_argument("--fleet",action="store_true")
    a = p.parse_args()
    if a.fleet:
        from datasets.commercial.public_detection import original_review
        from ml.training.r34_data import fleet
        records=original_review(a.registry.read_bytes(),a.pin)
        if not all(g.get("int8_calibration") is True for g in records.values()):
            raise ValueError("fleet calibration not granted")
        replay=next(iter(records.values()))["synthetic_replay"]["mixed_training"]
        rows=fleet(a.data,a.registry,a.pin,replay,set())["calibration"]
    else:
        rows = reviewed(a.data, a.registry, a.pin, purpose="int8_calibration")["calibration"]
    for path, sha in ((a.model, a.model_sha256), (a.recipe, a.recipe_sha256)):
        allowed_path(path)
        if digest(path.read_bytes()) != sha:
            raise ValueError("changed model or recipe")
    if subprocess.check_output(["git", "-C", a.zoo, "status", "--porcelain"]):
        p.error("clean model zoo required")
    with tempfile.TemporaryDirectory(dir=a.out.parent) as tmp:
        pending = Path(tmp) / "package"
        record = _pack(rows, pending, a.model, a.recipe, a.pin)
        replay_review(a.registry, a.pin, "int8_calibration", record["replay_sha256"])
        result = subprocess.check_output(
            [
                sys.executable,
                ROOT / "tools/run10c/hailo8l.py",
                a.model,
                "--zoo",
                a.zoo,
                "--recipe",
                a.recipe,
                "--calib",
                pending / "png",
                "--dry-run",
            ],
            text=True,
        )
        if record["compile_after_independent_review"] != result.strip().splitlines()[-1]:
            raise ValueError("compiler command drift")
        if a.out.exists() or a.out.is_symlink():
            p.error("fresh output required")
        cmd = shlex.split(record["compile_after_independent_review"])
        cmd[cmd.index("--calib-path") + 1] = str(a.out.resolve() / "png")
        record["compile_after_independent_review"] = shlex.join(cmd)
        (pending / "manifest.json").write_text(json.dumps(record, indent=2))
        pending.rename(a.out)
    print(SDK, shlex.join(cmd), sep="\n")


if __name__ == "__main__":
    main()
