"""SIL / MOCKED VERIFICATION. No weights or physical accelerator."""
from pathlib import Path

import numpy as np
import pytest

from datasets.pipelines.ontology import CLASSES
from pod.perception.challengers import RFDETR, RTDETR
from pod.perception.cues import lane_points, relative_depth, require_dms_signal
from pod.perception.optical_health import OpticalMonitor
from pod.perception.quantization_eval import evaluate
from pod.perception.yolox_baseline import YOLOX
from pod.perception_interfaces import OnnxRunner, ReviewedModel, Tensor


def fixture(tmp_path: Path, family: str, *outputs: Tensor, checkpoint: str | None = None
            ) -> OnnxRunner:
    artifact = tmp_path / "test.onnx"
    artifact.touch()
    model = ReviewedModel(family, artifact, "input", (1, 3, 8, 8), "fixture", checkpoint)

    class Session:
        def run(self, names: list[str] | None, inputs: dict[str, Tensor]) -> list[Tensor]:
            return list(outputs)

    return OnnxRunner(model, Session())


def calibrate(label: str, p: float) -> float:
    assert label in CLASSES
    return p * 0.95


def test_detector_contracts(tmp_path: Path) -> None:
    image = np.zeros((1, 3, 8, 8), np.float32)
    box = np.array([[0.5, 0.5, 0.2, 0.4]], np.float32)
    scores = np.array([[0.9, 0, 0, 0, 0, 0, 0, 0]], np.float32)
    rows = np.hstack((box, np.ones((1, 1), np.float32), scores))
    good = OpticalMonitor().update(np.random.default_rng(4).integers(1, 32, (32, 32), np.uint8))
    bad = OpticalMonitor().update(np.zeros((32, 32), np.uint8))
    rt = fixture(tmp_path, "RT-DETR", box, scores, checkpoint="PekingU/rtdetr_v2_r18vd")
    baseline = YOLOX(fixture(tmp_path, "YOLOX", rows), calibrate)
    for adapter in [baseline, RTDETR(rt, calibrate), *(
        RFDETR(fixture(tmp_path, "RF-DETR-" + size, box, scores), calibrate, size)
        for size in ("nano", "small", "medium", "large")
    )]:
        result, = adapter.predict(image, 50_000, 51_000, good)
        assert result.confidence == pytest.approx(0.855)
        assert result.label == "tractor_trolley" and result.age_us == 1000
        assert result.ontology == "IN-1" and result.health is good
        assert not adapter.predict(image, 0, 150_001, good)
        assert not adapter.predict(image, 1, 0, good)
        assert not adapter.predict(image, 0, 1, bad)
    for invalid in ("xl", "2xl", ""):
        with pytest.raises(ValueError):
            RFDETR(rt, calibrate, invalid)
    with pytest.raises(ValueError):
        RTDETR(fixture(tmp_path, "RT-DETR", box, scores), calibrate)


def test_observability_and_relative_cues(tmp_path: Path) -> None:
    image = np.zeros((1, 3, 8, 8), np.float32)
    plane = np.ones((4, 2), np.float32)
    lane = fixture(tmp_path, "UFLD", plane)
    assert lane_points(lane, image, "clear") is plane
    for marking in ("worn", "missing", "reflective", "unknown"):
        assert lane_points(lane, image, marking) is None
    depth = relative_depth(fixture(tmp_path, "Depth-Anything-V2-Small", plane), image)
    assert depth.relative_cue_only and not hasattr(depth, "range_m")
    require_dms_signal("brow_imu", "head_motion_research")
    for signal in ("gaze", "eyelid_closure", "head_motion_research"):
        with pytest.raises(ValueError):
            require_dms_signal("road_camera", signal)


@pytest.mark.parametrize("fault", ["mud", "glare", "rain", "freeze"])
def test_dark_highways_and_hysteresis(fault: str) -> None:
    rng = np.random.default_rng(30)
    monitor = OpticalMonitor()
    for _ in range(5):
        dark = rng.integers(2, 25, (64, 64), np.uint8)
        assert not monitor.update(dark).degraded
    if fault == "mud":
        dark[:48] = 42
    if fault == "glare":
        dark[12:48] = 255
    if fault == "rain":
        dark[:] = np.linspace(60, 90, 64, dtype=np.uint8)
    if fault == "freeze":
        assert not monitor.update(dark).degraded
    assert monitor.update(dark).degraded
    for expected in (True, True, False):
        assert monitor.update(rng.integers(2, 25, (64, 64), np.uint8)).degraded == expected


def test_concurrent_delta_boundaries() -> None:
    recalls = dict.fromkeys(CLASSES, (95.0, 93.0))
    assert not evaluate(85, 84, recalls, 27, {"nms"}, {"nms"}).failures
    recalls["pedestrian"] = (95, 92.99)
    result = evaluate(85, 83.99, recalls, 27.01, {"unexpected"}, set())
    assert set(result.failures) == {"mAP", "pedestrian", "unbudgeted CPU", "concurrent latency"}
    with pytest.raises(ValueError):
        evaluate(85, 84, {}, 27, set(), set())
