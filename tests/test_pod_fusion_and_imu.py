from pathlib import Path

import numpy as np
import pytest

from pod.dpdp_anonymizer import LoggingConsent, RedactionResult, Region, redact_for_logging
from pod.dual_imu_decoupler import DualImu, VanishingPointCalibrator
from pod.fusion_kalman import (
    Calibration,
    CameraObservation,
    KalmanTracker,
    RadarDetection,
    alert_allowed,
    fuse_camera,
)
from pod.perception_interfaces import HailoRunner, OnnxRunner, ReviewedModel, Tensor
from pod.time_sync import SENSOR_RATE_HZ, Sensor, TimeSync
from pod.vision_entropy import VisionMonitor, optical_score
from protocol.hazard_packet import Kind
from sim.replay.adverse_weather_sim import calibrated_fixture, street_image


def test_clock_alignment_and_loss_of_lock() -> None:
    sync = TimeSync()
    captures: dict[Sensor, int] = {}
    for index, sensor in enumerate(Sensor):
        offset = index * 4096
        clock = sync.clocks[sensor]
        clock.edge(offset, 1_000_000)
        with pytest.raises(ValueError, match="unlocked"):
            clock.aligned_us(offset)
        clock.edge(offset + 1_000_050, 2_000_000)
        captures[sensor] = offset + 1_500_075
    assert sync.coincident(captures)
    assert set(sync.align(captures).values()) == {2_500_000}
    assert set(SENSOR_RATE_HZ.values()) == {40, 30, 200, 10}
    captures[Sensor.CAMERA] += 1000
    assert not sync.coincident(captures)
    with pytest.raises(ValueError, match="discontinuity"):
        sync.clocks[Sensor.RADAR].edge(3_000_000, 3_000_000)


def test_projection_and_track_confirmation() -> None:
    calibration = Calibration(
        np.eye(3), np.zeros(3), np.array([[500., 0, 320], [0, 500., 240], [0, 0, 1.]])
    )
    assert calibration.project(np.array([1., 0, 10])) == (370, 240)
    assert calibration.project(np.array([1., 0, -10])) is None
    raw = RadarDetection(30, 15, range_variance=1, in_ego_path=True)
    observation = CameraObservation((200, 200, 400, 300), 32, 3)
    fused = fuse_camera(raw, calibration, (observation,))
    assert fused.range_m == pytest.approx(30.5)
    assert fused.range_variance == pytest.approx(0.75)
    assert fuse_camera(raw, calibration, (observation, observation)) == raw
    tracker = KalmanTracker(frame_rate_hz=20, mount=calibrated_fixture())
    for index in range(3):
        tracker.step(50_000 * index, (
            RadarDetection(30 - 0.75 * index, 15, in_ego_path=True),
            RadarDetection(31 - 0.75 * index, 15, azimuth_deg=10),
        ))
        assert len(tracker.alerts(50)) == (1 if index == 2 else 0)
    tracker.step(150_000, ())
    assert tracker.alerts(50) == ()
    tracker.step(300_001, (RadarDetection(28, 15, in_ego_path=True),))
    assert tracker.alerts(50) == ()


def test_probability_overlap_and_speed_gates() -> None:
    tracker = KalmanTracker(frame_rate_hz=20, mount=calibrated_fixture())
    for index in range(3):
        tracker.step(50_000 * index, (
            RadarDetection(79 - index, 20, range_variance=200, speed_variance=30, in_ego_path=True),
        ))
    assert tracker.alerts(80) == ()
    assert not alert_allowed(Kind.LANE, 44.99)
    assert alert_allowed(Kind.LANE, 45)
    assert alert_allowed(Kind.POTHOLE, 45)
    assert not alert_allowed(Kind.POTHOLE, 45.01)
    assert not alert_allowed(Kind.FCW, 19.99)
    assert alert_allowed(Kind.FCW, 19.99, imminent=True)


def test_gyro_and_vanishing_point() -> None:
    imu = DualImu()
    for _ in range(100):
        vehicle_yaw, head_yaw = imu.update(np.array([0., 0., 10.]), np.array([0., 0., 160.]), 0.005)
    assert vehicle_yaw == pytest.approx(5)
    assert head_yaw == pytest.approx(75)
    assert np.allclose(imu.world_glasses.T @ imu.world_glasses, np.eye(3))
    calibrator = VanishingPointCalibrator()
    for _ in range(299):
        assert calibrator.update(26, 1.3, 0.1, straight=True, observation_valid=True) is None
    assert calibrator.update(26, 1.3, 0.1, straight=True, observation_valid=True) == pytest.approx(1.3)
    assert calibrator.update(25, 1.3, 0.1, straight=True, observation_valid=True) is None


def test_entropy_hysteresis_and_provenance() -> None:
    scene = street_image()
    monitor = VisionMonitor(optical_score(scene))
    drop, bad = monitor.update(np.zeros_like(scene))
    assert drop > 0.4 and bad
    for _ in range(2):
        assert monitor.update(scene)[1]
    assert not monitor.update(scene)[1]
    with pytest.raises(ValueError, match="camera frames"):
        monitor.update(scene, provenance="generated")


def test_consent_redaction_and_detector_failure() -> None:
    rgb = np.full((40, 40, 3), 255, dtype=np.uint8)
    consent = LoggingConsent(True, "shadow-mode", 1000)

    def detector(frame: np.ndarray[tuple[int, ...], np.dtype[np.uint8]]) -> RedactionResult:
        assert frame.shape == rgb.shape
        return RedactionResult((Region("plate", (10, 10, 14, 16)),), True)

    result = redact_for_logging(rgb, consent, 70, detector)
    assert result is not None and not result[10:16, 10:14].any()
    assert result[-1, -1].all() and rgb.all()
    assert redact_for_logging(rgb, consent, 70, lambda _: RedactionResult((), False)) is None
    consent.revoke()
    assert redact_for_logging(rgb, consent, 70, detector) is None


def test_runtime_tensor_contract(tmp_path: Path) -> None:
    image: Tensor = np.ones((1, 3, 8, 8), dtype=np.float32)
    onnx = tmp_path / "model.onnx"
    onnx.touch()
    model = ReviewedModel("RT-DETR", onnx, "camera", image.shape, "review-test")

    class FakeSession:
        def run(self, outputs: list[str] | None, inputs: dict[str, Tensor]) -> list[Tensor]:
            assert outputs is None
            return [inputs["camera"]]

    assert OnnxRunner(model, FakeSession()).run(image)[0] is image
    with pytest.raises(ValueError, match="ABI"):
        OnnxRunner(model, FakeSession()).run(image[:, :, :4])

    class FakeHailo:
        def infer(self, inputs: dict[str, Tensor]) -> dict[str, Tensor]:
            return {"lanes": inputs["camera"]}

    hef = tmp_path / "model.hef"
    hef.touch()
    model = ReviewedModel("UFLD", hef, "camera", image.shape, "review-test")
    assert HailoRunner(model, FakeHailo(), ("lanes",)).run(image)[0] is image
