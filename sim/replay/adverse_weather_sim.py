"""Deterministic synthetic sensor-to-glasses replay and passive fault injection."""
from dataclasses import dataclass
from math import isfinite

import numpy as np
from numpy.typing import NDArray

from glasses.hud_desktop_sim import DesktopHud, Frame
from pod.dual_imu_decoupler import DualImu
from pod.fusion_kalman import KalmanTracker, RadarDetection, alert_allowed
from pod.radar_fmcw import radar_health, reject_near_field_clutter
from pod.vision_entropy import VisionMonitor, optical_score
from protocol.hazard_packet import HazardPacket, Kind, State, Weather
from protocol.link_transport import SimulatedLink
from sim.physics.atmosphere import (
    extinction_from_mor,
    fog_loss_db,
    fog_water_content,
    radar_power_retention,
    rain_loss_db,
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


def street_image(seed: int = 49) -> NDArray[np.uint8]:
    random = np.random.default_rng(seed)
    return random.integers(16, 238, (96, 128), dtype=np.uint8)


def weather_replay(*, mor_m: float = 10, rain_mm_h: float = 0, start_range_m: float = 80,
                   speed_kmh: float = 80, num_frames: int = 5,
                   wet_radome_drop_db: float = 0) -> tuple[ReplayFrame, ...]:
    clear = street_image()
    monitor = VisionMonitor(optical_score(clear))
    tracker, link, hud = KalmanTracker(), SimulatedLink(), DesktopHud()
    speed = speed_kmh / 3.6
    rows: list[ReplayFrame] = []
    for index in range(num_frames):
        now = 1_000_000 + 50_000 * index
        distance = start_range_m - index * 0.05 * speed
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
        losses = (rain_loss_db(rain_mm_h, distance)
                  + fog_loss_db(77, 293.15, fog_water_content(mor_m, 2.2), distance)
                  + health.wet_antenna_attenuation_db)
        detections = () if health.blocked or reject_near_field_clutter(
            distance, rain_mm_h, corroborated=False
        ) else (RadarDetection(distance, speed, -4, in_ego_path=True),)
        tracker.step(now, detections)
        packet = HazardPacket(index, now, state, flags, tracker.alerts(speed_kmh))
        delivery = link.transmit(packet)
        if delivery is None or not hud.receiver.accept(delivery.wire, delivery.at_us):
            raise RuntimeError("nominal replay packet was not delivered")
        rows.append(ReplayFrame(now, drop, packet, delivery.at_us - now,
                                hud.tick(delivery.at_us, 38, 38, 60),
                                radar_power_retention(losses)))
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
                   gps_map_hit: bool) -> tuple[bool, bool]:
    visual = visual_detection and alert_allowed(Kind.POTHOLE, speed_kmh)
    return visual, gps_map_hit and not visual


def fault_replay(*, hard_thermal_fault: bool) -> tuple[Frame, Frame, int]:
    hud, link = DesktopHud(), SimulatedLink()
    initial = HazardPacket(1, 1_000_000, State.VISION_DEGRADED)
    delivery = link.transmit(initial)
    if delivery is None or not hud.receiver.accept(delivery.wire, delivery.at_us):
        raise RuntimeError("fault replay requires an initial valid frame")
    if hard_thermal_fault:
        before = hud.tick(1_005_000, 38, 38, 60)
        return before, hud.tick(1_010_000, 43, 38, 60), 5_000
    for tx_us in range(1_020_000, 1_160_000, 20_000):
        lost = HazardPacket((tx_us - 1_000_000) // 20_000 + 1, tx_us, initial.state)
        if link.transmit(lost, wifi=False, ble=False) is not None:
            raise RuntimeError("dropout replay inadvertently delivered a heartbeat")
    before = hud.tick(1_150_000, 38, 38, 60)
    return before, hud.tick(1_155_000, 38, 38, 60), 5_000


if __name__ == "__main__":
    for row in weather_replay():
        print(f"{row.time_us} µs | optical score drop {row.entropy_drop:.1%} | {row.hud.preview()}")
