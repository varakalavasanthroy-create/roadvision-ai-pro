"""Validate or compile a static ONNX checkpoint using a reviewed v2.20 recipe."""

import argparse
import hashlib
import json
import shlex
import subprocess
from importlib import metadata
from pathlib import Path

import onnx
import yaml
from PIL import Image

ZOO = "4a189d6ee6c99bdb19a70d998b49a86d25ac61c7"


def inspect(path):
    model = onnx.load(path, load_external_data=False)
    if any(i.data_location == onnx.TensorProto.EXTERNAL for i in model.graph.initializer):
        raise ValueError("require a self-contained checkpoint")
    onnx.checker.check_model(model)
    if len(model.graph.input) != 1 or not model.graph.output:
        raise ValueError("one image input and at least one output required")
    tensor = model.graph.input[0].type.tensor_type
    shape = [d.dim_value for d in tensor.shape.dim]
    if (
        len(shape) != 4
        or shape[0] != 1
        or min(shape) <= 0
        or 3 not in (shape[1], shape[3])
        or tensor.elem_type not in (1, 2)
    ):
        raise ValueError("export static batch-one RGB float32 or uint8")
    return {
        "input": shape,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "targets_only": {"latency_ms_lt": 30, "fps_min": 25, "typical_w_max": 1.5},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("onnx", type=Path)
    parser.add_argument("--zoo", type=Path, required=True)
    parser.add_argument("--recipe", type=Path)
    parser.add_argument("--calib", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--approval", type=Path)
    parser.add_argument("--check-inputs", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--compile", action="store_true")
    args = parser.parse_args()
    if args.compile and (args.check_inputs or args.dry_run):
        parser.error("choose validation or compilation")
    if (
        subprocess.check_output(["git", "-C", args.zoo, "rev-parse", "HEAD"], text=True).strip()
        != ZOO
    ):
        parser.error("require pinned Model Zoo 2.20.0")
    info = inspect(args.onnx)
    print(json.dumps(info))
    if not args.compile and not args.dry_run and not args.recipe and not args.calib:
        return
    if not args.recipe or not args.calib:
        parser.error("provide --recipe and --calib")
    cfg = yaml.safe_load(args.recipe.read_text())
    raw = info["input"][1:]
    expected = raw[1:] + raw[:1] if raw[0] == 3 else raw
    if cfg.get("preprocessing", {}).get("input_shape") != expected:
        parser.error("provide resolved recipe with matching HWC input_shape")
    images = [
        p
        for p in args.calib.iterdir()
        if p.is_file() and p.suffix.lower() in (".jpg", ".png", ".jpeg")
    ]
    for image in images:
        with Image.open(image) as im:
            im.verify()
    if not cfg.get("network", {}).get("network_name") or not images:
        parser.error("named network and representative calibration images required")
    cmd = [
        "hailomz",
        "compile",
        "--yaml",
        str(args.recipe.resolve()),
        "--ckpt",
        str(args.onnx.resolve()),
        "--calib-path",
        str(args.calib.resolve()),
        "--hw-arch",
        "hailo8l",
    ]
    print(shlex.join(cmd))
    if not args.compile:
        return
    if not args.out or not args.approval:
        parser.error("supply new output directory and reviewed checkpoint lineage")
    record = json.loads(args.approval.read_text())
    if (
        record.get("sha256") != info["sha256"]
        or not record.get("rights_record")
        or record.get("calibration_source")
        not in ("CARLA-synthetic", "proprietary consented Indian dataset")
        or not record.get("dataset_lineage")
        or not set(record["dataset_lineage"])
        <= {"CARLA-synthetic", "proprietary consented Indian dataset"}
    ):
        parser.error("unverified provenance")
    if (
        metadata.version("hailo-dataflow-compiler") != "3.34.0"
        or metadata.version("hailo-model-zoo") != "2.20.0"
    ):
        parser.error("require DFC 3.34.0 and Model Zoo 2.20.0")
    args.out.mkdir(parents=True)
    subprocess.run(cmd, check=True, cwd=args.out)
    if not any(p.stat().st_size for p in args.out.glob("*.hef")):
        raise RuntimeError("missing HEF")


if __name__ == "__main__":
    main()
