"""Validate or compile a static ONNX checkpoint using a reviewed v2.20 recipe."""

import argparse
import hashlib
import json
import shlex
import subprocess
from importlib import import_module, metadata
from pathlib import Path
from typing import Any

import yaml

ZOO = "4a189d6ee6c99bdb19a70d998b49a86d25ac61c7"


def inspect(path: Path) -> dict[str, Any]:
    onnx = import_module("onnx")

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


def approved(record: object, digest: str, recipe: Path, images: list[Path]) -> bool:
    """Bind the reviewed assets to the actual compiler inputs."""
    sources = {"CARLA-synthetic", "proprietary consented Indian dataset"}
    if not isinstance(record, dict):
        return False
    lineage = record.get("dataset_lineage")
    rights = record.get("rights_record")
    return (
        isinstance(rights, str)
        and bool(rights.strip())
        and record.get("sha256") == digest
        and isinstance(lineage, list)
        and bool(lineage)
        and all(isinstance(name, str) and name in sources for name in lineage)
        and record.get("calibration_source") in tuple(sources)
        and record.get("recipe_sha256") == hashlib.sha256(recipe.read_bytes()).hexdigest()
        and bool(images)
        and record.get("calibration_sha256")
        == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in images}
    )


def main() -> None:
    Image = import_module("PIL.Image")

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
    if len(images) != len(list(args.calib.iterdir())) or any(p.is_symlink() for p in images):
        parser.error("use a dedicated flat calibration directory of regular images")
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
    if not approved(record, info["sha256"], args.recipe, images):
        parser.error("unverified provenance")
    # Retain the 3.34.0 default. Later releases require an explicit exact
    # version in the independently reviewed approval, never a range.
    import re

    version = metadata.version("hailo-dataflow-compiler")
    if (
        version != record.get("dfc_version", "3.34.0")
        or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version)
        or tuple(map(int, version.split("."))) < (3, 34, 0)
        or metadata.version("hailo-model-zoo") != "2.20.0"
    ):
        parser.error("require reviewed DFC >=3.34.0 and Model Zoo 2.20.0")
    args.out.mkdir(parents=True)
    subprocess.run(cmd, check=True, cwd=args.out)
    if not any(p.stat().st_size for p in args.out.glob("*.hef")):
        raise RuntimeError("missing HEF")


if __name__ == "__main__":
    main()
