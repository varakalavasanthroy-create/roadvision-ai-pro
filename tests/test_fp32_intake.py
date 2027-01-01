"""Generated graphs and data-free metadata. These fixtures cannot authorize a model."""

from pathlib import Path

import numpy as np
import pytest

from pod.perception.quantization_eval import (
    confidence_sweep,
    validate_calibration_manifest,
    validate_fp32_onnx,
    verify_r34_cpu_parity,
)


def graph(tmp_path: Path, bad: str = "") -> Path:
    onnx = pytest.importorskip("onnx")
    h = onnx.helper
    f = onnx.TensorProto.FLOAT
    outputs = [
        h.make_tensor_value_info(name, f, [1, 300, width])
        for name, width in (("logits", 6), ("boxes", 4))
    ]
    nodes = []
    for name, width in (("logits", 6), ("boxes", 4)):
        tensor = h.make_tensor("t", f, [1, 300, width], [0.0] * (300 * width))
        nodes.append(h.make_node("Constant", [], [name], value=tensor))
    if bad:
        op = h.make_node(bad, ["pixels"], ["look"])
        if bad == "Cast":
            op = h.make_node("Cast", ["pixels"], ["look"], to=onnx.TensorProto.FLOAT16)
        branch = h.make_graph([op], "nested", [], [])
        nodes.append(
            h.make_node("If", ["flag"], ["unused"], then_branch=branch, else_branch=branch)
        )
    g = h.make_graph(
        nodes, "fixture", [h.make_tensor_value_info("pixels", f, [1, 3, 640, 640])], outputs
    )
    model = h.make_model(g, opset_imports=[h.make_opsetid("", 17)], ir_version=9)
    path = tmp_path / "fixture.onnx"
    onnx.save(model, path)
    return path


@pytest.mark.parametrize("op", ["QuantizeLinear", "DequantizeLinear", "Cast", "QLinearConv"])
def test_recursive_precision_gate(tmp_path: Path, op: str) -> None:
    with pytest.raises(ValueError, match="prequantized|non-FP32"):
        validate_fp32_onnx(graph(tmp_path, op))


def test_raw_cpu_heads(tmp_path: Path) -> None:
    pytest.importorskip("onnxruntime")
    path = graph(tmp_path)
    assert len(validate_fp32_onnx(path)) == 64
    heads = [np.zeros((1, 300, n), np.float32) for n in (6, 4)]
    cases = [(np.full((1, 3, 640, 640), i / 10, np.float32), heads) for i in range(6)]
    assert len(verify_r34_cpu_parity(path, cases)) == 6
    with pytest.raises(ValueError, match="duplicate"):
        verify_r34_cpu_parity(path, [cases[0]] * 6)
    # Small enough for probability agreement, large enough to fail raw parity.
    heads[0][0, 0, 0] = 0.0002
    with pytest.raises(ValueError, match="raw tensor"):
        verify_r34_cpu_parity(path, cases)


def test_stratified_real_calibration() -> None:
    tags = ["day", "night_glare", "rain", "fog", "D40"]
    rows: list[dict[str, object]] = [
        dict(
            sha256=f"{i:064x}",
            input_sha256=f"{i + 2000:064x}",
            split="calibration",
            source="indian",
            edge_redacted=True,
            strata=[tags[i % 5]],
        )
        for i in range(1024)
    ]
    assert sum(validate_calibration_manifest(rows).values()) == 1024
    for bad in (rows[:-1], rows + [rows[0]], [dict(row, strata=["day"]) for row in rows]):
        with pytest.raises(ValueError):
            validate_calibration_manifest(bad)
    for key, value in (
        ("input_sha256", rows[-1]["input_sha256"]),
        ("source", "synthetic"),
        ("split", "test"),
        ("strata", ["day", "night_glare"]),
        ("edge_redacted", 1),
    ):
        with pytest.raises(ValueError):
            validate_calibration_manifest([{**rows[0], key: value}, *rows[1:]])


def test_device_sweep_no_silent_threshold_change() -> None:
    pairs = [(0.199, True), (0.20, True), (0.249, False), (0.25, True)]
    results = confidence_sweep(pairs)
    assert results["reference"] == dict(tp=1, fp=0, tn=1, fn=2)
    assert results["device"] == dict(tp=2, fp=1, tn=0, fn=1)
    with pytest.raises(ValueError):
        confidence_sweep(pairs, device=0.19)
    with pytest.raises(ValueError):
        confidence_sweep([(float("nan"), True)])
