"""Offline R34 export and direct ONNX-to-ONNX parity on the reviewed six scenes.

python -m pod.bench.r34_replay --weights PINNED_R34 --out NEW_DIRECTORY
No network, training, calibration or hardware qualification.
"""

import argparse
import json
from collections.abc import Sequence
from importlib import import_module
from pathlib import Path
from typing import Any

from ml.training import r34
from ml.training.synthetic import Row
from pod.bench.edge import r34_session
from pod.perception.quantization_eval import validate_fp32_onnx, verify_r34_cpu_parity


def compare(reference: Path, candidate: Path, pixels: Sequence[Any]) -> Row:
    """Independently replay the two serialized graphs, matching both raw heads jointly."""
    ref_sha = r34.static_check(reference)["sha256"]
    sha = validate_fp32_onnx(candidate)
    if ref_sha == sha:
        raise ValueError("independent CPU and candidate graphs required")
    engine = r34_session(str(reference))
    cases = [(x, engine.run(["logits", "boxes"], {engine.get_inputs()[0].name: x})) for x in pixels]
    del engine
    rows = verify_r34_cpu_parity(candidate, cases)
    return dict(
        reference_sha256=ref_sha,
        candidate_sha256=sha,
        frames=len(rows),
        max_abs_diff=max(row["max_abs_diff"] for row in rows),
        comparisons=rows,
        deployment="PHYSICAL_GATE_OPEN",
    )


def replay(weights: Path, out: Path) -> Row:
    torch = import_module("torch")
    torch.manual_seed(42)
    torch.set_num_threads(2)
    model = r34.detector(weights).eval()
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name in ("reference", "candidate"):
        folder = out / name
        folder.mkdir()
        r34.export_six(model, folder, reference=name == "reference")
    result = compare(
        out / "reference/r34.onnx",
        out / "candidate/r34.onnx",
        [x.numpy() for x in r34.evaluation_inputs()],
    )
    (out / "comparison.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(replay(args.weights, args.out), allow_nan=False))
