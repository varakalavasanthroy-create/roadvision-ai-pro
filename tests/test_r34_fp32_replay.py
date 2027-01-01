"""Small input-dependent graph pairs for CI, plus an offline pinned-weight replay."""

import os
import tomllib
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from ml.training import r34
from pod.bench import edge, r34_replay
from pod.perception.quantization_eval import confidence_sweep, verify_r34_cpu_parity


def graph(path: Path, *, candidate: bool, drift: float = 0.0) -> Path:
    onnx = pytest.importorskip("onnx")
    h = onnx.helper
    f = onnx.TensorProto.FLOAT
    shapes = edge.SHAPES[edge.R34]
    outputs = [
        h.make_tensor_value_info(name, f, shape)
        for name, shape in zip(["logits", "boxes"], shapes, strict=True)
    ]
    values = [
        h.make_tensor("index", onnx.TensorProto.INT64, [], [0]),
        h.make_tensor("offset", f, [], [1.5 - drift]),
    ]
    nodes = [
        h.make_node("Flatten", ["pixels"], ["flat"]),
        h.make_node("Gather", ["flat", "index"], ["x"], axis=1),
    ]
    if candidate:
        nodes.append(h.make_node("Sub", ["x", "offset"], ["score"]))
    else:
        nodes.extend(
            [
                h.make_node("Neg", ["offset"], ["minus"]),
                h.make_node("Add", ["x", "minus"], ["score"]),
            ]
        )
    for output, source, shape in zip(outputs, ["score", "x"], shapes, strict=True):
        key = output.name + "_shape"
        values.append(h.make_tensor(key, onnx.TensorProto.INT64, [3], shape))
        nodes.append(h.make_node("Expand", [source, key], [output.name]))
    g = h.make_graph(
        nodes, "six", [h.make_tensor_value_info("pixels", f, [1, 3, 640, 640])], outputs, values
    )
    onnx.save(h.make_model(g, opset_imports=[h.make_opsetid("", 17)], ir_version=9), path)
    return path


def test_six_independent_inputs_direct_and_native_parity(tmp_path: Path) -> None:
    pytest.importorskip("onnxruntime")
    a = graph(tmp_path / "ref.onnx", candidate=False)
    b = graph(tmp_path / "candidate.onnx", candidate=True)
    pixels = [np.full((1, 3, 640, 640), i / 8, np.float32) for i in range(6)]
    cases = [
        (
            image,
            [
                np.full((1, 300, 6), i / 8 - 1.5, np.float32),
                np.full((1, 300, 4), i / 8, np.float32),
            ],
        )
        for i, image in enumerate(pixels)
    ]
    for path in (a, b):
        results = verify_r34_cpu_parity(path, cases)
        assert len(results) == 6 and all(
            r["max_abs_diff"] == 0 and r["raw_allclose"] for r in results
        )
    report = r34_replay.compare(a, b, pixels)
    assert report["frames"] == 6 and report["max_abs_diff"] == 0
    run = edge.onnx(b, report["candidate_sha256"], edge.R34)
    for x, row in zip(pixels, report["comparisons"], strict=True):
        logits, _ = run(x)
        prob = 1 / (1 + np.exp(-logits))
        sweep = confidence_sweep([(float(p), True) for p in prob.ravel()])
        assert row["accepted_scores"] == {
            "0.20": sweep["device"]["tp"],
            "0.25": sweep["reference"]["tp"],
        }
    assert report["comparisons"][2]["accepted_scores"] == {"0.20": 1800, "0.25": 0}
    with pytest.raises(ValueError, match="independent"):
        r34_replay.compare(a, a, pixels)
    drift = graph(tmp_path / "changed.onnx", candidate=True, drift=0.0003)
    with pytest.raises(ValueError, match="raw tensor"):
        r34_replay.compare(a, drift, pixels)


@pytest.mark.parametrize("threshold", [0.20, 0.25])
def test_tiny_confidence_flip_fails_before_rounding(threshold: float) -> None:
    x = np.full((1, 300, 6), np.log(threshold / (1 - threshold)), np.float32)
    boxes = np.zeros((1, 300, 4), np.float32)
    with pytest.raises(ValueError):
        r34.predictions_match([x - 1e-6, boxes], [x + 1e-6, boxes])


def test_fp32_compensation_preserves_parameters_and_residuals() -> None:
    torch: Any = pytest.importorskip("torch")
    with torch.random.fork_rng(devices=[]), torch.no_grad():
        torch.manual_seed(42)
        model = torch.nn.Sequential(
            torch.nn.Conv2d(3, 8, 3),
            torch.nn.BatchNorm2d(8),
            torch.nn.Flatten(),
            torch.nn.Linear(288, 6),
        ).eval()
        before = {k: v.clone() for k, v in model.state_dict().items()}
        x = torch.randn(1, 3, 8, 8)
        candidate = r34.fp32_candidate(model, torch)
        hi, lo = r34._split_fp32(x, 8, None)
        assert torch.equal(hi + lo, x) and torch.count_nonzero(lo) > 0
        assert torch.equal(r34._split_fp32(x * 0, 8, None)[0], x * 0)
        assert all(p.dtype == torch.float32 for p in candidate.parameters())
        torch.testing.assert_close(
            candidate(x), model.double()(x.double()).float(), rtol=1e-5, atol=1e-6
        )
        assert all(torch.equal(before[k], v) for k, v in model.float().state_dict().items())


@pytest.mark.skipif(
    "ROADVISION_R34_WEIGHTS" not in os.environ, reason="requires offline pinned R34 files"
)
def test_pinned_exports_and_cross_graph_parity(tmp_path: Path) -> None:
    result = r34_replay.replay(Path(os.environ["ROADVISION_R34_WEIGHTS"]), tmp_path / "export")
    assert result["frames"] == 6
    assert all(row["raw_allclose"] for row in result["comparisons"])


def test_same_cpu_runtime_for_training_and_deployment(monkeypatch: pytest.MonkeyPatch) -> None:
    root = Path(__file__).resolve().parents[1]
    with (root / "pyproject.toml").open("rb") as stream:
        extras = tomllib.load(stream)["project"]["optional-dependencies"]
    pin = f"onnxruntime=={edge.R34_ORT}"
    assert pin in extras["edge-cpu"] and pin in extras["continuous"]
    assert pin in (root / "ml/training/requirements.txt").read_text().splitlines()
    ort = pytest.importorskip("onnxruntime")
    monkeypatch.setattr(ort, "__version__", "1.32.0")
    with pytest.raises(ValueError, match="Requalify"):
        edge.r34_session(b"untrusted")
