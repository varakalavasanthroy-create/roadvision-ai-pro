"""Stage 5 and 5.5 SIL / MOCKED VERIFICATION."""
from math import radians

import numpy as np
import pytest

from pod.dual_imu_decoupler import AlignedPose, Extrinsics, ImuSample
from pod.fusion_kalman import (
    ODD_RANGE,
    KalmanTracker,
    RadarDetection,
    alert_allowed,
    range_qualified,
    warning_policy,
)
from pod.mount import MATERIALS, VEHICLES, Mount
from pod.radar_fmcw import ChirpProfile
from protocol.hazard_packet import Kind
from protocol.link_transport import RegulatoryComplianceError
from sim.physics.geometry_ssd import warning_sweep
from sim.replay.adverse_weather_sim import calibrated_fixture, weather_replay


def test_all_braking_scenarios() -> None:
    fixed = covered = inhibited = 0
    for row in warning_sweep():
        policy = warning_policy(row.speed_kmh, row.friction, row.grade)
        fixed += row.shortfall_m == 0
        if row.ssd_m > 150:
            assert policy.advisory == ODD_RANGE
            inhibited += 1
        else:
            assert policy.advisory is None
            assert policy.horizon_s * row.speed_kmh / 3.6 + 1e-9 >= row.ssd_m
            covered += 1
    assert (fixed, covered, inhibited) == (6, 21, 3)
    assert warning_policy(80, 0.35).horizon_s == pytest.approx(7.032, abs=0.005)
    assert warning_policy(80, 0.35, qualified_m=100).advisory == ODD_RANGE
    assert not alert_allowed(Kind.POTHOLE, 40, heavy_rain=True)
    assert not alert_allowed(Kind.POTHOLE, 40, standing_water=True)
    assert not alert_allowed(Kind.LANE, 44.99)
    assert not alert_allowed(Kind.FCW, 19.99)
    assert alert_allowed(Kind.FCW, 19.99, imminent=True)


def test_adaptive_tracker_and_explicit_inhibit() -> None:
    wet = weather_replay(rain_mm_h=50, start_range_m=120, speed_kmh=80)
    assert wet[2].packet.threats and not wet[2].advisory
    dry = weather_replay(mor_m=1000, start_range_m=120, speed_kmh=80)
    assert not dry[2].packet.threats
    beyond = weather_replay(rain_mm_h=50, speed_kmh=100)
    assert all(f.advisory == ODD_RANGE and not f.packet.threats for f in beyond)


@pytest.mark.parametrize("rate", [20, 40])
def test_radar_screen(rate: int) -> None:
    assert ChirpProfile(frame_rate_hz=rate, average_eirp_dbm=50, peak_eirp_dbm=55,
                        unwanted_dbm_mhz=-30).bandwidth_ghz == 4
    for bad in (dict(start_ghz=76.99), dict(start_ghz=77.01), dict(bandwidth_ghz=4.01),
                dict(average_eirp_dbm=50.1, peak_eirp_dbm=55.0), dict(peak_eirp_dbm=55.1),
                dict(unwanted_dbm_mhz=-29.99)):
        with pytest.raises(RegulatoryComplianceError):
            ChirpProfile(frame_rate_hz=rate, **bad)
    for distance in (5, 25, 50, 100, 150):
        tolerance = max(0.5, 0.02 * distance)
        assert range_qualified(distance, distance + tolerance)
        assert not range_qualified(distance, distance + tolerance + 0.001)


@pytest.mark.parametrize("vehicle", VEHICLES)
@pytest.mark.parametrize("material", MATERIALS)
def test_hundred_remounts(vehicle: str, material: str) -> None:
    mount = Mount()
    tracker = KalmanTracker(mount=mount)
    for i in range(100):
        mount.remove()
        assert not tracker.alerts(72)
        gen = mount.attach(vehicle, material, keyed=i % 10 != 0, retained=i % 10 != 1)
        assert not tracker.alerts(72)
        yaw = 0.501 if i % 10 == 2 else 0.5
        pitch = -0.51 if i % 10 == 3 else 0.0
        valid = mount.verify(gen, yaw, pitch, certain=i % 10 != 4)
        assert valid == (i % 10 >= 5)
        assert not tracker.alerts(72)
        for n in range(3):
            tracker.step(i * 100_000 + n * 25_000,
                         (RadarDetection(30 - n * 0.5, 20, in_ego_path=True),))
            assert bool(tracker.alerts(72)) == (valid and n == 2)
        assert bool(mount.guidance) != valid
    mount.impact()
    assert not tracker.alerts(72)
    assert not mount.verify(gen, 0, 0, certain=True)


def sample(t: int, yaw_dps: float = 0) -> ImuSample:
    return ImuSample(t, np.array([0, 0, radians(yaw_dps)]), np.zeros(3))


def pose() -> AlignedPose:
    transform = Extrinsics(np.eye(3), np.zeros(3))
    result = AlignedPose(calibrated_fixture(), transform, transform, 0.1)
    result.anchor(0)
    return result


@pytest.mark.parametrize(("car", "head", "relative"), [(0, 150, 75), (60, 60, 0), (60, 0, -30)])
def test_relative_turns(car: int, head: int, relative: int) -> None:
    estimator = pose()
    for t in range(0, 500_001, 5000):
        result = estimator.update(sample(t, car), sample(t + 300, head), t + 300)
        if result is not None and car == 0:
            assert abs(result[0]) < 1e-8
    assert result == pytest.approx((car / 2, relative), abs=1e-6)
    estimator.mount.impact()
    assert estimator.update(sample(505_000), sample(505_000), 505_000) is None


def test_stale_skew_missing_drift_and_lever_transform() -> None:
    for brow, now in [(sample(5000), 15_001), (sample(6000), 6000), (None, 5000)]:
        estimator = pose()
        estimator.update(sample(0), sample(0), 0)
        assert estimator.update(sample(5000), brow, now) is None
        assert estimator.origin_accel is None
    estimator = pose()
    estimator.drift_dps = 101
    estimator.update(sample(0), sample(0), 0)
    assert estimator.update(sample(5000), sample(5000), 5000) is None
    transform = Extrinsics(np.array([[0., -1, 0], [1., 0, 0], [0., 0, 1]]),
                           np.array([1., 0, 0]))
    raw = ImuSample(0, np.array([0., 0, 1]), np.array([0., 1, 0]))
    _, origin = transform.transform(raw, np.zeros(3))
    assert np.allclose(origin, np.zeros(3))
