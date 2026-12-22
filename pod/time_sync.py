"""Map hardware timestamps into a shared PPS timebase in microseconds."""
from dataclasses import dataclass, field
from enum import StrEnum


class Sensor(StrEnum):
    RADAR = "radar"
    CAMERA = "camera"
    IMU = "imu"
    GNSS = "gnss"


SENSOR_RATE_HZ = {Sensor.RADAR: 20, Sensor.CAMERA: 30, Sensor.IMU: 200, Sensor.GNSS: 10}
WINDOW_US = 1_000


@dataclass
class PpsClock:
    previous: tuple[int, int] | None = None
    current: tuple[int, int] | None = None

    def edge(self, local_us: int, reference_us: int) -> None:
        if local_us < 0 or reference_us < 0 or reference_us % 1_000_000:
            raise ValueError("invalid PPS capture")
        if self.current is not None:
            delta = local_us - self.current[0]
            if reference_us - self.current[1] != 1_000_000 or not 999_500 <= delta <= 1_000_500:
                self.previous, self.current = None, (local_us, reference_us)
                raise ValueError("PPS discontinuity, clock lock lost")
        self.previous, self.current = self.current, (local_us, reference_us)

    def aligned_us(self, local_us: int) -> int:
        if self.previous is None or self.current is None:
            raise ValueError("PPS clock is unlocked")
        latest_local, latest_reference = self.current
        earlier_local, earlier_reference = self.previous
        if not earlier_local <= local_us <= latest_local + 1_500_000:
            raise ValueError("timestamp outside PPS holdover window")
        return latest_reference + round(
            (local_us - latest_local) * (latest_reference - earlier_reference)
            / (latest_local - earlier_local)
        )


@dataclass
class TimeSync:
    clocks: dict[Sensor, PpsClock] = field(
        default_factory=lambda: {sensor: PpsClock() for sensor in Sensor}
    )

    def align(self, captures: dict[Sensor, int]) -> dict[Sensor, int]:
        return {sensor: self.clocks[sensor].aligned_us(t) for sensor, t in captures.items()}

    def coincident(self, captures: dict[Sensor, int]) -> bool:
        if set(captures) != set(Sensor):
            return False
        aligned = tuple(self.align(captures).values())
        return max(aligned) - min(aligned) < WINDOW_US
