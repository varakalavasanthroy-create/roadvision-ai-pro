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
    """DS-002, bank 0, ±4 g or ±16 g, ±500 dps, nominal internal-clock 200 Hz. No extrapolation."""

    def __init__(self, bus: Spi, *, shock_range: bool = False):
        self.shock_range = shock_range
        self.bus = bus
        self.previous_ticks: int | None = None
        self.clkin_khz: float | None = None
        self.streaming = False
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

    def configure(self, *, clkin_khz: float | None = None) -> None:
        """Optional, board-verified pin 9 CLKIN on both sensors. Keep FIFO off during pairing."""
        from pod.dual_imu_decoupler import clocked_rate_hz

        if clkin_khz is not None:
            clocked_rate_hz(clkin_khz)
        if self._read(0x75) != b"\x47":
            raise OSError("ICM-42688-P identity mismatch")
        if self.streaming or self.clkin_khz is not None or self.last >= 0:
            raise ValueError("cannot reconfigure live IMU")
        self._set(0x4E, 0)  # Only run on a cold, dedicated bench sensor
        if clkin_khz is not None:
            # DS-000347 v1.6 §§12.7, 14.4, 14.34–35, 14.42, 14.45 and 15.18.
            self._set(0x16, 0)  # bypass, do not fill during BLE negotiation
            self._set(0x76, 1)
            try:
                self._set(0x7B, (self._read(0x7B)[0] & ~6) | 4)  # CLKIN rather than INT2
            finally:
                self._set(0x76, 0)
            self._set(0x4D, self._read(0x4D)[0] | 4)  # RTC_MODE
            self._set(0x4C, (self._read(0x4C)[0] & 15) | 0x30)  # sentinel, bytes, BE
            self._set(0x54, (self._read(0x54)[0] & ~15) | 1)  # absolute µs, no FSYNC
            self._set(0x5F, 0x17)  # high resolution, temperature, gyro, accel
        self._set(0x4F, 0x07 if clkin_khz is not None else 0x47)
        self._set(0x50, 0x07 if self.shock_range or clkin_khz is not None else 0x47)
        self._set(0x14, 0x03)  # INT1 active high, push-pull, pulsed
        self._set(0x64, self._read(0x64)[0] & ~0x10)
        self._set(0x65, 0x08)
        self._set(0x4E, 0x0F)
        self.clkin_khz = clkin_khz

    def start_fifo(self) -> None:
        if self.clkin_khz is None or self.streaming or self._read(0x2E, 2) != bytes(2):
            raise ValueError("require empty, configured FIFO")
        self._set(0x16, 0x40)  # stream to FIFO
        self.streaming = True

    def fifo_sample(self, edge_us: int, *, measured_khz: float) -> Motion:
        """Preconfigured external CLKIN fixture, byte-count mode and big endian."""
        from pod.dual_imu_decoupler import clocked_rate_hz, fifo20, rtc_interval_us

        clocked_rate_hz(measured_khz)
        if edge_us <= self.last or int.from_bytes(self._read(0x2E, 2), "big") != 20:
            raise ValueError("missing or stale FIFO packet")
        sample = fifo20(self._read(0x30, 20))
        if self.previous_ticks is not None:
            elapsed = rtc_interval_us(self.previous_ticks, sample.ticks, measured_khz)
            if abs(edge_us - self.last - elapsed) >= 1000:
                raise ValueError("drifting IMU clock")
        self.last = edge_us
        self.previous_ticks = sample.ticks
        return Motion(
            edge_us,
            tuple(x * 9.80665 for x in sample.accel_g),
            tuple(math.radians(x) for x in sample.gyro_dps),
        )

    def sample(self, edge_us: int) -> Motion:
        if self.clkin_khz is not None:
            if not self.streaming:
                raise ValueError("FIFO not armed")
            return self.fifo_sample(edge_us, measured_khz=self.clkin_khz)
        if edge_us < 0 or edge_us <= self.last or not self._read(0x2D)[0] & 8:
            raise ValueError("stale or missing IMU interrupt")
        raw = struct.unpack(">6h", self._read(0x1F, 12))
        if any(abs(v) >= 32767 for v in raw) or not any(raw):
            raise ValueError("invalid or saturated IMU")
        self.last = edge_us
        return Motion(
            edge_us,
            tuple(v * 9.80665 / (2048 if self.shock_range else 8192) for v in raw[:3]),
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


def start_light(bus: I2c, *, high_range: bool = False) -> None:
    # Gain 1, 100 ms, continuous. Reject saturation instead of reporting it as measured lux.
    bus.write_i2c_block_data(ALS, 3, [0, 0])
    # Live high range is gain 1/8, 25 ms. Use measured transfer data before deployment.
    cfg = bytes([0, 0x13 if high_range else 0])
    bus.write_i2c_block_data(ALS, 0, list(cfg))
    if word(bus, ALS, 0) != cfg:
        raise OSError("VEML7700 configuration mismatch")


def light_lux(bus: I2c) -> float:
    count = int.from_bytes(word(bus, ALS, 4), "little")
    if count == 65535:
        raise ValueError("VEML7700 saturated")
    config = word(bus, ALS, 0)
    if config == bytes([0, 0x13]):
        return count * 2.1504
    if config != bytes(2):
        raise ValueError("unexpected ALS mode")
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
    return level_pose(x, y, z)


def level_pose(x: float, y: float, z: float) -> Attitude:
    if (
        not all(math.isfinite(v) for v in (x, y, z))
        or z < 4
        or z > 15 * 9.80665
        or max(abs(x), abs(y)) > 4
    ):
        raise ValueError("invalid bench attitude")
    return Attitude(math.atan2(y, math.hypot(x, z)), math.atan2(x, z), abs(z - 9.80665) > 5)


def lighting(lux: float, previous: float | None = None) -> str:
    if not math.isfinite(lux) or lux < 0:
        raise ValueError("invalid light level")
    if previous is not None and 0 <= previous < 50 and lux >= max(100, 5 * previous):
        return "glare"
    return "night" if lux < 10 else "dusk" if lux < 150 else "day"


@dataclass
class ImuMonitor:
    """Only isolate faults supported by freshness or independent device evidence."""

    last_edges: tuple[int, int] = (-1, -1)
    previous: tuple[Motion | None, Motion | None] = (None, None)
    repeats: tuple[int, int] = (0, 0)
    failed: int | None = None
    recovery: int = 0
    peak_g: float = 0
    impulse: bool = False
    above_threshold: bool = False
    drift_count: tuple[int, int] = (0, 0)

    def update(
        self,
        raw: tuple[Motion | None, Motion | None],
        now: int,
        fault: int | None = None,
        *,
        stationary_verified: bool = False,
    ) -> tuple[Motion, ...]:
        self.peak_g = 0
        self.impulse = False
        if fault not in (1, 2, None):
            raise ValueError("unknown sensor")
        valid = []
        repeats = [0, 0]
        edges = list(self.last_edges)
        for i, m in enumerate(raw):
            prev = self.previous[i]
            if (
                m is None
                or not 0 <= now - m.edge_us <= 10000
                or m.edge_us <= edges[i]
                or fault == i + 1
            ):
                continue
            edges[i] = m.edge_us
            if prev and (m.accel_mps2, m.gyro_rads) == (prev.accel_mps2, prev.gyro_rads):
                repeats[i] = self.repeats[i] + 1
            if len(m.accel_mps2) == len(m.gyro_rads) == 3 and all(
                math.isfinite(v) for v in (*m.accel_mps2, *m.gyro_rads)
            ):
                valid.append(i)
        self.previous = raw
        self.last_edges = (edges[0], edges[1])
        # Compare repeat runs over the same consecutive pairs. A returning
        # sensor's first code is not evidence that its healthy peer froze.
        if len(valid) < 2:
            repeats = [0, 0]
        self.repeats = (repeats[0], repeats[1])
        # Independently established standstill only (e.g. a stationary fixture).
        # A zero GNSS speed or two disagreeing IMUs cannot establish this.
        drift = [0, 0]
        if stationary_verified:
            for i in valid:
                m = raw[i]
                assert m is not None
                if (
                    abs(math.hypot(*m.accel_mps2) - 9.80665) > 0.5
                    or math.hypot(*m.gyro_rads) > 0.05
                ):
                    drift[i] = self.drift_count[i] + 1
        self.drift_count = (drift[0], drift[1])
        if any(drift):
            self.recovery = 0
            if max(drift) < 3 or min(drift):
                raise ValueError("unresolved static IMU bias")
            valid = [i for i in valid if not drift[i]]
        if len(valid) == 2:
            # Repeated codes cannot identify a healthy peer when both
            # measurements disagree. Require independent evidence in that case.
            a, b = raw
            assert a is not None and b is not None
            if not pair_ok(a, b, now):
                self.recovery = 0
                raise ValueError("IMU clock skew")
            try:
                attitude(a, b)
            except ValueError:
                self.recovery = 0
                raise
            if not stationary_verified:
                valid = [i for i in valid if not (repeats[i] >= 8 and repeats[1 - i] == 0)]
        if not valid:
            self.recovery = 0
            raise ValueError("both IMUs unavailable")
        if len(valid) == 1:
            self.recovery = 0
            bad = 2 - valid[0]
            if self.failed is not None and self.failed != bad:
                raise ValueError("healthy IMU lost")
            self.failed = bad
        else:
            self.recovery += 1
            if self.recovery >= 8:
                self.failed = None
        active = tuple(
            m for i, m in enumerate(raw) if m is not None and i in valid and self.failed != i + 1
        )
        if not active:
            raise ValueError("no healthy sensor")
        peak = max(abs(m.accel_mps2[2]) for m in active)
        self.peak_g = peak / 9.80665
        self.impulse = not self.above_threshold and 5 * 9.80665 <= peak <= 15 * 9.80665
        if peak >= 5 * 9.80665:
            self.above_threshold = True
        elif peak < 4 * 9.80665:
            self.above_threshold = False
        if peak > 15 * 9.80665:
            raise ValueError("impact over measurement budget")
        return active


@dataclass
class LightControl:
    glare: bool = False
    bright: int = 0
    dark: int = 0
    previous: float | None = None

    def update(self, lux: float) -> str:
        mode = lighting(lux, self.previous)
        self.previous = lux
        self.bright = self.bright + 1 if lux > 50000 else 0
        self.dark = self.dark + 1 if lux < 40000 else 0
        if self.bright >= 2:
            self.glare = True
        if self.dark >= 4:
            self.glare = False
        if self.glare:
            return "glare"
        return "day" if mode == "glare" and lux > 50000 else mode


@dataclass
class ThermalGuard:
    state: str = "normal"
    last: tuple[float, float] | None = None
    since: tuple[int, int] = (0, 0)
    at: int = -1

    def update(self, now: int, values: tuple[float, float] | None) -> str:
        if self.state == "off":
            return self.state
        if (
            values is None
            or now <= self.at
            or len(values) != 2
            or not all(-40 <= x <= 125 for x in values)
        ):
            self.state = "off"
            return self.state
        self.at = now
        marks = [
            now if self.last is None or v != self.last[i] else self.since[i]
            for i, v in enumerate(values)
        ]
        self.since = (marks[0], marks[1])
        self.last = values
        hot = max(values)
        unchanged = now - min(marks)
        if hot >= 43 or unchanged >= 10_000_000:
            self.state = "off"
        elif hot >= 42.3 or self.state == "audio" and hot >= 41.8:
            self.state = "audio"
        elif hot >= 41.5 or unchanged >= 5_000_000 or self.state != "normal" and hot >= 41:
            self.state = "dim"
        else:
            self.state = "normal"
        return self.state

    def read(self, bus: I2c, now: int) -> str:
        try:
            readings = (contact_c(bus, TMP[0]), contact_c(bus, TMP[1]))
        except (OSError, ValueError):
            return self.update(now, None)
        return self.update(now, readings)
