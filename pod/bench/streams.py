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
class RadarFrame:
    version: int
    platform: int
    frame_id: int
    cycles: int
    points: tuple[Point, ...]


def radar_frame(raw: bytes) -> RadarFrame:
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
    if total != pos and (total % 32 or total - pos >= 32):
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
    return RadarFrame(version, platform, number, cycles, tuple(points))


@dataclass
class RadarStream:
    buffer: bytearray = field(default_factory=bytearray)
    rejected: int = 0
    last: RadarFrame | None = None
    gaps: int = 0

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
                break
            try:
                frame = radar_frame(bytes(self.buffer[:size]))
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


@dataclass
class Navigation:
    """Extract UBX-NAV-PVT from mixed UBX/NMEA. Discard position and never infer PPS lock."""

    buffer: bytearray = field(default_factory=bytearray)
    rejected: int = 0

    def feed(self, data: bytes) -> list[Fix]:
        if len(data) > MAX_PACKET:
            raise ValueError("oversized serial read")
        self.buffer.extend(data)
        result = []
        while True:
            start = self.buffer.find(b"\xb5\x62")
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
            result.append(Fix(tow, ok, speed if ok else None))
        return result
