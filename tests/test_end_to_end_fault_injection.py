import pytest

from glasses.hud_desktop_sim import CrashSos, HeadNodMonitor
from protocol.hazard_packet import Kind, State, Weather
from sim.replay.adverse_weather_sim import (
    fault_replay,
    mirror_check,
    pothole_policy,
    weather_replay,
)


def test_dense_fog_truck_confirmation_and_rendering() -> None:
    rows = weather_replay()
    assert all(row.entropy_drop > 0.4 and row.packet.state == State.VISION_DEGRADED for row in rows)
    assert all(row.radar_power_retained > 0.90 for row in rows)
    assert rows[0].packet.threats == rows[1].packet.threats == ()
    confirmed = rows[2]
    assert confirmed.packet_delay_us is not None and confirmed.packet_delay_us < 10_000
    assert confirmed.time_us + confirmed.packet_delay_us - rows[0].time_us <= 120_000
    assert confirmed.packet.threats[0].kind == Kind.FCW
    assert confirmed.hud.chime == "left"
    assert {glyph.name for glyph in confirmed.hud.glyphs} == {"❯", "VISION LIMITED"}
    assert all(abs(glyph.x_deg or glyph.y_deg) == 8 for glyph in confirmed.hud.glyphs)


def test_heavy_rain_and_wet_radome() -> None:
    rain = weather_replay(mor_m=1000, rain_mm_h=50, wet_radome_drop_db=2)
    assert rain[0].packet.weather == Weather.RAIN | Weather.WET_RADOME
    assert 0 < rain[0].radar_power_retained < 0.6
    assert rain[2].packet.threats
    blocked = weather_replay(rain_mm_h=50, wet_radome_drop_db=9)
    assert all(row.packet.state == State.CRITICAL_FAULT and not row.hud.glyphs for row in blocked)


def test_mirror_check_and_pothole_speed_gate() -> None:
    vehicle, head, alarms = mirror_check(angular_rate_dps=150)
    assert vehicle == 0 and head == pytest.approx(75) and alarms == 0
    assert mirror_check(lateral_offset_m=1.6)[2] > 0
    assert pothole_policy(80, visual_detection=True, gps_map_hit=True) == (False, True)
    assert pothole_policy(80, visual_detection=True, gps_map_hit=False) == (False, False)
    assert pothole_policy(45, visual_detection=True, gps_map_hit=True) == (True, False)


@pytest.mark.parametrize("thermal", [False, True])
def test_fault_clears_composed_frame_deterministically(thermal: bool) -> None:
    initial, fault, latency = fault_replay(hard_thermal_fault=thermal)
    assert initial.glyphs
    assert fault.state == State.CRITICAL_FAULT and not fault.glyphs
    assert fault.green_nits == 0 and fault.chime is None and fault.hard_shutdown == thermal
    assert 0 <= latency < 15_000


def test_synthetic_sos_and_nod_events() -> None:
    alarm = CrashSos()
    assert not alarm.update(0, (15.9, 0, 0))
    assert not alarm.update(29_999_999, (0, 0, 1))
    assert alarm.update(30_000_000, (0, 0, 1))
    assert not alarm.update(30_000_001, (0, 0, 1))
    cancelled = CrashSos()
    assert not cancelled.update(0, (9, 0, 0))
    assert not cancelled.update(4_000_000, (0, 0, 1), cancel=True)
    assert not cancelled.update(31_000_000, (0, 0, 1))
    nods = HeadNodMonitor()
    for index in range(3):
        start = index * 2_000_000
        assert not nods.update(start, -20, highway=True)
        assert nods.update(start + 300_000, 0, highway=True) == (index == 2)
