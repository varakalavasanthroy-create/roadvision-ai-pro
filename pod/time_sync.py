"""Map hardware timestamps into a shared PPS timebase in microseconds."""
from dataclasses import dataclass, field
from enum import StrEnum
from math import isfinite


class Sensor(StrEnum):
    RADAR = "radar"
    CAMERA = "camera"
    IMU = "imu"
    GNSS = "gnss"


SENSOR_RATE_HZ = {Sensor.RADAR: 40, Sensor.CAMERA: 30, Sensor.IMU: 200, Sensor.GNSS: 10}
WINDOW_US = 1_000


def imu_rtc_interval_us(ticks: int, *, clkin_hz: float = 32_768) -> float:
    """ICM-42688-P external RTC mode only (TMST_RES=1), unwrapped interval.

    DS-000347, CLKIN timing and FIFO timestamp scaling, pp. 18, 59.
    https://invensense.tdk.com/wp-content/uploads/2022/12/DS-000347-ICM-42688-P-v1.7.pdf
    A clock rate by itself does not establish synchronization between devices.
    """
    if type(ticks) is not int or ticks < 0 or not 31_000 <= clkin_hz <= 50_000:
        raise ValueError("invalid external IMU clock or tick count")
    return ticks * 1_000_000 / clkin_hz


def holdover_error_ms(e0_ms: float, drift_ppm: float, elapsed_s: float) -> float:
    """Combined relative uncertainty after correcting the measured clock slope."""
    if not all(isfinite(x) and x >= 0 for x in (e0_ms, drift_ppm, elapsed_s)) or not drift_ppm:
        raise ValueError("invalid drift bound")
    return e0_ms + drift_ppm * elapsed_s / 1000.0


@dataclass
class PpsClock:
    initial_error_ms: float = 0.2
    drift_ppm: float = 20.0
    previous: tuple[int, int] | None = field(default=None, init=False)
    current: tuple[int, int] | None = field(default=None, init=False)
    epoch: int = field(default=0, init=False)
    _last_use_us: int = field(default=0, init=False)

    def _unlock(self) -> None:
        self.previous = self.current = None
        self._last_use_us = 0
        self.epoch += 1

    def edge(self, local_us: int, reference_us: int) -> None:
        if local_us < 0 or reference_us < 0 or reference_us % 1_000_000:
            self._unlock()
            raise ValueError("invalid PPS capture")
        if self.current is not None:
            delta = local_us - self.current[0]
            if (local_us < self._last_use_us or reference_us - self.current[1] != 1_000_000
                    or not 999_500 <= delta <= 1_000_500):
                self._unlock()
                # This edge only seeds a new epoch. Never bridge a gap or step.
                self.current = (local_us, reference_us)
                raise ValueError("PPS discontinuity, clock lock lost")
        self.previous, self.current = self.current, (local_us, reference_us)

    def holdover(self, now_us: int) -> bool:
        """Only coast on a previously disciplined oscillator inside RV-08."""
        self.aligned_us(now_us, now_us=now_us)
        assert self.current is not None
        return now_us - self.current[0] > 1_100_000

    def aligned_us(self, local_us: int, *, now_us: int | None = None) -> int:
        """For queued data provide the local time of use, not just the capture."""
        if self.previous is None or self.current is None:
            raise ValueError("PPS clock is unlocked")
        latest_local, latest_reference = self.current
        earlier_local, earlier_reference = self.previous
        watermark = max(latest_local, self._last_use_us)
        use_us = max(local_us, watermark) if now_us is None else now_us
        if use_us < watermark:
            self._unlock()
            raise ValueError("local clock stepped backwards")
        self._last_use_us = use_us
        elapsed_s = (use_us - latest_local) / 1_000_000
        if holdover_error_ms(self.initial_error_ms, self.drift_ppm, elapsed_s) >= 1.0:
            self._unlock()
            raise ValueError("PPS holdover exhausted")
        if not earlier_local <= local_us <= use_us:
            raise ValueError("capture outside the current epoch")
        return latest_reference + round(
            (local_us - latest_local) * (latest_reference - earlier_reference)
            / (latest_local - earlier_local)
        )


@dataclass
class TimeSync:
    clocks: dict[Sensor, PpsClock] = field(
        default_factory=lambda: {sensor: PpsClock() for sensor in Sensor}
    )

    def align(self, captures: dict[Sensor, int], *,
              now: dict[Sensor, int] | None = None) -> dict[Sensor, int]:
        return {sensor: self.clocks[sensor].aligned_us(t, now_us=None if now is None else now[sensor])
                for sensor, t in captures.items()}

    def coincident(self, captures: dict[Sensor, int], *,
                   now: dict[Sensor, int] | None = None) -> bool:
        if set(captures) != set(Sensor) or (now is not None and set(now) != set(Sensor)):
            return False
        try:
            aligned = tuple(self.align(captures, now=now).values())
        except ValueError:
            return False
        return max(aligned) - min(aligned) < WINDOW_US
