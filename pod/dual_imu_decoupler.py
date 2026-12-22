"""3-D rotation composition with stationary gyro-bias estimation."""
from dataclasses import dataclass, field
from math import atan2, cos, degrees, isfinite, radians, sin

import numpy as np
from numpy.typing import NDArray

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
