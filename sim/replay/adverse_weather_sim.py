"""Deterministic synthetic sensor-to-glasses replay and passive fault injection."""
from dataclasses import dataclass
from math import isfinite

import numpy as np
from numpy.typing import NDArray

from glasses.hud_desktop_sim import DesktopHud, Frame
from pod.dual_imu_decoupler import DualImu
from pod.fusion_kalman import KalmanTracker, RadarDetection, alert_allowed
from pod.mount import Mount
from pod.radar_fmcw import radar_health, reject_near_field_clutter
from pod.vision_entropy import VisionMonitor, optical_score
from protocol.hazard_packet import HazardPacket, Kind, State, Weather
from protocol.link_transport import WATCHDOG_US, Receiver, SimulatedLink
from sim.physics.atmosphere import (
    extinction_from_mor,
    fog_loss_db,
    fog_water_content,
    radar_power_retention,
    radar_rain_budget_db,
    transmittance,
)


@dataclass(frozen=True)
class ReplayFrame:
    time_us: int
    entropy_drop: float
    packet: HazardPacket
    packet_delay_us: int | None
    hud: Frame
    radar_power_retained: float
    advisory: str | None = None


def street_image(seed: int = 49) -> NDArray[np.uint8]:
    random = np.random.default_rng(seed)
    return random.integers(16, 238, (96, 128), dtype=np.uint8)


def calibrated_fixture() -> Mount:
    """Explicitly registered synthetic attachment for isolated detector regressions."""
    mount = Mount()
    generation = mount.attach("hatchback", "painted_metal", keyed=True, retained=True)
    mount.verify(generation, 0, 0, certain=True)
    return mount


def weather_replay(*, mor_m: float = 10, rain_mm_h: float = 0, start_range_m: float = 80,
                   speed_kmh: float = 80, num_frames: int = 5,
                   wet_radome_drop_db: float = 0, frame_rate_hz: int = 40) -> tuple[ReplayFrame, ...]:
    clear = street_image()
    monitor = VisionMonitor(optical_score(clear))
    tracker = KalmanTracker(frame_rate_hz=frame_rate_hz, mount=calibrated_fixture())
    link = SimulatedLink()
    hud = DesktopHud(Receiver(link.session))
    speed = speed_kmh / 3.6
    rows: list[ReplayFrame] = []
    for index in range(num_frames):
        now = 1_000_000 + tracker.period_us * index
        distance = start_range_m - index * speed / tracker.frame_rate_hz
        if distance <= 0:
            break
        optical = transmittance(extinction_from_mor(mor_m), min(12, distance))
        image = np.rint(clear * optical + 130 * (1 - optical)).astype(np.uint8)
        drop, degraded = monitor.update(image)
        health = radar_health(0, -wet_radome_drop_db, rain_mm_h > 0)
        state = (State.CRITICAL_FAULT if health.blocked and degraded else
                 State.RADAR_BLOCKED if health.blocked else
                 State.VISION_DEGRADED if degraded else State.NOMINAL_FUSION)
        flags = Weather.FOG if mor_m <= 50 else Weather.CLEAR
        if degraded:
            flags |= Weather.OPTICAL_OBSCURATION
        if rain_mm_h:
            flags |= Weather.RAIN
        if health.wet_radome:
            flags |= Weather.WET_RADOME
        losses = radar_rain_budget_db(
            rain_mm_h, distance, film_two_way_db=health.wet_antenna_attenuation_db
        ) + fog_loss_db(77, 293.15, fog_water_content(mor_m, 2.2), distance)
        detections = () if health.blocked or reject_near_field_clutter(
            distance, rain_mm_h, corroborated=False
        ) else (RadarDetection(distance, speed, -0.3, in_ego_path=True),)
        tracker.step(now, detections)
        packet = HazardPacket(index, now, state, flags, tracker.alerts(
            speed_kmh, friction=0.35 if rain_mm_h > 0 or mor_m <= 50 else 0.70
        ),
                              session_id=link.session.session_id, observed_us=now)
        delivery = link.transmit(packet)
        # The link coalesces unchanged snapshots between event/heartbeat dispatches.
        tick_us = now
        if delivery is not None:
            tick_us = delivery.at_us
            if not hud.receiver.accept(delivery, tick_us):
                raise RuntimeError("fresh replay packet rejected")
        rows.append(ReplayFrame(now, drop, packet, tick_us - now if delivery else None,
                                hud.tick(tick_us, 38, 38, 60),
                                radar_power_retention(losses), tracker.advisory))
    return tuple(rows)


def mirror_check(*, angular_rate_dps: float = 150, duration_s: float = 0.5,
                 lateral_offset_m: float = 0.0) -> tuple[float, float, int]:
    if not all(isfinite(v) for v in (angular_rate_dps, duration_s, lateral_offset_m)):
        raise ValueError("nonfinite mirror-check input")
    imu, alarms = DualImu(), 0
    chassis, head = 0.0, 0.0
    for _ in range(round(duration_s * 200)):
        chassis, head = imu.update(np.zeros(3), np.array([0, 0, angular_rate_dps]), 0.005)
        lane_margin_m = 1.75 - abs(lateral_offset_m + 12 * np.tan(np.deg2rad(chassis)))
        if lane_margin_m <= 0.35 and alert_allowed(Kind.LANE, 80):
            alarms += 1
    return chassis, head, alarms


def pothole_policy(speed_kmh: float, *, visual_detection: bool,
                   gps_map_hit: bool, heavy_rain: bool = False, standing_water: bool = False) -> tuple[bool, bool]:
    visual = visual_detection and alert_allowed(
        Kind.POTHOLE, speed_kmh, heavy_rain=heavy_rain, standing_water=standing_water
    )
    return visual, gps_map_hit and not visual


def optical_extinction_us(*, independent: bool, scheduler_stalled: bool,
                          refresh_phase_us: float = 0, watchdog_us: int = 5_000,
                          disable_us: int = 1_000, decay_us: int = 2_000) -> float | None:
    """Trigger-to-dark model. A phase of zero means just after the refresh latch.

    Hardware budgets are design inputs awaiting photodiode validation. The
    independent path monitors real progress and cuts enable without a redraw.
    Software is given ideal zero scheduling and zero optical delay as a lower bound.
    """
    period_us = 1_000_000 / 60
    if not 0 <= refresh_phase_us < period_us:
        raise ValueError("invalid display phase")
    if independent:
        if not all(isfinite(v) and v >= 0 for v in (watchdog_us, disable_us, decay_us)):
            raise ValueError("invalid watchdog path")
        return watchdog_us + disable_us + decay_us
    return None if scheduler_stalled else period_us - refresh_phase_us


def fault_replay(*, hard_thermal_fault: bool,
                 scheduler_stalled: bool = False) -> tuple[Frame, Frame, int]:
    link = SimulatedLink()
    hud = DesktopHud(Receiver(link.session))
    initial = HazardPacket(1, 1_000_000, State.VISION_DEGRADED,
                           session_id=link.session.session_id, observed_us=1_000_000)
    delivery = link.transmit(initial)
    if delivery is None or not hud.receiver.accept(delivery, delivery.at_us):
        raise RuntimeError("fault replay requires an initial valid frame")
    latency = optical_extinction_us(independent=True, scheduler_stalled=scheduler_stalled)
    assert latency is not None
    delay = int(latency)
    if hard_thermal_fault:
        before = hud.tick(1_005_000, 38, 38, 60)
        fault_us = 1_005_001
        return before, _dark_frame(hud, fault_us + delay, True, scheduler_stalled), delay
    for tx_us in range(1_020_000, 1_160_000, 20_000):
        lost = HazardPacket((tx_us - 1_000_000) // 20_000 + 1, tx_us, initial.state,
                            session_id=link.session.session_id, observed_us=tx_us)
        if link.transmit(lost, wifi=False, ble=False) is not None:
            raise RuntimeError("dropout replay inadvertently delivered a heartbeat")
    before = hud.tick(1_150_000, 38, 38, 60)
    # Age crosses the inclusive 150 ms limit before the last-receipt timer expires.
    fault_us = initial.observed_us + WATCHDOG_US + 1
    return before, _dark_frame(hud, fault_us + delay, False, scheduler_stalled), delay


def _dark_frame(hud: DesktopHud, now_us: int, thermal: bool, stalled: bool) -> Frame:
    if stalled:
        # Observable gated output. No call into the stalled renderer is possible.
        return Frame(State.CRITICAL_FAULT, hard_shutdown=thermal)
    return hud.tick(now_us, 43 if thermal else 38, 38, 60)


if __name__ == "__main__":
    for row in weather_replay():
        print(f"{row.time_us} µs | optical score drop {row.entropy_drop:.1%} | {row.hud.preview()}")
