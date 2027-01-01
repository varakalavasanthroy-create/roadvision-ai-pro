"""Offline CUDA preflight and numerical checks for the college candidate."""

import argparse
import json
import subprocess
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from ml.training.r34 import CARD, FILES, LICENSE, PRIMARY, REV, static_check
from ml.training.synthetic import CLASSES, ROOT, digest


def probe_cuda() -> dict[str, Any]:
    torch = import_module("torch")
    gpu = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=name,memory.total,memory.free,driver_version", "--format=csv,noheader,nounits"],
        text=True,
    ).strip()
    result: dict[str, Any] = {
        "nvidia_inventory_csv": gpu, "pytorch": torch.__version__, "cuda_runtime": torch.version.cuda,
        "cuda_available": torch.cuda.is_available(), "device_count": torch.cuda.device_count(),
        "amp_finite_matmul_and_gradient": {},
    }
    if not result["cuda_available"]:
        return result
    device = torch.cuda.get_device_properties(0)
    result.update(device=device.name, compute_capability=[device.major, device.minor],
                  vram_bytes=device.total_memory, bf16_native=torch.cuda.is_bf16_supported(including_emulation=False))
    for label, dtype in (("fp16", torch.float16), ("bf16", torch.bfloat16)):
        if label == "bf16" and not result["bf16_native"]:
            result["amp_finite_matmul_and_gradient"][label] = False
            continue
        x = torch.full((128, 128), .03125, dtype=torch.float32, device="cuda", requires_grad=True)
        with torch.autocast("cuda", dtype=dtype):
            values = x @ x
        values.float().mean().backward()
        torch.cuda.synchronize()
        result["amp_finite_matmul_and_gradient"][label] = (
            values.dtype == dtype and bool(torch.isfinite(values).all()) and bool(torch.isfinite(x.grad).all())
        )
    return result


def preflight() -> dict[str, Any]:
    path = ROOT / "config/approved_commercial_stack.yaml"
    raw = path.read_bytes()
    policy = yaml.safe_load(raw)
    fleet_pins = policy["fleet_carla_t4x2_registry_sha256"]
    public_pins = policy["public_detection"]["registry_sha256"]
    return {
        "source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "device": probe_cuda(),
        "policy_sha256": digest(raw), "fleet_registry_pins": len(fleet_pins),
        "public_registry_pins": len(public_pins), "detector_ontology": list(CLASSES),
        "checkpoint": {"source": PRIMARY, "revision": REV, "declared_license": LICENSE, "card": CARD,
                       "expected_weight_sha256": FILES["model.safetensors"],
                       "downloaded": False, "authorized_for_this_candidate": False},
        "training": {"status": "BLOCKED_D4_INPUT_REVIEW", "epochs_completed": 0,
                     "reason": "No approved, independently pinned local split and checkpoint grant was supplied",
                     "metrics": None},
        "export": {"status": "BLOCKED_NO_TRAINED_CANDIDATE", "parity_passed": None},
        "calibration": {"status": "BLOCKED_D4_INPUT_REVIEW", "selected_frames": 0},
        "release": "PHYSICAL_GATE_OPEN",
    }


def compare_raw(reference: list[np.ndarray[Any, Any]], actual: list[np.ndarray[Any, Any]]) -> float:
    """Compare every FP32 query in its original order using absolute error."""
    expected = [(1, 300, 6), (1, 300, 4)]
    for arrays in (reference, actual):
        if [value.shape for value in arrays] != expected or any(
            value.dtype != np.float32 or not np.isfinite(value).all() for value in arrays
        ):
            raise ValueError("Expected finite FP32 logits and boxes in graph order")
    maximum = max(float(np.max(np.abs(a.astype(np.float64) - b)))
                  for a, b in zip(reference, actual, strict=True))
    return maximum


def check_parity(graph_path: Path, wrapper: Any, batches: list[Any]) -> dict[str, Any]:
    """Evaluate this exact graph against a verified candidate wrapper on six inputs."""
    if len(batches) != 6:
        raise ValueError("Six independent inputs are required")
    onnx = import_module("onnx")
    graph = onnx.load(graph_path, load_external_data=False)
    if [op.version for op in graph.opset_import if op.domain in ("", "ai.onnx")] != [17]:
        raise ValueError("Expected ONNX opset 17")
    if any(node.op_type in {"QuantizeLinear", "DequantizeLinear"} for node in graph.graph.node):
        raise ValueError("External quantization operations are not allowed")
    contract = static_check(graph_path)
    torch = import_module("torch")
    ort = import_module("onnxruntime")
    runtime = ort.InferenceSession(str(graph_path), providers=["CPUExecutionProvider"])
    maximums = []
    fingerprints = set()
    with torch.inference_mode():
        for batch in batches:
            pixels = batch.detach().cpu().contiguous().numpy()
            if pixels.shape != (1, 3, 640, 640) or pixels.dtype != np.float32 or not np.isfinite(pixels).all():
                raise ValueError("Expected a finite FP32 batch with static 640 RGB dimensions")
            fingerprints.add(digest(pixels.tobytes()))
            reference = [value.cpu().numpy() for value in wrapper(batch)]
            actual = runtime.run(["logits", "boxes"], {"pixels": pixels})
            maximums.append(compare_raw(reference, actual))
    if len(fingerprints) != 6:
        raise ValueError("Duplicate parity input")
    return {"graph": contract, "opset": 17, "provider": "CPUExecutionProvider",
            "same_order_max_abs_diff": maximums, "passes": sum(error < 1e-4 for error in maximums),
            "passed": all(error < 1e-4 for error in maximums)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf8") as stream:
        json.dump(preflight(), stream, indent=2, allow_nan=False)
        stream.write("\n")
