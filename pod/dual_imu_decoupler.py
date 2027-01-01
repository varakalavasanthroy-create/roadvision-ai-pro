"""3-D rotation composition with stationary gyro-bias estimation."""
from dataclasses import dataclass, field
from math import atan2, cos, degrees, isfinite, radians, sin

import numpy as np
from numpy.typing import NDArray

from pod.mount import Mount
from pod.silicon import BASELINES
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


def clocked_rate_hz(clock_khz: float) -> float:
    """DS-002 §12.5. Nominal register rates assume a 32 kHz reference."""
    cfg = BASELINES["icm42688p"]
    lo, hi = cfg["clkin_range_khz"]
    if not isfinite(clock_khz) or not lo <= clock_khz <= hi:
        raise ValueError("clock outside DS-002 input range")
    return float(cfg["odr_hz"] * clock_khz / cfg["clkin_nominal_khz"])


def retime_imu(times_s: Matrix, samples: Matrix, grid_s: Matrix) -> Matrix:
    """Replay band-limited captures onto the common D6 clock without extrapolation.

    Inputs must already use the same verified clock mapping. Each device must
    cover the requested grid. A gap invalidates the batch, never forward-fill.
    """
    nominal = 1.0 / clocked_rate_hz(BASELINES["icm42688p"]["ext_rtc_clk_khz"])
    if (
        times_s.ndim != 1
        or times_s.size < 2
        or grid_s.ndim != 1
        or not grid_s.size
        or samples.ndim != 2
        or samples.shape[0] != times_s.size
        or samples.shape[1] != 6
        or any(not np.all(np.isfinite(x)) for x in (times_s, samples, grid_s))
        or not np.allclose(np.diff(times_s), nominal, rtol=0, atol=0.0001)
        or not np.allclose(np.diff(grid_s), 1 / BASELINES["icm42688p"]["odr_hz"], rtol=0, atol=1e-8)
        or grid_s[0] < times_s[0]
        or grid_s[-1] > times_s[-1]
    ):
        raise ValueError("invalid IMU timebase or missing sample")
    return np.column_stack([np.interp(grid_s, times_s, axis) for axis in samples.T])


def imu_covariances(delta_c: float = 0.005) -> tuple[Matrix, Matrix]:
    """Per IMU. Bias Q in (deg/s)^2 and measurement R for gyro then acceleration.

    One-sided white density and ideal ODR/2 bandwidth. Treat the specified
    temperature sensitivity times a chosen per-step excursion as a bias sigma
    for this sensitivity run only. Accelerometers do not observe absolute yaw.
    """
    if not isfinite(delta_c) or delta_c < 0:
        raise ValueError("invalid temperature increment")
    cfg = BASELINES["icm42688p"]
    gyro = cfg["gyro_noise_mdps_rt_hz"] / 1000
    xy = cfg["accel_noise_xy_ug_rt_hz"] * 9.80665e-6
    z = cfg["accel_noise_z_ug_rt_hz"] * 9.80665e-6
    r = np.diag(np.square([gyro, gyro, gyro, xy, xy, z]) * cfg["odr_hz"] / 2)
    q = _identity() * (cfg["gyro_offset_temp_stability_mdps_c"] * delta_c / 1000) ** 2
    return q, r


@dataclass
class DualImu:
    world_vehicle: Matrix = field(default_factory=_identity)
    world_glasses: Matrix = field(default_factory=_identity)
    vehicle_bias: Matrix = field(default_factory=_zero)
    glasses_bias: Matrix = field(default_factory=_zero)
    bias_cov: Matrix = field(default_factory=_identity)

    def update(
        self,
        vehicle_dps: Matrix,
        glasses_dps: Matrix,
        dt_s: float,
        *,
        verified_stationary: bool = False,
    ) -> tuple[float, float]:
        if not 0 < dt_s <= 0.05 or any(
            sample.shape != (3,) or not np.isfinite(sample).all()
            for sample in (vehicle_dps, glasses_dps)
        ):
            raise ValueError("invalid synchronized gyro sample")
        # Identical per-device covariance recursion, independent bias states.
        # A 1 C/s sensitivity input gives 0.005 C per nominal 200 Hz sample.
        q, r = imu_covariances(dt_s)
        self.bias_cov += q
        if verified_stationary:
            gain = np.linalg.solve(self.bias_cov + r[:3, :3], self.bias_cov).T
            self.vehicle_bias += gain @ (vehicle_dps - self.vehicle_bias)
            self.glasses_bias += gain @ (glasses_dps - self.glasses_bias)
            self.bias_cov = (_identity() - gain) @ self.bias_cov
        scale = radians(dt_s)
        self.world_vehicle = (
            _rotation((vehicle_dps - self.vehicle_bias) * scale) @ self.world_vehicle
        )
        self.world_glasses = (
            _rotation((glasses_dps - self.glasses_bias) * scale) @ self.world_glasses
        )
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


@dataclass(frozen=True)
class FifoSample:
    """DS-000347 §6 packet 4. Counts after removing the guaranteed zero LSBs."""

    accel18: tuple[int, ...]
    gyro19: tuple[int, ...]
    temperature_raw: int
    ticks: int

    @property
    def accel_g(self) -> tuple[float, ...]:
        return tuple(v / 8192 for v in self.accel18)

    @property
    def gyro_dps(self) -> tuple[float, ...]:
        return tuple(v / 131 for v in self.gyro19)


def fifo20(packet: bytes) -> FifoSample:
    """Big endian, ODR timestamp, no ODR change, invalid-value insertion enabled."""
    if len(packet) != 20 or packet[0] != 0x78:
        raise ValueError("expected stable high-resolution accel + gyro packet")
    values = []
    for i in range(6):
        high = int.from_bytes(packet[1 + 2 * i : 3 + 2 * i], "big", signed=True)
        low = packet[17 + i % 3]
        raw = high * 16 + (low >> 4 if i < 3 else low & 15)
        bits = 2 if i < 3 else 1
        if raw < -524256 or raw % (1 << bits):
            raise ValueError("invalid FIFO sentinel or resolution")
        values.append(raw >> bits)
    temp = int.from_bytes(packet[13:15], "big", signed=True)
    if temp == -32768:
        raise ValueError("invalid temperature")
    return FifoSample(
        tuple(values[:3]), tuple(values[3:]), temp, int.from_bytes(packet[15:17], "big")
    )


def rtc_interval_us(previous: int, current: int, measured_khz: float) -> float:
    """One consecutive D6 interval, 1-us FIFO resolution. Reject gaps and stale ticks."""
    expected = 1e6 / clocked_rate_hz(measured_khz)
    if not (0 <= previous <= 65535 and 0 <= current <= 65535):
        raise ValueError("invalid RTC tick")
    interval = ((current - previous) & 65535) * 32.768 / measured_khz
    if abs(interval - expected) > 2:
        raise ValueError("discontinuous IMU clock")
    return interval
