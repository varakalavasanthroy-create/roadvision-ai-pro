import pytest

from glasses.hud_desktop_sim import CrashSos, DesktopHud, HeadNodMonitor
from protocol.hazard_packet import HazardPacket, Kind, State, Threat, Weather
from protocol.link_transport import Receiver, SimulatedLink
from sim.replay.adverse_weather_sim import (
    fault_replay,
    mirror_check,
    optical_extinction_us,
    pothole_policy,
    weather_replay,
)


def test_dense_fog_truck_confirmation_and_rendering() -> None:
    rows = weather_replay()
    assert all(row.entropy_drop > 0.4 and row.packet.state == State.VISION_DEGRADED for row in rows)
    assert all(row.radar_power_retained > 0.90 for row in rows)
    assert rows[0].packet.threats == rows[1].packet.threats == ()
    confirmed = rows[2]
    assert confirmed.packet_delay_us is not None and confirmed.packet_delay_us < 8_000
    assert confirmed.time_us + confirmed.packet_delay_us - rows[0].time_us <= 120_000
    assert confirmed.packet.threats[0].kind == Kind.FCW
    assert confirmed.hud.chime == "left"
    assert {glyph.name for glyph in confirmed.hud.glyphs} == {"❯", "VISION LIMITED"}
    assert all(abs(glyph.x_deg or glyph.y_deg) == 8 for glyph in confirmed.hud.glyphs)


def test_thermal_ble_only_and_glyph_priority() -> None:
    link = SimulatedLink(wifi_delay_us=0)
    hud = DesktopHud(Receiver(link.session))
    threats = tuple(
        Threat(k, 90, 100, 120, 10, 1500) for k in (Kind.SIGN, Kind.POTHOLE, Kind.LANE, Kind.FCW)
    )
    packet = HazardPacket(1, 0, State.NOMINAL_FUSION, threats=threats,
                          session_id=link.session.session_id, observed_us=0)
    delivery = link.transmit(packet)
    assert delivery and hud.receiver.accept(delivery, 0)
    cold = hud.tick(1, 40, 40, 0)
    assert cold.green_nits == 5 and not cold.ble_only
    assert [g.name for g in cold.glyphs] == ["❯"]
    hot = hud.tick(2, 40, 41.5, 0)
    assert hot.ble_only and not hot.glyphs and hot.green_nits == 0
    assert hot.chime == "right"
    assert hud.tick(3, 41.5, 40, 50).green_nits == 5
    assert hud.tick(4, 41.5, 40, 100).green_nits == 7.5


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


@pytest.mark.parametrize("thermal", [False, True])
def test_direct_enable_works_during_zephyr_stall(thermal: bool) -> None:
    before, dark, delay = fault_replay(hard_thermal_fault=thermal, scheduler_stalled=True)
    assert before.glyphs and not dark.glyphs and dark.green_nits == 0
    assert dark.hard_shutdown == thermal and delay == 8_000 < 15_000


def test_extinction_deadline_is_optical_and_strict() -> None:
    sw = optical_extinction_us(independent=False, scheduler_stalled=False)
    assert sw is not None and sw == pytest.approx(16_666.667) and sw > 15_000
    assert optical_extinction_us(independent=False, scheduler_stalled=True) is None
    for phase in (0, 8_333, 16_666):
        for stalled in (True, False):
            assert optical_extinction_us(independent=True, scheduler_stalled=stalled,
                                         refresh_phase_us=phase) == 8_000
    # A slow watchdog must expose a deadline violation, never clamp to the target.
    assert optical_extinction_us(independent=True, scheduler_stalled=True,
                                 watchdog_us=12_000) == 15_000


@pytest.mark.parametrize(("hz", "span"), [(40, 50_000), (20, 100_000)])
def test_primary_and_comparison_profile(hz: int, span: int) -> None:
    frames = weather_replay(frame_rate_hz=hz)
    assert frames[2].time_us - frames[0].time_us == span
    assert (frames[1].packet_delay_us is None) == (hz == 40)
    assert not frames[1].packet.threats and frames[2].packet.threats
    assert frames[2].packet_delay_us == 4_000
    assert bool(frames[2].hud.glyphs)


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
