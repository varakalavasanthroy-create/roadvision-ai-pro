"""Only generated constant heads, temporary swatches and in-memory review fixtures."""

import argparse
import json
from importlib import metadata
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image

from ml.hailo import compile_hef_harness as harness
from ml.training.synthetic import CLASSES, digest
from pod.bench.process_replay import fixture
from scripts.hardware import compile_r34


def graph(tmp_path: Path) -> Path:
    pytest.importorskip("onnx")
    path = tmp_path / "fixture.onnx"
    fixture(path)
    return path


@pytest.mark.parametrize("op", ["QuantizeLinear", "DequantizeLinear", "DynamicQuantizeLinear"])
def test_reject_qdq_before_pack_or_sdk(tmp_path: Path, op: str) -> None:
    onnx = pytest.importorskip("onnx")
    path = graph(tmp_path)
    m = onnx.load(path)
    m.graph.node.append(onnx.helper.make_node(op, ["pixels"], ["q"]))
    onnx.save(m, path)
    with pytest.raises(ValueError, match="prequantized"):
        harness.preflight(path, tmp_path)


def records(n: int) -> list[dict[str, Any]]:
    return [
        dict(
            source="indian",
            file=f"{i}.png",
            sha256=f"{i:064x}",
            input_sha256=f"{i + 2000:064x}",
            split="calibration",
            edge_redacted=True,
            strata=[("day", "night_glare", "rain", "fog", "D40")[i % 5]],
        )
        for i in range(n)
    ]


def write_pack(path: Path, rows: list[dict[str, Any]]) -> None:
    (path.parent / "manifest.json").write_text(
        json.dumps(dict(graph_sha256=digest(path.read_bytes()), records=rows))
    )


def test_replay_cannot_pad_floor(tmp_path: Path) -> None:
    model = graph(tmp_path)
    rows = records(1024)
    rows[-1]["source"] = "glare"
    write_pack(model, rows)
    with pytest.raises(ValueError, match="1024"):
        harness.preflight(model, tmp_path)


def test_1024_checksums_cover_bytes_and_bind_graph(tmp_path: Path) -> None:
    model = graph(tmp_path)
    rows = records(1024)
    folder = tmp_path / "png"
    folder.mkdir()
    for i, row in enumerate(rows):
        path = folder / row["file"]
        Image.new("RGB", (640, 640), (i % 256, i // 256, 5)).save(path, compress_level=1)
        row["sha256"] = digest(path.read_bytes())
    write_pack(model, rows)
    config = harness.preflight(model, tmp_path)
    assert config["real_images"] == 1024 and all(config["coverage"].values())
    assert (
        config["reference_confidence"],
        config["device_confidence"],
        config["confidence_offset"],
    ) == (0.25, 0.20, -0.05)
    (folder / "0.png").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="digest"):
        harness.preflight(model, tmp_path)
    rows[0]["file"] = "../outside.png"
    write_pack(model, rows)
    with pytest.raises(ValueError, match="calibration path"):
        harness.preflight(model, tmp_path)


def test_missing_client_creates_no_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unavailable(name: str) -> None:
        assert name == "hailo_sdk_client"
        raise ModuleNotFoundError(name)

    monkeypatch.setattr(harness, "import_module", unavailable)
    args = argparse.Namespace(model=None, pack=None, out=tmp_path / "out", compile=True)
    assert harness.run(args)["status"] == "BLOCKED_SDK_UNAVAILABLE"
    assert not args.out.exists()


@pytest.mark.parametrize("version", ["3.33.9", "3.34.0rc1", "unknown"])
def test_incompatible_sdk(version: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(harness, "import_module", lambda name: None)
    monkeypatch.setattr(metadata, "version", lambda name: version)
    with pytest.raises(ValueError, match="3.34"):
        harness.sdk_version()


def test_offset_goes_through_decoder_and_matching(monkeypatch: pytest.MonkeyPatch) -> None:
    def inputs(
        row: dict[str, Any],
    ) -> tuple[np.ndarray[Any, np.dtype[np.uint8]], list[list[float]]]:
        return np.zeros((640, 640, 3), np.uint8), [
            [float(i), 0.25, 0.25, 0.75, 0.75] for i in range(6)
        ]

    def predict(x: Any) -> list[Any]:
        logits = np.full((1, 300, 6), -15.0, np.float32)
        logits[0, 0, :] = -1.25  # 0.2227 is eligible only on the offset pass
        boxes = np.full((1, 300, 4), 0.5, np.float32)
        return [logits, boxes]

    from ml.training import r34_train

    monkeypatch.setattr(compile_r34, "example", inputs)
    monkeypatch.setattr(r34_train, "example", inputs)
    rows = [dict(split="evaluation", source="proprietary_fleet")]
    assert compile_r34.measure(predict, rows)["hits"] == [0] * 6
    assert compile_r34.measure(predict, rows, threshold=0.2)["hits"] == [1] * 6


def test_paired_confidence_and_no_regression() -> None:
    ref = dict(classes=CLASSES, confidence=0.25, targets=[2] * 6, hits=[1] * 6, extras=1)
    candidate = dict(ref, confidence=0.2, mean_ms=27, fps=37)
    assert harness.paired_screen(ref, candidate)
    with pytest.raises(ValueError, match="0.20"):
        harness.paired_screen(ref, dict(candidate, confidence=0.25))
    assert not harness.paired_screen(ref, dict(candidate, extras=2))
    assert not harness.paired_screen(ref, dict(candidate, hits=[1] * 5 + [0]))


def test_join_review_by_digest_before_pinning() -> None:
    from scripts.hardware.export_hailo_calib_set import reviewed_records

    rows = records(1024)
    index = {
        r["input_sha256"]: {k: r.pop(k) for k in ("split", "edge_redacted", "strata")}
        for r in reversed(rows)
    }
    replay = dict(source="fog")
    result = reviewed_records([*rows, replay], json.dumps(index).encode())
    assert result == [*records(1024), replay]
    first = rows[0]["input_sha256"]
    index[first]["file"] = "other.png"
    with pytest.raises(ValueError, match="require only"):
        reviewed_records(rows, json.dumps(index).encode())
    del index[first]
    with pytest.raises(ValueError, match="exactly"):
        reviewed_records(rows, json.dumps(index).encode())
