"""SIL / MOCKED VERIFICATION only. Supply percentages and elapsed concurrent ms."""
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib import import_module
from math import isfinite
from pathlib import Path
from typing import Any

import numpy as np

from datasets.pipelines.ontology import CLASSES


@dataclass(frozen=True)
class Evaluation:
    failures: tuple[str, ...]
    evidence: str = "SIL / MOCKED VERIFICATION"
    hardware: str = "OPEN FOR STAGE 4.5 HARDWARE"


def evaluate(fp32_map: float, int8_map: float, recall: Mapping[str, tuple[float, float]],
             concurrent_ms: float, cpu_ops: set[str], approved_ops: set[str]) -> Evaluation:
    if set(recall) != set(CLASSES):
        raise ValueError("incomplete IN-1 recall")
    metrics = [fp32_map, int8_map, *(v for pair in recall.values() for v in pair)]
    if any(not isfinite(v) or not 0 <= v <= 100 for v in metrics):
        raise ValueError("invalid percentage")
    failures = []
    if fp32_map - int8_map > 1.0:
        failures.append("mAP")
    failures.extend(name for name, (fp, quant) in recall.items() if fp - quant > 2.0)
    if cpu_ops - approved_ops:
        failures.append("unbudgeted CPU")
    if not 0 < concurrent_ms <= 27:
        failures.append("concurrent latency")
    return Evaluation(tuple(failures))


def validate_fp32_onnx(path: Path) -> str:
    """Reject prequantized graphs, including local functions and control flow.

    Static R34 image/heads and graph validity are checked by the existing
    export harness. Integer shape/axis constants are legitimate.
    """
    from ml.training.r34 import static_check

    onnx = import_module("onnx")
    model = onnx.load(path, load_external_data=False)
    t = onnx.TensorProto
    allowed = {t.FLOAT, t.INT32, t.INT64, t.BOOL}

    def visit(message: Any) -> None:
        # Walk protobuf fields so nested graphs, sparse tensors and functions
        # cannot conceal external Q/DQ or reduced precision constants.
        name = message.DESCRIPTOR.name
        if name == "NodeProto":
            op = message.op_type
            if op.startswith(("QuantizeLinear", "DequantizeLinear", "QLinear")) or op in {
                "DynamicQuantizeLinear",
                "MatMulInteger",
                "ConvInteger",
            }:
                raise ValueError(f"prequantized operator: {op}")
            if op == "Cast" and any(
                a.name == "to" and a.i not in allowed for a in message.attribute
            ):
                raise ValueError("non-FP32 cast")
        elif name == "TensorProto":
            if message.external_data or message.data_location == t.EXTERNAL:
                raise ValueError("external tensor")
            if message.data_type not in allowed:
                raise ValueError("non-FP32 tensor")
        elif name == "TypeProto" and message.HasField("tensor_type"):
            if message.tensor_type.elem_type not in allowed:
                raise ValueError("non-FP32 type")
        for field, value in message.ListFields():
            if field.message_type is not None:
                if field.is_repeated:
                    for child in value:
                        visit(child)
                else:
                    visit(value)

    visit(model)
    return str(static_check(path)["sha256"])


def validate_calibration_manifest(rows: Sequence[Mapping[str, object]]) -> dict[str, int]:
    """Check the real-only review index joined to the calibration pack by digest.

    Augmented replay cannot fill the in-domain floor. This is coverage
    evidence only. D4 must independently authorize every source.
    """
    required = {"day", "night_glare", "rain", "fog", "D40"}
    coverage = dict.fromkeys(sorted(required), 0)
    seen: set[str] = set()
    sources: set[str] = set()
    for row in rows:
        if (
            row.get("source") != "indian"
            or row.get("split") != "calibration"
            or row.get("edge_redacted") is not True
        ):
            raise ValueError("require redacted in-domain calibration split")
        for key, used in (("sha256", seen), ("input_sha256", sources)):
            digest = row.get(key)
            if (
                not isinstance(digest, str)
                or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or digest in used
            ):
                raise ValueError("missing, invalid or duplicate calibration digest")
            used.add(digest)
        tags = row.get("strata")
        if (
            not isinstance(tags, list)
            or not tags
            or any(not isinstance(tag, str) or tag not in required for tag in tags)
            or len(tags) != len(set(tags))
            or {"day", "night_glare"} <= set(tags)
        ):
            raise ValueError("invalid calibration strata")
        for tag in tags:
            coverage[tag] += 1
    if len(seen) < 1024 or not all(coverage.values()):
        raise ValueError("require at least 1024 distinct frames and all five strata")
    return coverage


def confidence_sweep(
    scores: Sequence[tuple[float, bool]], *, reference: float = 0.25, device: float = 0.20
) -> dict[str, dict[str, int]]:
    """Evaluate the same labeled candidate scores at both inclusive thresholds."""
    if (reference, device) != (0.25, 0.20) or not scores:
        raise ValueError("require paired 0.25 and 0.20 sweep")
    results = {}
    for label, threshold in (("reference", reference), ("device", device)):
        counts = dict.fromkeys(("tp", "fp", "tn", "fn"), 0)
        for score, positive in scores:
            if type(positive) is not bool or type(score) not in (float, int) or not 0 <= score <= 1:
                raise ValueError("invalid labeled confidence")
            predicted = score >= threshold
            counts[("t" if positive == predicted else "f") + ("p" if predicted else "n")] += 1
        results[label] = counts
    return results


def verify_r34_cpu_parity(
    path: Path, cases: Sequence[tuple[Any, list[Any]]]
) -> list[dict[str, Any]]:
    """Six independent NCHW inputs paired with trusted native logits and boxes.

    The CPU numerical oracle may use FP64 accumulation. This check never
    qualifies its graph for DFC. Run validate_fp32_onnx on the actual export.
    """
    from ml.training.r34 import predictions_match, static_check
    from ml.training.synthetic import CLASSES as r34_classes
    from ml.training.synthetic import digest

    if len(cases) != len(r34_classes):
        raise ValueError("six reference frames required")
    static_check(path)
    ort = import_module("onnxruntime")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
    session = ort.InferenceSession(
        str(path), sess_options=options, providers=["CPUExecutionProvider"]
    )
    reports = []
    seen = set()
    for pixels, expected in cases:
        if (
            pixels.shape != (1, 3, 640, 640)
            or pixels.dtype != np.float32
            or not np.isfinite(pixels).all()
            or pixels.min() < 0
            or pixels.max() > 1
            or any(x.dtype != np.float32 for x in expected)
        ):
            raise ValueError("expected normalized FP32 RGB and FP32 native heads")
        seen.add(digest(pixels.tobytes()))
        actual = session.run(["logits", "boxes"], {session.get_inputs()[0].name: pixels})
        report = predictions_match(expected, actual)
        if not report["raw_allclose"]:
            raise ValueError("R34 raw tensor parity failed")
        reports.append(report)
    if len(seen) != len(r34_classes):
        raise ValueError("duplicate parity frame")
    return reports
