"""Regression bounds for Architecture C. Parameters await fixture qualification."""
import math

import pytest

from pod.fusion_kalman import KalmanTracker, RadarDetection
from pod.time_sync import PpsClock, Sensor, TimeSync, holdover_error_ms
from sim.physics.atmosphere import radar_rain_budget_db
from sim.physics.geometry_ssd import warning_envelope, warning_sweep
from sim.physics.thermal_battery import SolarSoak, preventive_power_w, thermal_transient
from sim.replay.adverse_weather_sim import calibrated_fixture


@pytest.mark.parametrize(("ambient", "cap", "upper"), [
    (25, 0.65, 28.32), (38, 0.5625, 40.9), (45, 0, 45.2),
])
def test_thermal_sweep(ambient: float, cap: float, upper: float) -> None:
    samples = [thermal_transient(ambient, t) for t in (0, 60, 120, 600, 3600)]
    assert all(row.power_w == pytest.approx(cap) for row in samples)
    for node in ("brow", "left_temple", "right_temple", "skin", "battery", "projector"):
        series = [row.nodes_c[node] for row in samples]
        assert series == sorted(series)
    assert samples[-1].contact_band_c == pytest.approx((upper - 0.4, upper))
    if cap:
        assert all(s.contact_band_c[1] <= 41 for s in samples)
        assert samples[2].nodes_c["skin"] == pytest.approx(
            ambient + 4.8 * cap * (1 - math.exp(-1))
        )
    assert preventive_power_w(38, uncertainty_c=0.6) == 0
    assert thermal_transient(38, 1, initial_c=41).power_w == 0


@pytest.mark.parametrize("peak", [60, 67.5, 75])
def test_soak_requires_survival_and_cooldown(peak: float) -> None:
    hot = thermal_transient(peak, 0)
    assert hot.power_w == 0
    assert thermal_transient(38, 3600, initial_c=peak).contact_band_c[1] <= 39
    for rating in (None, peak - 1):
        assert not SolarSoak(peak, rating).recover(38, 39, pack_and_unit_ok=True,
                                                   deliberate_reset=True)
    soak = SolarSoak(peak, 75)
    assert soak.inhibited
    assert not soak.recover(38.1, 39, pack_and_unit_ok=True, deliberate_reset=True)
    assert not soak.recover(38, 39.1, pack_and_unit_ok=True, deliberate_reset=True)
    assert not soak.recover(38, 39, pack_and_unit_ok=False, deliberate_reset=True)
    assert not soak.recover(38, 39, pack_and_unit_ok=True, deliberate_reset=False)
    assert soak.recover(38, 39, pack_and_unit_ok=True, deliberate_reset=True)
    assert not soak.inhibited


def test_tunnel_bound_at_use_and_reacquisition() -> None:
    clock = PpsClock(initial_error_ms=0.2, drift_ppm=20)
    clock.edge(0, 1_000_000)
    clock.edge(1_000_000, 2_000_000)
    assert clock.aligned_us(40_999_999) == 41_999_999
    with pytest.raises(ValueError, match="holdover"):
        clock.aligned_us(40_999_999, now_us=41_000_000)
    clock.edge(42_000_000, 43_000_000)
    with pytest.raises(ValueError, match="unlocked"):
        clock.aligned_us(42_000_000)
    clock.edge(43_000_000, 44_000_000)
    assert clock.aligned_us(43_500_000) == 44_500_000 and clock.epoch == 1
    with pytest.raises(ValueError, match="epoch"):
        clock.aligned_us(1_000_000)
    with pytest.raises(ValueError, match="backwards"):
        clock.aligned_us(43_000_000, now_us=42_999_999)


@pytest.mark.parametrize(("local", "ref"), [
    (3_000_000, 3_000_000), (2_000_000, 5_000_000), (2_050_000, 2_000_000),
    (2_000_000, 0), (2_000_000, 2_000_001),
])
def test_missed_pulse_and_reference_or_local_step(local: int, ref: int) -> None:
    clock = PpsClock()
    clock.edge(0, 0)
    clock.edge(1_000_000, 1_000_000)
    with pytest.raises(ValueError):
        clock.edge(local, ref)
    with pytest.raises(ValueError, match="unlocked"):
        clock.aligned_us(local)


def test_evaluation_clock_step_cannot_restore_holdover() -> None:
    clock = PpsClock()
    clock.edge(0, 0)
    clock.edge(1_000_000, 1_000_000)
    assert clock.aligned_us(2_000_000, now_us=2_000_500) == 2_000_000
    with pytest.raises(ValueError, match="backwards"):
        clock.aligned_us(2_000_000, now_us=2_000_001)
    with pytest.raises(ValueError, match="unlocked"):
        clock.aligned_us(2_000_000)


def test_expired_reference_inhibits_fusion_even_for_queued_data() -> None:
    sync = TimeSync()
    for clock in sync.clocks.values():
        clock.edge(0, 0)
        clock.edge(1_000_000, 1_000_000)
    captures = dict.fromkeys(Sensor, 1_000_001)
    assert sync.coincident(captures)
    assert not sync.coincident(captures, now=dict.fromkeys(Sensor, 41_000_000))
    for bad in (0, -1, math.nan, math.inf):
        with pytest.raises(ValueError):
            holdover_error_ms(0.2, bad, 1)


def test_independent_matched_closing_streak() -> None:
    tracker = KalmanTracker(mount=calibrated_fixture())
    assert tracker.frame_rate_hz == 40 and tracker.confirmation_ms == 50
    assert (120 - tracker.confirmation_ms, 80 - tracker.confirmation_ms) == (70, 30)
    with pytest.raises(ValueError):
        KalmanTracker(frame_rate_hz=30)
    for t in (0, 25_000, 75_000, 100_000, 125_000):
        tracker.step(t, (RadarDetection(30 - t / 50_000, 20, in_ego_path=True),))
        assert bool(tracker.alerts(72)) == (t == 125_000)
    for duplicate in (125_000, 125_001):
        with pytest.raises(ValueError):
            tracker.step(duplicate, ())


def test_rain_path_and_independent_film_term() -> None:
    h = radar_rain_budget_db(50, 100, film_two_way_db=0)
    v = radar_rain_budget_db(50, 100, film_two_way_db=0, polarization_tilt_deg=90)
    assert h == pytest.approx(3.76, abs=0.01)
    assert 2.25 < v < h
    assert radar_rain_budget_db(50, 100, film_two_way_db=2) == pytest.approx(h + 2)
    assert radar_rain_budget_db(0, 100, film_two_way_db=2) == 2
    with pytest.raises(ValueError):
        radar_rain_budget_db(50, 100, film_two_way_db=-1)


def test_actionable_envelopes() -> None:
    rows = warning_sweep()
    assert len(rows) == 24
    assert sum(row.shortfall_m > 0 for row in rows) == 18
    for row in rows:
        speed = row.speed_kmh / 3.6
        expected = speed * 2.62 + speed**2 / (2 * 9.80665 * (row.friction + row.grade))
        assert row.ssd_m == pytest.approx(expected)
        assert row.shortfall_m == pytest.approx(max(0, expected - 4 * speed))
    wet = warning_envelope(80, 0.35)
    assert wet.ssd_m == pytest.approx(130.2, abs=0.06)
    assert wet.horizon_m == pytest.approx(88.9, abs=0.05) and wet.shortfall_m > 41
    assert warning_envelope(40, 0.70).shortfall_m == 0
    with pytest.raises(ValueError):
        warning_envelope(60, 0.35, -0.35)
