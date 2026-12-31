"""Offline CPU parity and operator inventory for the pinned six-class transfer."""

import argparse
import json
from collections import Counter
from importlib import import_module
from pathlib import Path
from typing import Any

from ml.training.detector import export
from ml.training.roadvision_train_pipeline import approved, pins
from ml.training.synthetic import ROOT
from scripts.hardware.mixed import config, load_detector


def check(directory: Path, out: Path, *, optimized: bool = False) -> dict[str, Any]:
    """No training or image data. Keep the ordinary training export checks independent."""
    pin = next(p for p in pins() if p["name"] == config()["model"])
    approved(pin)
    if pin["scope"] != "LOCAL_EVALUATION_ONLY" or not out.resolve().is_relative_to(ROOT / "build"):
        raise ValueError("require local evaluation under build/")
    torch = import_module("torch")
    torch.set_num_threads(2)
    torch.manual_seed(42)
    torch.backends.mkldnn.enabled = optimized
    model = load_detector(directory).eval()
    x = torch.rand((1, 3, 640, 640))
    out.mkdir(parents=True, exist_ok=False)
    path = out.resolve() / "transferred.onnx"
    report = export(
        model, False, x, torch, path, [torch.zeros_like(x)], reference_cpu=not optimized
    )
    onnx = import_module("onnx")
    graph = onnx.load(str(path), load_external_data=False).graph
    types = [node.type.tensor_type for node in [*graph.input, *graph.output]]
    shapes = [[d.dim_value for d in t.shape.dim] for t in types]
    if (
        len(graph.input) != 1
        or shapes != [[1, 3, 640, 640], [1, 300, 6], [1, 300, 4]]
        or any(t.elem_type != onnx.TensorProto.FLOAT for t in types)
        or any(init.external_data for init in graph.initializer)
    ):
        raise ValueError("unexpected interchange graph")
    report.update(
        reference=(
            "CPU, MKLDNN enabled, ORT defaults, seeded noise and black"
            if optimized
            else "CPU, MKLDNN disabled, ORT_ENABLE_BASIC, seeded noise and black"
        ),
        torch=torch.__version__,
        transformers=import_module("transformers").__version__,
        weight_sha256=pin["files"]["model.safetensors"]["sha256"],
        scope=pin["scope"],
        shapes=shapes,
        operators=Counter(n.op_type for n in graph.node),
        hef="BLOCKED_SDK_UNAVAILABLE",
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--optimized", action="store_true", help="run the default export parity gate"
    )
    args = parser.parse_args()
    print(json.dumps(check(args.directory, args.out, optimized=args.optimized), indent=2))
