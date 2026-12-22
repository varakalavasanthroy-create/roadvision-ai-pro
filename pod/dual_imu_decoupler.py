"""3-D rotation composition with stationary gyro-bias estimation."""
from dataclasses import dataclass, field
from math import atan2, cos, degrees, isfinite, radians, sin

import numpy as np
from numpy.typing import NDArray

from pod.mount import Mount
from sim.physics.atmosphere import nonnegative

Matrix = NDArray[np.float64]


def _identity() -> Matrix:
    return np.eye(3, dtype=np.float64)


def _zero() -> Matrix:
    return np.zeros(3, dtype=np.float64)


def _rotation(vector: Matrix) -> Matrix:
    magnitude = float(np.linalg.norm(vector))
    if magnitude == 0:
        return _identity()
    x, y, z = vector / magnitude
    cross = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.asarray(
        _identity() + sin(magnitude) * cross + (1 - cos(magnitude)) * (cross @ cross),
        dtype=np.float64,
    )


def _yaw(rotation: Matrix) -> float:
    return degrees(atan2(float(rotation[1, 0]), float(rotation[0, 0])))


@dataclass
class DualImu:
    world_vehicle: Matrix = field(default_factory=_identity)
    world_glasses: Matrix = field(default_factory=_identity)
    vehicle_bias: Matrix = field(default_factory=_zero)
    glasses_bias: Matrix = field(default_factory=_zero)

    def update(self, vehicle_dps: Matrix, glasses_dps: Matrix, dt_s: float, *,
               verified_stationary: bool = False) -> tuple[float, float]:
        if not 0 < dt_s <= 0.05 or any(
            sample.shape != (3,) or not np.isfinite(sample).all()
            for sample in (vehicle_dps, glasses_dps)
        ):
            raise ValueError("invalid synchronized gyro sample")
        if verified_stationary:
            weight = min(1.0, dt_s / 2)
            self.vehicle_bias += weight * (vehicle_dps - self.vehicle_bias)
            self.glasses_bias += weight * (glasses_dps - self.glasses_bias)
        scale = radians(dt_s)
        self.world_vehicle = _rotation((vehicle_dps - self.vehicle_bias) * scale) @ self.world_vehicle
        self.world_glasses = _rotation((glasses_dps - self.glasses_bias) * scale) @ self.world_glasses
        # World->glasses = vehicle->glasses @ world->vehicle.
        vehicle_glasses = self.world_glasses @ self.world_vehicle.T
        return _yaw(self.world_vehicle), _yaw(vehicle_glasses)


@dataclass
class VanishingPointCalibrator:
    duration_s: float = 0
    sine_sum: float = 0
    cosine_sum: float = 0
    offset_deg: float | None = None

    def update(self, speed_kmh: float, offset_deg: float, dt_s: float, *,
               straight: bool, observation_valid: bool) -> float | None:
        nonnegative(speed_kmh, abs(offset_deg))
        if not isfinite(dt_s) or not 0 < dt_s <= 0.1:
            raise ValueError("unobserved calibration interval")
        if speed_kmh <= 25 or not straight or not observation_valid or abs(offset_deg) > 10:
            self.duration_s = self.sine_sum = self.cosine_sum = 0
            return None
        self.duration_s = min(30.0, self.duration_s + dt_s)
        self.sine_sum += dt_s * sin(radians(offset_deg))
        self.cosine_sum += dt_s * cos(radians(offset_deg))
        if self.duration_s >= 30 - 1e-9:
            self.offset_deg = degrees(atan2(self.sine_sum, self.cosine_sum))
            self.duration_s = self.sine_sum = self.cosine_sum = 0
        return self.offset_deg


@dataclass(frozen=True)
class ImuSample:
    """ICD-04 sensor frame, angular rate in rad/s and acceleration in m/s²."""
    at_us: int
    omega: Matrix
    acceleration: Matrix


@dataclass(frozen=True)
class Extrinsics:
    sensor_to_body: Matrix
    lever_m: Matrix

    def transform(self, sample: ImuSample, angular_accel: Matrix) -> tuple[Matrix, Matrix]:
        r = self.sensor_to_body
        if (r.shape != (3, 3) or not np.allclose(r.T @ r, np.eye(3))
                or not np.isclose(np.linalg.det(r), 1)
                or any(v.shape != (3,) or not np.isfinite(v).all()
                       for v in (sample.omega, sample.acceleration, self.lever_m, angular_accel))):
            raise ValueError("invalid survey or IMU vector")
        omega = r @ sample.omega
        # a_sensor = a_origin + alpha x lever + omega x (omega x lever).
        origin = (r @ sample.acceleration - np.cross(angular_accel, self.lever_m)
                  - np.cross(omega, np.cross(omega, self.lever_m)))
        return omega, origin


@dataclass
class AlignedPose:
    mount: Mount
    chassis: Extrinsics
    brow: Extrinsics
    drift_dps: float
    _imu: DualImu = field(default_factory=DualImu, init=False)
    _last: tuple[ImuSample, ImuSample] | None = field(default=None, init=False)
    _anchor_us: int = field(default=-1, init=False)
    _generation: int = field(default=-1, init=False)
    origin_accel: tuple[Matrix, Matrix] | None = field(default=None, init=False)

    def anchor(self, now_us: int) -> None:
        """Accept an external verified relative pose reset, never a magnetic heading."""
        if not self.mount.enabled or now_us < 0 or not 0 < self.drift_dps < float("inf"):
            raise ValueError("unverified reference")
        self._anchor_us, self._generation = now_us, self.mount.generation
        self._last, self.origin_accel, self._imu = None, None, DualImu()

    def update(self, pod: ImuSample | None, brow: ImuSample | None,
               now_us: int) -> tuple[float, float] | None:
        self.origin_accel = None
        if (pod is None or brow is None or not self.mount.enabled
                or self.mount.generation != self._generation or self._anchor_us < 0
                or not 0 <= (now_us - self._anchor_us) * self.drift_dps / 1e6 <= 0.5
                or abs(pod.at_us - brow.at_us) >= 1000
                or any(s.at_us < self._anchor_us or not 0 <= now_us - s.at_us <= 10_000
                       for s in (pod, brow))):
            self._anchor_us = -1
            return None
        # Extrapolate each gyro to the latest capture with a bounded first difference.
        common = max(pod.at_us, brow.at_us)
        rates: list[Matrix] = []
        accels: list[Matrix] = []
        previous = self._last
        try:
            for i, (sample, transform) in enumerate(((pod, self.chassis), (brow, self.brow))):
                alpha = _zero()
                if previous is not None:
                    dt = sample.at_us - previous[i].at_us
                    if not 4500 <= dt <= 5500:
                        raise ValueError("invalid sample interval")
                    alpha = transform.sensor_to_body @ (sample.omega - previous[i].omega) * (1e6/dt)
                rate, accel = transform.transform(sample, alpha)
                rates.append(np.degrees(rate + alpha * ((common - sample.at_us) / 1e6)))
                accels.append(accel)
        except ValueError:
            self._anchor_us = -1
            return None
        self.origin_accel = (accels[0], accels[1])
        self._last = (pod, brow)
        if previous is None:
            return None
        dt_s = (common - max(s.at_us for s in previous)) / 1e6
        return self._imu.update(rates[0], rates[1], dt_s)
