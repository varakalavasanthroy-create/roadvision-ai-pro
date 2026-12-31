"""R34VD transfer preflight and legacy synthetic comparisons. No deployment approvals."""

import argparse
import ast
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from datasets.pipelines.split_validator import validate_splits
from ml.training import glare
from ml.training.roadvision_train_pipeline import approved, pins, preflight
from ml.training.synthetic import CLASSES, ROOT
from pod.bench.edge import NAMES, SIDE, Engine, detect, onnx, ontology, synthetic_export
from pod.dpdp_anonymizer import (
    Image,
    LoggingConsent,
    RedactionResult,
    RegionDetector,
    redact_for_logging,
)
from scripts import build_glare_notebook, build_road_notebook


def preview(frame: Image, consent: LoggingConsent, now: int, detector: RegionDetector) -> Image:
    """In-memory shadow review only. Even a redacted preview is ineligible for training."""

    def strict(frame: Image) -> RedactionResult:
        result = detector(frame)
        if result.confident is not True:
            raise ValueError("redaction uncertainty")
        return result

    result = redact_for_logging(frame, consent, now, strict)
    if result is None or not consent.permits(now):
        raise ValueError("D4 preview denied")
    return result


def notebook(mode: str) -> dict[str, Any]:
    if mode not in ("pair", "glare"):
        raise ValueError("no external datasets")
    ontology()
    for name in (
        "Megvii-BaseDetection/YOLOX",
        "PekingU/rtdetr_v2_r18vd",
        "hailo-ai/hailo_model_zoo",
    ):
        approved(next(r for r in pins() if r["name"] == name))
    nb = build_glare_notebook.render() if mode == "glare" else build_road_notebook.render()
    for cell in nb["cells"]:
        code = "".join(cell["source"])
        if cell["id"] == "settings":
            if mode == "pair":
                code = (
                    code[: code.index("MODE =")]
                    + """MODE = "SYNTHETIC"
DATA = REGISTRY = REGISTRY_SHA256 = REVIEWED_COMMIT = ""
REF = "1344d762dc19e08fc399af9d4dfc282ccb6475cb"
EPOCHS, SIZE, COUNTS = 1, 640, [24, 6, 6]
BATCH = {"yolox-s": 4, "rtdetr-r18vd": 2}
AMP, SEED, TRIALS = True, 42, 100
OUTPUT = Path("/kaggle/working/roadvision_pair640")
if MODE != "SYNTHETIC" or any((DATA,REGISTRY,REGISTRY_SHA256,REVIEWED_COMMIT)):
    raise ValueError("External releases disabled")
if OUTPUT.with_suffix(".zip").exists():
    raise FileExistsError("Preserve existing archive")
"""
                    + code[code.index("if OUTPUT.exists()") :]
                )
            else:
                code = (
                    code.replace("SIZE = 384", "SIZE = 640")
                    .replace("BATCH = 16", "BATCH = 4")
                    .replace("roadvision_run10g", "roadvision_glare640")
                )
        if cell["id"] == "install":
            # Use Kaggle's existing image processing backend. Do not add FFmpeg/GStreamer wheels.
            code = code.replace('        "opencv-python-headless>=4.10",\n', "").replace(
                "import torch, torchvision", "import cv2, torch, torchvision"
            )
        if mode == "pair" and cell["cell_type"] == "markdown":
            notes = {
                "welcome": "# RoadVision · 640 × 640 synthetic detector comparison\n\nPrivate Kaggle T4 ×2 with Internet enabled. YOLOX-S and RT-DETRv2-R18VD start from scratch. Keep all inputs, weights and secrets detached.",
                "data-policy": "## Scope\n\nSynthetic smoke test only. Public releases and fleet data stay disabled. Preserve the original 109/120 checkpoint.",
                "install-notes": "## Verify both GPUs, pinned source and architecture config",
                "data-notes": "## Verify synthetic inventory and independent groups",
                "worker-notes": "## Train and export one model on each T4",
                "results-notes": "## Inspect synthetic metrics and CPU parity",
                "artifacts": "## Save the private experiment archive for offline validation",
            }
            code = notes[cell["id"]]
        if cell["cell_type"] == "code":
            code = code.replace("SCRIPTS = Path.cwd().resolve()", "SCRIPTS = TEMP")
            if code.startswith("%%writefile "):
                header, helper = code.split("\n", 1)
                ast.parse(helper)
                name = header.split()[1]
                if name not in ("rv_fit.py", "rv_data.py"):
                    raise ValueError("unexpected helper")
                code = f"with (SCRIPTS / {name!r}).open('x') as helper:\n    helper.write({helper!r})\n"
            ast.parse(code)
        cell["source"] = code.splitlines(True)
    return nb


def stress(model: str, run: Engine, count: int) -> dict[str, Any]:
    from PIL import Image as PILImage

    with tempfile.TemporaryDirectory() as d:
        folder = Path(d).resolve() / "glare"
        review = glare.prepare(folder, [5, 5, count])
        partitions = glare.select(folder, review, "glare")
        validate_splits(partitions)
        rows = partitions["evaluation"]
        predicted = []
        for row in rows:
            raw = Path(row["path"]).read_bytes()
            if hashlib.sha256(raw).hexdigest() != row["sha"]:
                raise ValueError("changed synthetic pixels")
            img = PILImage.frombytes("RGB", (glare.SIDE, glare.SIDE), raw)
            rgb = np.array(img.resize((SIDE, SIDE), PILImage.Resampling.BILINEAR))
            detections = detect(rgb, model, run)
            predicted.append(
                [
                    [*[c / SIDE for c in b.xyxy], b.score, float(CLASSES.index(b.label))]
                    for b in detections
                ]
            )
        metrics = glare.diagnostics(rows, predicted)
        low = [c for name, c in metrics["pedestrian"].items() if name != "clear"]
        return dict(
            mode=glare.MODE,
            model=model,
            release="PHYSICAL_GATE_OPEN",
            frames=len(rows),
            inventory=review["splits"]["evaluation"]["sha256"],
            low_visibility_recall=sum(c["hits"] for c in low) / sum(c["frames"] for c in low),
            **metrics,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["r34", "pair", "glare", "validate"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", choices=NAMES)
    parser.add_argument("--onnx", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--reference",action="store_true",help="R34 CPU numerical reference only")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--zoo", type=Path)
    parser.add_argument("--count", type=int, default=120)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("choose a fresh output")
    preflight()
    if args.operation == "r34":
        from importlib import import_module

        from ml.training import r34

        if not args.weights or args.model or args.onnx or args.sha256:
            parser.error("R34 takes --weights DIR and optional --fetch, no alternate checkpoints")
        if args.fetch:
            r34.verified(args.weights, fetch=True)
        torch = import_module("torch")
        torch.set_num_threads(2)
        torch.manual_seed(42)
        args.output.mkdir(parents=True, exist_ok=False)
        result = r34.export_six(r34.detector(args.weights), args.output, reference=args.reference)
        if args.zoo:
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools/run10c/hailo8l.py"),
                    str(args.output / "r34.onnx"),
                    "--zoo",
                    str(args.zoo),
                    "--check-inputs",
                ],
                check=True,
            )
        print(json.dumps(result))
        return
    if args.operation == "validate":
        if not all((args.onnx, args.model, args.sha256, args.zoo)):
            parser.error("supply --model --onnx --sha256 --zoo")
        metadata_pin = synthetic_export(args.onnx, args.sha256, args.model)
        if subprocess.check_output(["git", "-C", args.zoo, "status", "--porcelain"]):
            parser.error("require clean pinned Model Zoo checkout")
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools/run10c/hailo8l.py"),
                str(args.onnx),
                "--zoo",
                str(args.zoo),
                "--check-inputs",
            ],
            check=True,
        )
        engine = onnx(args.onnx, args.sha256, args.model)
        result = stress(args.model, engine, args.count)
        result.update(sha256=args.sha256, metrics_sha256=metadata_pin, hef="UNCOMPILED")
    else:
        result = notebook(args.operation)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=1, allow_nan=False)


if __name__ == "__main__":
    main()
