"""Production FCW horizon, D1 continuity and veto boundary conditions."""

from dataclasses import replace

import pytest

from pod.bench.edge import Detection
from pod.bench.fusion import Snapshot
from pod.bench.loop import scenario
from pod.bench.streams import Point
from pod.fusion_kalman import ODD_RANGE, KalmanTracker, RadarDetection, Track, warning_policy
from sim.replay.adverse_weather_sim import calibrated_fixture, weather_replay


@pytest.mark.parametrize("speed", (40, 60, 80, 100))
def test_stopping_envelopes(speed: int) -> None:
    dry, wet = (warning_policy(speed, mu) for mu in (0.70, 0.35))
    assert wet.horizon_s > dry.horizon_s >= 4
    v = speed / 3.6
    for p, mu in ((wet, 0.35), (dry, 0.70)):
        assert p.ssd_m == pytest.approx(v * (0.12 + 2.5) + v**2 / (2 * 9.80665 * mu))
        assert p.horizon_s * v >= p.ssd_m + 15
        assert (p.advisory == ODD_RANGE) == (p.ssd_m > 150)
    assert (wet.advisory == ODD_RANGE) == (speed == 100)


def test_intact_d1_and_strict_probability(monkeypatch: pytest.MonkeyPatch) -> None:
    tracker = KalmanTracker(mount=calibrated_fixture())
    for i, at in enumerate((0, 25000, 50001, 75001, 100001)):
        tracker.step(at, (RadarDetection(150 - 20 * at / 1e6, 20, in_ego_path=True),))
        assert not tracker.alerts(80, friction=0.35)
        if i == 2:
            assert next(iter(tracker.tracks.values())).closing_frames == 1
    monkeypatch.setattr(Track, "probability", lambda self, h: 0.90)
    assert not tracker.alerts(80, friction=0.35)
    monkeypatch.setattr(Track, "probability", lambda self, h: 0.91)
    assert tracker.alerts(80, friction=0.35)
    assert not tracker.alerts(100, friction=0.35)


def truck(s: Snapshot, i: int, profile: str) -> Snapshot:
    speed = 80 / 3.6
    p = Point(0, 150 - speed * i / 40, 0, speed, 25, 10)
    return replace(
        s,
        radar=replace(s.radar, points=(p,)),
        profile=profile,
        light="day",
        fix=replace(s.fix, speed_mps=speed),
        objects=(Detection("vehicle", 0.98, (300, 300, 340, 340)),),
    )


@pytest.mark.parametrize("profile", ("highway", "fog", "monsoon"))
def test_bench_and_replay_select_same_surface(profile: str) -> None:
    fusion, frames = scenario()
    replay = weather_replay(
        mor_m=10 if profile == "fog" else 1000,
        rain_mm_h=50 if profile == "monsoon" else 0,
        start_range_m=150,
    )
    for i, s in enumerate(frames[:3]):
        packet, _ = fusion.step(truck(s, i, profile), s.at_us + 500)
        assert (
            bool(packet.threats)
            == bool(replay[i].packet.threats)
            == (i == 2 and profile != "highway")
        )
        if packet.threats:
            assert packet.threats[0].distance_dm == 1489 and packet.threats[0].confidence_pct > 90


@pytest.mark.parametrize(
    "fault", ("wet", "imu", "thermal", "off_path", "holdover", "ambiguous", "glare")
)
def test_no_horizon_bypass(fault: str) -> None:
    fusion, frames = scenario()
    for i, s in enumerate(frames[:3]):
        snap = truck(s, i, "fog")
        if fault == "wet":
            snap = replace(snap, reference=(20, 18))
        elif fault == "imu":
            snap = replace(snap, imu=snap.imu[:1], failed_imu=2)
        elif fault == "thermal":
            snap = replace(snap, thermal="off")
        elif fault == "off_path":
            snap = replace(
                snap, radar=replace(snap.radar, points=(replace(snap.radar.points[0], right_m=3),))
            )
        elif fault == "holdover":
            snap = replace(snap, holdover=True)
        elif fault == "ambiguous":
            snap = replace(snap, objects=snap.objects * 2)
        else:
            snap = replace(snap, light="glare", radar=replace(snap.radar, points=()))
        assert not fusion.step(snap, s.at_us + 500)[0].threats
        assert not fusion.request_reacquisition


def test_unlabelled_returns_only_request_a_new_burst() -> None:
    fusion, frames = scenario()
    for i in range(6):
        snap = truck(frames[0], i, "fog")
        at = snap.at_us + i * 25000
        snap = replace(
            snap,
            at_us=at,
            image_us=at,
            fix_us=at,
            radar=replace(snap.radar, frame_id=i),
            imu=tuple(replace(m, edge_us=at) for m in snap.imu),
            objects=() if i < 3 else snap.objects,
        )
        packet, _ = fusion.step(snap, at + 500)
        assert fusion.request_reacquisition == (i == 2)
        assert bool(packet.threats) == (i == 5)
