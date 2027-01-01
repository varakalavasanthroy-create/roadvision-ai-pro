"""Time-aligned bench snapshots. Only radar contributes metric range and closing speed."""

import math
from collections import Counter
from dataclasses import dataclass

import numpy as np

from pod.bench.edge import Detection
from pod.bench.radar import MODES
from pod.bench.recovery import WetLatch
from pod.bench.rl_policy import Evidence, Proposal, shield
from pod.bench.sensors import Motion, attitude, level_pose, pair_ok
from pod.bench.streams import Fix, RadarFrame
from pod.calibration.online_mount_calibrator import OnlineMountCalibrator
from pod.fusion_kalman import Calibration, KalmanTracker, RadarDetection, alert_allowed
from pod.mount import Mount
from pod.perception_interfaces import SURFACE
from pod.radar_fmcw import BlockageMonitor, radar_health, reject_near_field_clutter
from protocol.hazard_packet import HazardPacket, Kind, State, Threat, Weather, surface_kind
from sim.physics.geometry_ssd import wet_lead_s


@dataclass(frozen=True)
class Snapshot:
    at_us: int
    radar: RadarFrame
    image_us: int
    objects: tuple[Detection, ...]
    imu: tuple[Motion, ...]
    fix_us: int
    fix: Fix
    light: str
    profile: str
    # Dry and current measurements of the SAME tracked reference, never scene maxima.
    reference: tuple[float, float] | None
    obscured: bool = False
    failed_imu: int | None = None
    holdover: bool = False
    thermal: str = "normal"
    lux: float | None = None
    noise_rise_db: float = 0
    pressure_psi: float | None = None
    vision_available: bool = True


@dataclass(frozen=True)
class Hazard:
    label: str
    distance_m: float
    ttc_s: float
    lateral_offset_m: float
    confidence: float
    source_flags: tuple[str, ...]

    def record(self) -> dict[str, object]:
        return {"class": self.label, **{k: v for k, v in vars(self).items() if k != "label"}}


class Fusion:
    def __init__(
        self,
        calibration: Calibration,
        mount: Mount,
        session_id: int,
        *,
        policy: Proposal | None = None,
        alignment: OnlineMountCalibrator | None = None,
    ) -> None:
        if alignment and alignment.mount is not mount:
            raise ValueError("alignment generation mismatch")
        self.alignment = alignment
        self.ego: tuple[int, float] | None = None
        self.policy = policy
        self.tracker = KalmanTracker(mount=mount)
        self.calibration = calibration
        self.session_id = session_id
        self.seq = 0
        self.last_frame: int | None = None
        self.wet = WetLatch()
        self.blockage = BlockageMonitor()
        self.wet_advisory: str | None = None
        self.geofence_advisory: str | None = None
        self.last_image = -1
        self.last_fix: tuple[int, Fix] | None = None
        self.shock = False
        self.request_reacquisition = False
        self.was_isolated = False

    def step(self, s: Snapshot, tx_us: int) -> tuple[HazardPacket, list[Hazard]]:
        self.seq += 1
        self.wet_advisory = None
        self.geofence_advisory = None
        self.request_reacquisition = False
        self.shock = False
        weather = {"fog": Weather.FOG, "monsoon": Weather.RAIN, "highway": Weather.CLEAR}[s.profile]

        def withdraw(reason: State) -> tuple[HazardPacket, list[Hazard]]:
            self.tracker.tracks.clear()
            return HazardPacket(
                self.seq, tx_us, reason, weather, session_id=self.session_id, observed_us=tx_us
            ), []

        cal = self.alignment
        if cal and s.imu:
            cal.monitor(
                s.at_us,
                math.hypot(*s.imu[0].accel_mps2) / 9.80665,
                retained=cal.mount.mount_class is not None,
            )
            cal.ready(s.at_us)
        if (
            s.reference is None
            or min(s.at_us, s.fix_us, s.image_us, *(m.edge_us for m in s.imu)) < 0
            or len(s.imu) != (2 if s.failed_imu is None else 1)
        ):
            self.wet.clear = 0
            return withdraw(State.RADAR_BLOCKED)
        dry, current = s.reference
        if not all(math.isfinite(v) for v in s.reference):
            self.wet.clear = 0
            return withdraw(State.RADAR_BLOCKED)
        health = radar_health(dry, current, True)
        rain_or_film = s.profile == "monsoon" or health.wet_radome or self.wet.wet
        if (
            s.fix.valid
            and s.fix.speed_mps is not None
            and 0 <= s.fix.speed_mps <= 150
            and 0 <= tx_us - s.fix_us <= 100000
            and not s.holdover
        ):
            if wet_lead_s(s.fix.speed_mps * 3.6, rain_or_film, s.pressure_psi):
                self.wet_advisory = "WET_HYDROPLANE_RISK"
        invalid_noise = not math.isfinite(s.noise_rise_db)
        blocked = self.blockage.observe(
            s.at_us,
            dry - current,
            0 if invalid_noise else s.noise_rise_db,
            invalid_noise or s.radar.interference is True,
            frame_id=s.radar.frame_id,
        )
        # Corrupt, interfered and noisy returns may set the immediate veto,
        # but must never contribute to the dry recovery count.
        if self.blockage.untrusted:
            self.wet.clear = 0
        if not self.blockage.untrusted or health.wet_radome:
            self.wet.update(s.at_us, dry - current)
        if self.wet.wet:
            weather |= Weather.WET_RADOME
        if self.wet.wet or health.blocked or blocked:
            return withdraw(State.RADAR_BLOCKED)
        if self.last_frame is not None and (s.radar.frame_id - self.last_frame) & 0xFFFFFFFF != 1:
            self.tracker.tracks.clear()
            if not 0 < ((s.radar.frame_id - self.last_frame) & 0xFFFFFFFF) < 2**31:
                return withdraw(State.CRITICAL_FAULT)
        self.last_frame = s.radar.frame_id
        previous = self.tracker.timestamp_us
        # A late frame may seed the next track, never complete a >50 ms D1 window.
        if previous is not None and s.at_us - previous > self.tracker.period_us:
            self.tracker.tracks.clear()
        if (
            s.thermal not in ("normal", "dim")
            or (cal is None and not self.tracker.mount.enabled)
            or previous is not None
            and s.at_us - previous < self.tracker.period_us
            or not 0 <= tx_us - s.at_us <= 25000
            or (
                s.vision_available
                and (
                    not 0 <= tx_us - s.image_us <= 35000
                    or abs(s.at_us - s.image_us) > 25000
                    or s.image_us <= self.last_image
                )
            )
            or (not s.vision_available and (s.image_us != 0 or bool(s.objects)))
            or not 0 <= tx_us - s.fix_us <= 100000
            or (
                self.last_fix is not None
                and (
                    s.fix_us < self.last_fix[0]
                    or (s.fix_us == self.last_fix[0] and s.fix != self.last_fix[1])
                )
            )
            or not s.fix.valid
            or s.fix.speed_mps is None
            or not 0 <= s.fix.speed_mps <= 150
            or (len(s.imu) == 2 and not pair_ok(s.imu[0], s.imu[1], s.at_us))
            or not 0 <= s.at_us - s.imu[0].edge_us <= 10_000
        ):
            return withdraw(State.CRITICAL_FAULT)
        if self.was_isolated != (s.failed_imu is not None):
            # Never reuse isolated-IMU matches to complete normal confirmation.
            self.tracker.tracks.clear()
        self.was_isolated = s.failed_imu is not None
        self.last_fix = s.fix_us, s.fix
        if s.vision_available:
            self.last_image = s.image_us
        try:
            pose = (
                attitude(s.imu[0], s.imu[1])
                if len(s.imu) == 2
                else level_pose(*s.imu[0].accel_mps2)
            )
        except ValueError:
            return withdraw(State.CRITICAL_FAULT)
        if cal:
            speed = s.fix.speed_mps
            steady = (
                self.ego is not None
                and 0 < s.at_us - self.ego[0] <= 25000
                and abs(speed - self.ego[1]) < 0.05
                and not s.holdover
                and len(s.imu) == 2
                and all(math.hypot(*m.gyro_rads) < 0.015 for m in s.imu)
            )
            self.ego = s.at_us, speed
            ax, ay, az = (
                sum(axis) / len(s.imu) for axis in zip(*(m.accel_mps2 for m in s.imu), strict=True)
            )
            if not cal.update(s.at_us, (ax, ay, az), speed, s.radar.points, steady=steady):
                return withdraw(State.RADAR_BLOCKED)
        self.shock = pose.shock
        adverse = (
            not s.vision_available
            or s.light in ("night", "glare")
            or s.obscured
            or s.failed_imu is not None
            or s.holdover
        )
        if adverse:
            weather |= Weather.OPTICAL_OBSCURATION
        mode = MODES[s.profile]
        detections = []
        # Provisional radar tracks can request a fresh visual acquisition but
        # cannot supply an alert or count towards a labelled confirmation.
        provisional: list[RadarDetection] = []
        matches: list[tuple[float, float, Detection]] = []
        # Radar confirmation is mandatory even when vision persists under glare.
        for p in s.radar.points:
            x, y, z = cal.correct(p) if cal else pose.level(p.right_m, p.forward_m, p.up_m)
            lateral = abs(x) + (cal.lateral_bound(p.range_m) if cal else 0)
            if y <= 0 or p.snr_db < mode.minimum_db or not 0 < p.range_m <= 150:
                continue
            pixel = self.calibration.project(np.array([x, -z, y]))
            hits = [
                b for b in s.objects if b.score >= 0.5 and pixel is not None and b.contains(pixel)
            ]
            if reject_near_field_clutter(p.range_m, 50 if mode.clutter else 0, False):
                continue
            if len(hits) != 1:
                if (
                    not s.objects
                    and pixel is not None
                    and len(s.radar.points) == 1
                    and lateral <= 1.5
                    and p.closing_mps > 0
                    and p.range_m >= 5
                    and not s.holdover
                    and s.failed_imu is None
                    and s.thermal == "normal"
                ):
                    provisional.append(
                        RadarDetection(
                            p.range_m,
                            p.closing_mps,
                            math.degrees(math.atan2(x, y)),
                            in_ego_path=True,
                        )
                    )
                continue
            if hits[0].label in SURFACE and not alert_allowed(
                Kind.POTHOLE, s.fix.speed_mps * 3.6, heavy_rain=mode.clutter
            ):
                continue
            detections.append(
                RadarDetection(
                    p.range_m,
                    p.closing_mps,
                    math.degrees(math.atan2(x, y)),
                    in_ego_path=lateral <= 1.5,
                    label=hits[0].label,
                )
            )
            matches.append((math.degrees(math.atan2(x, y)), p.range_m, hits[0]))
        # Do not manufacture two independent tracks from one unclustered visual box.
        uses = Counter(box for _, _, box in matches)
        self.tracker.step(
            s.at_us,
            tuple(d for d, (_, _, box) in zip(detections, matches, strict=True) if uses[box] == 1)
            + tuple(provisional),
        )
        threats = []
        hazards = []
        alerts = self.tracker.alerts(
            s.fix.speed_mps * 3.6,
            friction=0.35 if s.profile in ("fog", "monsoon") else 0.70,
            rain_or_film=rain_or_film,
            pressure_psi=s.pressure_psi,
            radar_horizon_only=s.holdover or s.failed_imu is not None,
        )
        if provisional:
            # Never transmit an unmatched return. Request just one extra burst
            # at the third matched closing sample, including potential clutter.
            self.request_reacquisition = bool(alerts) and any(
                t.label is None and t.closing_frames == 3 for t in self.tracker.tracks.values()
            )
            alerts = ()
        for t in alerts:
            match = [
                box
                for angle, dist, box in matches
                if round(angle * 100) == t.azimuth_cdeg and abs(dist - t.distance_dm / 10) < 1
            ]
            if len(match) != 1 or match[0].score <= 0.9 or t.confidence_pct <= 90:
                continue
            box = match[0]
            flags: tuple[str, ...] = ("radar", "vision", "imu", "gnss")
            if self.wet_advisory:
                flags += (self.wet_advisory,)
            if s.failed_imu is not None:
                flags += (f"imu_{s.failed_imu}_fault",)
            if s.holdover:
                if t.ttc_ms > 2000 or box.label in SURFACE:
                    continue
                flags += ("gnss_holdover",)
            if not s.holdover and box.label in s.fix.near:
                flags += ("map",)
            if box.label == "pothole" and self.shock:
                flags += ("shock",)
            confidence = min(t.confidence_pct / 100, box.score)
            kind = Kind.POTHOLE if box.label in SURFACE else Kind.FCW
            if kind != t.kind:
                continue
            if kind == Kind.POTHOLE and (mode.clutter or s.fix.speed_mps * 3.6 > 45):
                continue
            hazards.append(
                Hazard(
                    box.label,
                    t.distance_dm / 10,
                    t.ttc_ms / 1000,
                    t.distance_dm / 10 * math.sin(math.radians(t.azimuth_cdeg / 100)),
                    confidence,
                    flags,
                )
            )
            evidence = Evidence(
                box.score,
                s.light == "glare" or (s.lux is not None and s.lux > 50000),
                True,
                "map" in flags,
            )
            if not shield(
                kind,
                eligible=s.failed_imu is None
                and s.thermal == "normal"
                and not (adverse and kind != Kind.FCW),
                evidence=evidence,
                policy=self.policy,
            ):
                continue
            threats.append(
                Threat(
                    surface_kind(box.label) if kind == Kind.POTHOLE else kind,
                    round(100 * confidence),
                    t.azimuth_cdeg,
                    t.distance_dm,
                    t.closing_cms,
                    t.ttc_ms,
                )
            )
        if (
            "nh_blackspot" in s.fix.near
            and not adverse
            and s.thermal == "normal"
            and not threats
            and not hazards
            and not self.wet_advisory
            and not self.tracker.advisory
        ):
            self.geofence_advisory = "NH_BLACKSPOT_AHEAD"
        # Only fresh ego speed selects the stopping envelope. No GNSS or
        # map match supplies radar measurements or substitutes for confirmation.
        # Date actual observations, never the time of transmission.
        oldest = min(
            s.at_us, s.image_us if s.vision_available else s.at_us, *(m.edge_us for m in s.imu)
        )
        return HazardPacket(
            self.seq,
            tx_us,
            State.VISION_DEGRADED if adverse else State.NOMINAL_FUSION,
            weather,
            tuple(threats),
            session_id=self.session_id,
            observed_us=oldest,
        ), hazards
