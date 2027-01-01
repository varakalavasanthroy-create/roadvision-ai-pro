"""Passive AWR2944 OOB and MAX-M10S stream parsers. No firmware configuration."""

import math
import struct
from dataclasses import dataclass, field

MAGIC = bytes.fromhex("02 01 04 03 06 05 08 07")
HEADER = struct.Struct("<8s8I")
MAX_PACKET = 65536


@dataclass(frozen=True)
class Point:
    right_m: float
    forward_m: float
    up_m: float
    closing_mps: float
    snr_db: float
    noise_db: float

    @property
    def range_m(self) -> float:
        return math.hypot(self.right_m, self.forward_m, self.up_m)

    @property
    def azimuth_deg(self) -> float:
        return math.degrees(math.atan2(self.right_m, self.forward_m))


@dataclass(frozen=True)
class InterferenceField:
    """Optional, firmware-specific little-endian 32-bit diagnostic TLV.
    The TI silicon sheet does not assign a universal OOB tag. Require an exact ABI.
    """

    platform: int
    version: int
    tag: int
    mask: int

    def __post_init__(self) -> None:
        if any(
            type(x) is not int or not 0 < x < 2**32
            for x in (self.tag, self.platform, self.version, self.mask)
        ) or self.tag in (1, 7):
            raise ValueError("invalid interference field")

    def decode(self, platform: int, version: int, fields: dict[int, bytes]) -> bool:
        raw = fields.get(self.tag, b"")
        if (
            platform != self.platform
            or version != self.version
            or self.tag in (1, 7)
            or len(raw) != 4
            or not 0 < self.mask < 2**32
        ):
            raise ValueError("missing or incompatible interference diagnostic")
        return bool(int.from_bytes(raw, "little") & self.mask)


@dataclass(frozen=True)
class RadarFrame:
    version: int
    platform: int
    frame_id: int
    cycles: int
    points: tuple[Point, ...]
    interference: bool | None = None


def radar_frame(raw: bytes, diagnostic: InterferenceField | None = None) -> RadarFrame:
    """TI OOB 40-byte little endian header, payload-only TLV lengths, single subframe."""
    if not HEADER.size <= len(raw) <= MAX_PACKET:
        raise ValueError("packet length")
    magic, version, total, platform, number, cycles, n, count, sub = HEADER.unpack_from(raw)
    if (
        magic != MAGIC
        or total != len(raw)
        or sub
        or not version
        or not platform
        or n > 2048
        or count > 64
    ):
        raise ValueError("unsupported OOB header")
    pos = HEADER.size
    fields: dict[int, bytes] = {}
    for _ in range(count):
        if pos + 8 > total:
            raise ValueError("short TLV header")
        tag, size = struct.unpack_from("<II", raw, pos)
        pos += 8
        if tag == 0 or tag in fields or pos + size > total:
            raise ValueError("invalid TLV")
        fields[tag] = raw[pos : pos + size]
        pos += size
    # Only uniform zero/FF padding is supported. A truncated final pad can
    # otherwise consume the next frame's first magic byte and lose sync.
    if total != pos and (
        total % 32
        or total - pos >= 32
        or raw[pos:] not in (bytes(total - pos), b"\xff" * (total - pos))
    ):
        raise ValueError("unexpected padding")
    if len(fields.get(1, b"")) != n * 16 or len(fields.get(7, b"")) != n * 4:
        raise ValueError("missing or inconsistent points and side information")
    points = []
    for i in range(n):
        x, y, z, v = struct.unpack_from("<ffff", fields[1], i * 16)
        snr, noise = struct.unpack_from("<hh", fields[7], i * 4)
        if not all(math.isfinite(a) for a in (x, y, z, v)) or not math.hypot(x, y, z):
            raise ValueError("invalid radar vector")
        points.append(Point(x, y, z, -v, snr / 10, noise / 10))
    status = diagnostic.decode(platform, version, fields) if diagnostic else None
    return RadarFrame(version, platform, number, cycles, tuple(points), status)


@dataclass
class RadarStream:
    buffer: bytearray = field(default_factory=bytearray)
    rejected: int = 0
    last: RadarFrame | None = None
    gaps: int = 0
    diagnostic: InterferenceField | None = None

    def feed(self, data: bytes) -> list[RadarFrame]:
        if len(data) > MAX_PACKET:
            raise ValueError("read at most one packet budget per chunk")
        self.buffer.extend(data)
        out = []
        while True:
            start = self.buffer.find(MAGIC)
            if start < 0:
                del self.buffer[: max(0, len(self.buffer) - len(MAGIC) + 1)]
                break
            del self.buffer[:start]
            if len(self.buffer) < HEADER.size:
                break
            size = HEADER.unpack_from(self.buffer)[2]
            if not HEADER.size <= size <= MAX_PACKET:
                del self.buffer[0]
                self.rejected += 1
                continue
            if len(self.buffer) < size:
                # A damaged but plausible length must not starve later frames.
                # Require a fully validated replacement, not just magic bytes.
                cursor = self.buffer.find(MAGIC, 1)
                while cursor >= 0 and cursor + HEADER.size <= len(self.buffer):
                    length = HEADER.unpack_from(self.buffer, cursor)[2]
                    if HEADER.size <= length <= MAX_PACKET and cursor + length <= len(self.buffer):
                        try:
                            radar_frame(
                                bytes(self.buffer[cursor : cursor + length]), self.diagnostic
                            )
                        except ValueError:
                            pass
                        else:
                            del self.buffer[:cursor]
                            self.rejected += 1
                            break
                    cursor = self.buffer.find(MAGIC, cursor + 1)
                else:
                    break
                continue
            try:
                frame = radar_frame(bytes(self.buffer[:size]), self.diagnostic)
            except ValueError:
                del self.buffer[0]
                self.rejected += 1
                continue
            del self.buffer[:size]
            if self.last is not None:
                diff = (frame.frame_id - self.last.frame_id) & 0xFFFFFFFF
                if (
                    not 0 < diff < 2**31
                    or frame.platform != self.last.platform
                    or frame.version != self.last.version
                ):
                    self.rejected += 1
                    continue
                self.gaps += int(diff != 1)
            self.last = frame
            out.append(frame)
        return out


def ubx_checksum(body: bytes) -> bytes:
    a = b = 0
    for v in body:
        a = (a + v) & 255
        b = (b + a) & 255
    return bytes([a, b])


@dataclass(frozen=True)
class Fix:
    tow_ms: int
    valid: bool
    speed_mps: float | None
    near: tuple[str, ...] = ()
    source: str = "UBX"


@dataclass(frozen=True)
class Landmark:
    latitude: float
    longitude: float
    hazard: str

    def nearby(self, lat: float, lon: float) -> bool:
        if (
            not -90 <= self.latitude <= 90
            or not -180 <= self.longitude <= 180
            or self.hazard not in ("pothole", "speed_breaker", "nh_blackspot")
        ):
            raise ValueError("invalid offline hazard map")
        x = math.sin(math.radians(self.latitude - lat) / 2) ** 2
        y = (
            math.cos(math.radians(self.latitude))
            * math.cos(math.radians(lat))
            * math.sin(math.radians(self.longitude - lon) / 2) ** 2
        )
        return x + y <= math.sin(50 / 12742000) ** 2


def coordinate(raw: str, hemisphere: str, symbols: str) -> float:
    degrees, minutes = divmod(float(raw), 100)
    if hemisphere not in tuple(symbols) or degrees < 0 or not 0 <= minutes < 60:
        raise ValueError("invalid NMEA coordinate")
    return (degrees + minutes / 60) * (1 if hemisphere == symbols[0] else -1)


@dataclass
class Navigation:
    """RAM-only lookup on NAV-PVT or RMC. Never infer PPS lock or retain a route."""

    landmarks: tuple[Landmark, ...] = ()

    def lookup(self, lat: float, lon: float) -> tuple[str, ...]:
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("coordinate outside Earth")
        return tuple(item.hazard for item in self.landmarks if item.nearby(lat, lon))

    def rmc(self, raw: bytes) -> Fix:
        body, checksum = raw[1:].strip().split(b"*")
        check = 0
        for octet in body:
            check ^= octet
        if len(checksum) != 2 or check != int(checksum, 16):
            raise ValueError("NMEA checksum")
        fields = body.decode("ascii").split(",")
        if fields[2] != "A" or (len(fields) > 12 and fields[12] not in ("A", "D")):
            return Fix(-1, False, None, source="RMC")
        speed = float(fields[7]) * 1852 / 3600
        if not 0 <= speed <= 150:
            raise ValueError("invalid RMC speed")
        return Fix(
            -1,
            True,
            speed,
            self.lookup(
                coordinate(fields[3], fields[4], "NS"), coordinate(fields[5], fields[6], "EW")
            ),
            "RMC",
        )

    buffer: bytearray = field(default_factory=bytearray)
    rejected: int = 0

    def feed(self, data: bytes) -> list[Fix]:
        if len(data) > MAX_PACKET:
            raise ValueError("oversized serial read")
        self.buffer.extend(data)
        result = []
        while True:
            start = self.buffer.find(b"\xb5\x62")
            nmea = self.buffer.find(b"$")
            if nmea >= 0 and (start < 0 or nmea < start):
                end = self.buffer.find(b"\n", nmea)
                if start >= 0 and (end < 0 or start < end):
                    del self.buffer[:start]
                    continue
                if end < 0 and len(self.buffer) - nmea <= 128:
                    del self.buffer[:nmea]
                    break
                if end < 0:
                    del self.buffer[: nmea + 1]
                    continue
                line = bytes(self.buffer[nmea:end])
                del self.buffer[: end + 1]
                if line.startswith((b"$GPRMC,", b"$GNRMC,")):
                    try:
                        result.append(self.rmc(line))
                    except (ValueError, IndexError):
                        self.rejected += 1
                continue
            if start < 0:
                del self.buffer[: max(0, len(self.buffer) - 1)]
                break
            del self.buffer[:start]
            if len(self.buffer) < 6:
                break
            size = int.from_bytes(self.buffer[4:6], "little")
            if size > 4096:
                self.rejected += 1
                del self.buffer[0]
                continue
            if len(self.buffer) < size + 8:
                break
            body = bytes(self.buffer[2 : 6 + size])
            if ubx_checksum(body) != self.buffer[6 + size : 8 + size]:
                del self.buffer[0]
                self.rejected += 1
                continue
            del self.buffer[: size + 8]
            if body[:2] != b"\x01\x07":
                continue
            if size != 92:
                self.rejected += 1
                continue
            p = body[4:]
            tow = struct.unpack_from("<I", p)[0]
            speed = struct.unpack_from("<i", p, 60)[0] / 1000
            ok = (
                tow < 604800000
                and p[20] == 3
                and bool(p[21] & 1)
                and (p[11] & 7) == 7
                and speed >= 0
            )
            lon, lat = struct.unpack_from("<ii", p, 24)
            ok = ok and abs(lon) <= 1800000000 and abs(lat) <= 900000000 and speed <= 150
            result.append(
                Fix(tow, ok, speed if ok else None, self.lookup(lat / 1e7, lon / 1e7) if ok else ())
            )
        return result
