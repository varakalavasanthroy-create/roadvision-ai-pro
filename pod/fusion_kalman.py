"""Radar-led multi-object tracker and uncertainty-aware alert policy."""
from dataclasses import dataclass
from math import erf, isfinite, sqrt

import numpy as np
from numpy.typing import NDArray

from pod.mount import Mount
from pod.perception_interfaces import SURFACE
from protocol.hazard_packet import Kind, Threat
from sim.physics.atmosphere import nonnegative
from sim.physics.geometry_ssd import warning_envelope, wet_lead_s

Matrix = NDArray[np.float64]


@dataclass(frozen=True)
class RadarDetection:
    range_m: float
    closing_m_s: float
    azimuth_deg: float = 0
    range_variance: float = 0.25
    speed_variance: float = 0.16
    in_ego_path: bool = False
    label: str | None = None

    def __post_init__(self) -> None:
        nonnegative(self.range_m, abs(self.closing_m_s), abs(self.azimuth_deg),
                    self.range_variance, self.speed_variance)
        if self.range_m == 0 or abs(self.azimuth_deg) > 180 or (
            min(self.range_variance, self.speed_variance) <= 0
        ):
            raise ValueError("invalid radar measurement")


@dataclass(frozen=True)
class CameraObservation:
    box_xyxy: tuple[float, float, float, float]
    range_m: float
    range_variance: float

    def __post_init__(self) -> None:
        left, top, right, bottom = self.box_xyxy
        nonnegative(self.range_m, self.range_variance, abs(left), abs(top), abs(right), abs(bottom))
        if min(self.range_m, self.range_variance) <= 0 or left >= right or top >= bottom:
            raise ValueError("invalid camera observation")


@dataclass(frozen=True)
class Calibration:
    rotation: Matrix
    translation_m: Matrix
    camera_matrix: Matrix

    def __post_init__(self) -> None:
        if (self.rotation.shape != (3, 3) or self.translation_m.shape != (3,)
                or self.camera_matrix.shape != (3, 3)
                or not all(np.isfinite(a).all() for a in (
                    self.rotation, self.translation_m, self.camera_matrix
                ))
                or not np.allclose(self.rotation.T @ self.rotation, np.eye(3), atol=1e-6)
                or not np.isclose(np.linalg.det(self.rotation), 1)
                or not np.allclose(self.camera_matrix[2], [0, 0, 1])
                or min(self.camera_matrix[0, 0], self.camera_matrix[1, 1]) <= 0):
            raise ValueError("invalid radar-camera calibration")

    def project(self, xyz_m: Matrix) -> tuple[float, float] | None:
        if xyz_m.shape != (3,) or not np.isfinite(xyz_m).all():
            raise ValueError("expected one 3-D point")
        camera = self.rotation @ xyz_m + self.translation_m
        if camera[2] <= 0:
            return None
        image = self.camera_matrix @ camera
        return float(image[0] / image[2]), float(image[1] / image[2])


def fuse_camera(detection: RadarDetection, calibration: Calibration,
                observations: tuple[CameraObservation, ...]) -> RadarDetection:
    """Fuse one unambiguous, range-consistent camera box in forward-Z coordinates."""
    angle = np.deg2rad(detection.azimuth_deg)
    point = calibration.project(np.array([
        detection.range_m * np.sin(angle), 0, detection.range_m * np.cos(angle)
    ]))
    if point is None:
        return detection
    x, y = point
    matches = [
        obs for obs in observations
        if obs.box_xyxy[0] <= x <= obs.box_xyxy[2] and obs.box_xyxy[1] <= y <= obs.box_xyxy[3]
        and (obs.range_m - detection.range_m)**2 <= 9 * (
            obs.range_variance + detection.range_variance
        )
    ]
    if len(matches) != 1:
        return detection
    camera = matches[0]
    radar_weight, vision_weight = 1 / detection.range_variance, 1 / camera.range_variance
    variance = 1 / (radar_weight + vision_weight)
    return RadarDetection(
        variance * (radar_weight * detection.range_m + vision_weight * camera.range_m),
        detection.closing_m_s, detection.azimuth_deg, variance, detection.speed_variance,
        detection.in_ego_path, detection.label,
    )


@dataclass
class Track:
    id: int
    state: Matrix
    covariance: Matrix
    azimuth_deg: float
    in_ego_path: bool
    closing_frames: int = 0
    missed: int = 0
    label: str | None = None

    def probability(self, horizon_s: float) -> float:
        # For positive closing speed: TTC < T iff range - T*closing < 0.
        # Subtract the probability of nonpositive closing using a union bound.
        if self.state[0] <= 0 or self.state[1] <= 0:
            return 0.0
        jacobian = np.array([1.0, -horizon_s])
        sigma = sqrt(max(1e-12, float(jacobian @ self.covariance @ jacobian)))
        mean = float(jacobian @ self.state)
        nonclosing = 0.5 * (1 + erf(-float(self.state[1]) / sqrt(
            2 * max(1e-12, float(self.covariance[1, 1]))
        )))
        return max(0.0, 0.5 * (1 + erf(-mean / (sqrt(2) * sigma))) - nonclosing)


def alert_allowed(kind: Kind, speed_kmh: float, *, imminent: bool = False,
                  heavy_rain: bool = False, standing_water: bool = False) -> bool:
    nonnegative(speed_kmh)
    if kind == Kind.LANE:
        return speed_kmh >= 45
    if kind == Kind.POTHOLE:
        return speed_kmh <= 45 and not heavy_rain and not standing_water
    if kind == Kind.FCW:
        return imminent or speed_kmh >= 20
    return True


# Warning reserve, separate from physical SSD and the qualified measurement range.
# The half-second lead covers the D1 sampling window and uncertainty at the TTC gate.
MIN_RESERVE_M = 15.0
WARNING_LEAD_S = 0.50
ODD_RANGE = "ODD_SPEED_EXCEEDS_ACTIONABLE_RANGE"


@dataclass(frozen=True)
class WarningPolicy:
    ssd_m: float
    horizon_s: float
    advisory: str | None
    wet_lead_s: float = 0.0


def warning_policy(
    speed_kmh: float,
    friction: float,
    grade: float = 0,
    *,
    qualified_m: float = 150,
    floor_s: float = 4,
    rain_or_film: bool = False,
    pressure_psi: float | None = None,
) -> WarningPolicy:
    if not 5 <= qualified_m <= 150 or not isfinite(floor_s) or floor_s <= 0:
        raise ValueError("invalid qualification envelope")
    distance = warning_envelope(speed_kmh, friction, grade).ssd_m
    speed_mps = speed_kmh / 3.6
    horizon = floor_s
    if speed_mps:
        horizon = max(floor_s, (distance + MIN_RESERVE_M) / speed_mps + WARNING_LEAD_S)
    lead = wet_lead_s(speed_kmh, rain_or_film, pressure_psi)
    return WarningPolicy(
        distance, horizon + lead, ODD_RANGE if distance > qualified_m else None, lead
    )


def range_qualified(reference_m: float, measured_m: float) -> bool:
    return (5 <= reference_m <= 150 and isfinite(measured_m)
            and abs(reference_m - measured_m) <= max(0.5, 0.02 * reference_m))


class KalmanTracker:
    def __init__(self, critical_ttc_s: float = 4.0, *, frame_rate_hz: int = 40,
                 mount: Mount | None = None) -> None:
        self.mount = mount if mount is not None else Mount()
        self.generation = self.mount.generation
        self.advisory: str | None = None
        if frame_rate_hz not in (20, 40):
            raise ValueError("unsupported radar profile")
        self.frame_rate_hz = frame_rate_hz
        self.period_us = 1_000_000 // frame_rate_hz
        if not isfinite(critical_ttc_s) or critical_ttc_s <= 0:
            raise ValueError("invalid TTC horizon")
        self.critical_ttc_s = critical_ttc_s
        self.timestamp_us: int | None = None
        self.tracks: dict[int, Track] = {}
        self.next_id = 1

    @property
    def confirmation_ms(self) -> float:
        return 2 * self.period_us / 1000

    def _advance(self, now_us: int) -> None:
        if now_us < 0 or (self.timestamp_us is not None and now_us <= self.timestamp_us):
            raise ValueError("radar frames must increase in time")
        dt = 0.0 if self.timestamp_us is None else (now_us - self.timestamp_us) / 1e6
        if self.timestamp_us is not None and now_us - self.timestamp_us < self.period_us:
            raise ValueError("radar capture too early for an independent frame")
        self.timestamp_us = now_us
        if dt > 1 / self.frame_rate_hz:
            self.tracks.clear()
        f = np.array([[1, -dt], [0, 1]])
        acceleration = np.array([-0.5 * dt**2, dt])
        for track in self.tracks.values():
            track.state = f @ track.state
            track.covariance = f @ track.covariance @ f.T + np.outer(
                acceleration, acceleration
            ) * 4

    @staticmethod
    def _measurement(detection: RadarDetection) -> tuple[Matrix, Matrix]:
        return (np.array([detection.range_m, detection.closing_m_s]),
                np.diag([detection.range_variance, detection.speed_variance]))

    def step(self, now_us: int, detections: tuple[RadarDetection, ...]) -> None:
        if self.generation != self.mount.generation:
            self.tracks.clear()
            self.generation = self.mount.generation
        if not self.mount.enabled:
            self.tracks.clear()
            return
        self._advance(now_us)
        measurements = [self._measurement(detection) for detection in detections]
        pairs: list[tuple[float, int, int]] = []
        for track in self.tracks.values():
            for index, (measurement, noise) in enumerate(measurements):
                if track.label != detections[index].label:
                    continue
                azimuth_error = (detections[index].azimuth_deg - track.azimuth_deg + 180) % 360 - 180
                if abs(azimuth_error) > 4:
                    continue
                residual = measurement - track.state
                cost = float(residual @ np.linalg.solve(track.covariance + noise, residual))
                if cost <= 9.21:
                    pairs.append((cost, track.id, index))
        associated: set[int] = set()
        used: set[int] = set()
        for _, track_id, index in sorted(pairs):
            if track_id in associated or index in used:
                continue
            track, detection = self.tracks[track_id], detections[index]
            measurement, noise = measurements[index]
            gain = np.linalg.solve(track.covariance + noise, track.covariance).T
            track.state += gain @ (measurement - track.state)
            residual_gain = np.eye(2) - gain
            track.covariance = (residual_gain @ track.covariance @ residual_gain.T
                                + gain @ noise @ gain.T)
            track.in_ego_path, track.azimuth_deg = detection.in_ego_path, detection.azimuth_deg
            track.closing_frames = track.closing_frames + 1 if detection.closing_m_s > 0 else 0
            track.missed = 0
            associated.add(track_id)
            used.add(index)
        for track_id in self.tracks.keys() - associated:
            track = self.tracks[track_id]
            track.missed += 1
            track.closing_frames = 0
            if track.missed >= 3:
                del self.tracks[track_id]
        for index, detection in enumerate(detections):
            if index not in used:
                state, covariance = measurements[index]
                self.tracks[self.next_id] = Track(
                    self.next_id, state, covariance, detection.azimuth_deg,
                    detection.in_ego_path, int(detection.closing_m_s > 0), label=detection.label
                )
                self.next_id += 1

    def alerts(
        self,
        speed_kmh: float,
        *,
        friction: float = 0.70,
        grade: float = 0,
        qualified_m: float = 150,
        radar_horizon_only: bool = False,
        rain_or_film: bool = False,
        pressure_psi: float | None = None,
    ) -> tuple[Threat, ...]:
        policy = warning_policy(
            speed_kmh,
            friction,
            grade,
            qualified_m=qualified_m,
            floor_s=self.critical_ttc_s,
            rain_or_film=rain_or_film,
            pressure_psi=pressure_psi,
        )
        self.advisory = policy.advisory
        if self.advisory or not self.mount.enabled or self.generation != self.mount.generation:
            return ()
        alerts: list[Threat] = []
        surface: list[Threat] = []
        for track in self.tracks.values():
            probability = track.probability(self.critical_ttc_s if radar_horizon_only else policy.horizon_s)
            if not (track.in_ego_path and track.closing_frames >= 3 and probability > 0.90):
                continue
            distance, closing = (float(v) for v in track.state)
            # A larger horizon must not turn a diffuse return into a precise
            # threat. Even one standard deviation must fit the range tolerance.
            if not 5 <= distance <= qualified_m or not range_qualified(
                distance, distance + sqrt(float(track.covariance[0, 0]))
            ):
                continue
            ttc = distance / closing
            is_surface = track.label is not None and track.label in SURFACE
            kind = Kind.POTHOLE if is_surface else Kind.FCW
            if alert_allowed(kind, speed_kmh, imminent=ttc <= 2, heavy_rain=rain_or_film):
                target = surface if is_surface else alerts
                target.append(
                    Threat(
                        kind,
                        round(probability * 100),
                        round(track.azimuth_deg * 100),
                        min(65535, round(distance * 10)),
                        min(32767, round(closing * 100)),
                        min(65535, round(ttc * 1000)),
                    )
                )
        ordered = sorted(alerts, key=lambda t: t.ttc_ms) + sorted(surface, key=lambda t: t.ttc_ms)
        return tuple(ordered[:4])
