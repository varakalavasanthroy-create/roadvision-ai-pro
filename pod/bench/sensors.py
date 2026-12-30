"""Phase 1, BCM numbering. Bench adapters take either Linux device objects or SIL buses."""

import math
import struct
import time
from dataclasses import dataclass
from typing import Protocol

PHASE1_BENCH_PINMAP = {
    "spi0_sclk_mosi_miso": (11, 10, 9),
    "imu_ce": (8, 7),
    "imu_drdy": (22, 23),
    "i2c1_sda_scl": (2, 3),
    "tmp112_alert_n": (24, 25),
    "gnss_tx_rx": (14, 15),
    "pps": (18,),
}
TMP = (0x48, 0x49)
ALS = 0x10


class Spi(Protocol):
    def xfer2(self, data: list[int]) -> list[int]: ...


class I2c(Protocol):
    def read_i2c_block_data(self, addr: int, reg: int, n: int) -> list[int]: ...
    def write_i2c_block_data(self, addr: int, reg: int, values: list[int]) -> None: ...


@dataclass(frozen=True)
class Motion:
    edge_us: int
    accel_mps2: tuple[float, ...]
    gyro_rads: tuple[float, ...]


class Icm42688:
    """DS-002, bank 0, ±4 g, ±500 dps, nominal internal-clock 200 Hz. No extrapolation."""

    def __init__(self, bus: Spi):
        self.bus = bus
        self.last = -1

    def _read(self, reg: int, count: int = 1) -> bytes:
        data = self.bus.xfer2([reg | 0x80] + [0] * count)
        if len(data) != count + 1:
            raise OSError("short SPI read")
        return bytes(data[1:])

    def _set(self, reg: int, v: int) -> None:
        self.bus.xfer2([reg, v])
        if reg == 0x4E:
            time.sleep(0.05)
        if self._read(reg)[0] != v:
            raise OSError("IMU register readback mismatch")

    def configure(self) -> None:
        if self._read(0x75) != b"\x47":
            raise OSError("ICM-42688-P identity mismatch")
        self._set(0x4E, 0)  # Only run on a cold, dedicated bench sensor
        self._set(0x4F, 0x47)
        self._set(0x50, 0x47)
        self._set(0x14, 0x03)  # INT1 active high, push-pull, pulsed
        self._set(0x64, self._read(0x64)[0] & ~0x10)
        self._set(0x65, 0x08)
        self._set(0x4E, 0x0F)

    def sample(self, edge_us: int) -> Motion:
        if edge_us < 0 or edge_us <= self.last or not self._read(0x2D)[0] & 8:
            raise ValueError("stale or missing IMU interrupt")
        raw = struct.unpack(">6h", self._read(0x1F, 12))
        if any(abs(v) >= 32767 for v in raw) or not any(raw):
            raise ValueError("invalid or saturated IMU")
        self.last = edge_us
        return Motion(
            edge_us,
            tuple(v * 9.80665 / 8192 for v in raw[:3]),
            tuple(math.radians(v * 500 / 32768) for v in raw[3:]),
        )


def pair_ok(a: Motion, b: Motion, now_us: int) -> bool:
    return (
        abs(a.edge_us - b.edge_us) < 1000
        and max(a.edge_us, b.edge_us) <= now_us
        and now_us - min(a.edge_us, b.edge_us) <= 10000
    )


def word(bus: I2c, addr: int, reg: int) -> bytes:
    data = bytes(bus.read_i2c_block_data(addr, reg, 2))
    if len(data) != 2:
        raise OSError("short I2C read")
    return data


def contact_c(bus: I2c, addr: int) -> float:
    if addr not in TMP:
        raise ValueError("unknown TMP112 address")
    cfg = int.from_bytes(word(bus, addr, 1), "big")
    if cfg & 0x110 or (cfg & 0x6000) != 0x6000:
        raise ValueError("expected continuous normal-mode TMP112")
    raw = int.from_bytes(word(bus, addr, 0), "big", signed=True)
    if raw & 15 or not -40 * 256 <= raw <= 125 * 256:
        raise ValueError("invalid TMP112 word")
    return raw / 256.0


def start_light(bus: I2c) -> None:
    # Gain 1, 100 ms, continuous. Reject saturation instead of reporting it as measured lux.
    bus.write_i2c_block_data(ALS, 3, [0, 0])
    bus.write_i2c_block_data(ALS, 0, [0, 0])
    if word(bus, ALS, 0) != bytes(2):
        raise OSError("VEML7700 configuration mismatch")


def light_lux(bus: I2c) -> float:
    count = int.from_bytes(word(bus, ALS, 4), "little")
    if count == 65535:
        raise ValueError("VEML7700 saturated")
    return count * 0.0576


@dataclass(frozen=True)
class Attitude:
    pitch: float
    roll: float
    shock: bool

    def level(self, right: float, forward: float, up: float) -> tuple[float, float, float]:
        c, s = math.cos(self.roll), math.sin(self.roll)
        x, z = c * right - s * up, s * right + c * up
        c, s = math.cos(self.pitch), math.sin(self.pitch)
        return x, c * forward - s * z, s * forward + c * z


def attitude(a: Motion, b: Motion) -> Attitude:
    """Bench IMUs aligned right, forward, up. Static gravity estimate only."""
    for m in (a, b):
        if (
            len(m.accel_mps2) != 3
            or len(m.gyro_rads) != 3
            or not all(math.isfinite(v) for v in (*m.accel_mps2, *m.gyro_rads))
        ):
            raise ValueError("invalid sample")
    if math.dist(a.accel_mps2, b.accel_mps2) > 2 or math.dist(a.gyro_rads, b.gyro_rads) > 0.15:
        raise ValueError("dual IMU discrepancy")
    x, y, z = ((left + right) / 2 for left, right in zip(a.accel_mps2, b.accel_mps2, strict=True))
    if z < 4 or max(abs(x), abs(y)) > 4:
        raise ValueError("invalid bench attitude")
    return Attitude(math.atan2(y, math.hypot(x, z)), math.atan2(x, z), abs(z - 9.80665) > 5)


def lighting(lux: float, previous: float | None = None) -> str:
    if not math.isfinite(lux) or lux < 0:
        raise ValueError("invalid light level")
    if previous is not None and 0 <= previous < 50 and lux >= max(100, 5 * previous):
        return "glare"
    return "night" if lux < 10 else "dusk" if lux < 150 else "day"
