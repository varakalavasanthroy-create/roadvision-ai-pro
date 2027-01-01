"""Version 2 little-endian packet. CRC detects accidental corruption."""

from dataclasses import KW_ONLY, dataclass
from enum import IntEnum, IntFlag
from struct import Struct
from zlib import crc32

HEADER = Struct("<IBBBBIQ")
THREAT = Struct("<BBhHhH")
CRC = Struct("<I")
PACKET_SIZE = 64
SLOTS = 4
ZERO_SLOTS = bytes(SLOTS * THREAT.size)
VERSION = 2
MAX_AGE_MS = 150


class State(IntEnum):
    NOMINAL_FUSION = 0
    VISION_DEGRADED = 1
    RADAR_BLOCKED = 2
    CRITICAL_FAULT = 3


class Weather(IntFlag):
    CLEAR = 0
    FOG = 1
    RAIN = 2
    OPTICAL_OBSCURATION = 4
    WET_RADOME = 8


class Kind(IntEnum):
    FCW = 1
    LANE = 2
    POTHOLE = 3
    SIGN = 4
    # 5 is reserved for the local VISION LIMITED symbol.
    GLYPH_POTHOLE_D40 = POTHOLE
    GLYPH_SPEED_BREAKER = 6
    GLYPH_SURFACE_CRACK_D20 = 7


GLYPH_POTHOLE_D40 = Kind.POTHOLE
GLYPH_SPEED_BREAKER = Kind.GLYPH_SPEED_BREAKER
GLYPH_SURFACE_CRACK_D20 = Kind.GLYPH_SURFACE_CRACK_D20
SURFACE_KINDS = (GLYPH_POTHOLE_D40, GLYPH_SPEED_BREAKER, GLYPH_SURFACE_CRACK_D20)


def surface_kind(label: str) -> Kind:
    """Encode a surface class only after the pod's common surface safety gates."""
    if label in ("D40", "pothole"):
        return GLYPH_POTHOLE_D40
    if label in ("D20", "alligator_crack"):
        return GLYPH_SURFACE_CRACK_D20
    if label == "speed_breaker":
        return GLYPH_SPEED_BREAKER
    raise ValueError("unknown road surface")


def bounded(value: int, low: int, high: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"integer field outside [{low}, {high}]")


@dataclass(frozen=True)
class Threat:
    kind: Kind
    confidence_pct: int
    azimuth_cdeg: int
    distance_dm: int
    closing_cms: int
    ttc_ms: int

    def validate(self) -> None:
        bounded(self.kind, 1, 7)
        if self.kind == 5:
            raise ValueError("reserved local glyph")
        bounded(self.confidence_pct, 0, 100)
        bounded(self.azimuth_cdeg, -18_000, 18_000)
        bounded(self.distance_dm, 0, 65_535)
        bounded(self.closing_cms, -32_768, 32_767)
        bounded(self.ttc_ms, 0, 65_535)

    def encode(self) -> bytes:
        self.validate()
        return THREAT.pack(
            self.kind,
            self.confidence_pct,
            self.azimuth_cdeg,
            self.distance_dm,
            self.closing_cms,
            self.ttc_ms,
        )


@dataclass(frozen=True)
class HazardPacket:
    seq: int
    tx_us: int
    state: State
    weather: Weather = Weather.CLEAR
    threats: tuple[Threat, ...] = ()
    _: KW_ONLY
    session_id: int
    observed_us: int  # Oldest observation in this complete snapshot.

    @property
    def age_ms(self) -> int:
        bounded(self.observed_us, 0, self.tx_us)
        return (self.tx_us - self.observed_us + 999) // 1000

    def validate(self) -> None:
        bounded(self.seq, 0, 2**32 - 1)
        bounded(self.tx_us, 0, 2**64 - 1)
        bounded(self.state, 0, 3)
        bounded(self.weather, 0, 15)
        bounded(len(self.threats), 0, SLOTS)
        bounded(self.session_id, 1, 2**32 - 1)
        bounded(self.age_ms, 0, min(MAX_AGE_MS, self.tx_us // 1000))

        for threat in self.threats:
            threat.validate()

    def encode_into(self, wire: memoryview, payload: memoryview) -> None:
        """Write an entire snapshot into the link's fixed 64-byte slot."""
        self.validate()
        if len(wire) != PACKET_SIZE or len(payload) != 60 or payload.obj is not wire.obj:
            raise ValueError("expected one ICD-07 slot")
        control = (len(self.threats) << 2) | self.state
        HEADER.pack_into(
            wire,
            0,
            self.session_id,
            VERSION,
            control,
            self.weather,
            self.age_ms,
            self.seq,
            self.tx_us,
        )
        wire[HEADER.size : 60] = ZERO_SLOTS
        offset = HEADER.size
        for t in self.threats:
            THREAT.pack_into(
                wire,
                offset,
                t.kind,
                t.confidence_pct,
                t.azimuth_cdeg,
                t.distance_dm,
                t.closing_cms,
                t.ttc_ms,
            )
            offset += THREAT.size
        CRC.pack_into(wire, 60, crc32(payload))

    def encode(self) -> bytes:
        wire = memoryview(bytearray(PACKET_SIZE))
        self.encode_into(wire, wire[:60])
        return bytes(wire)

    @classmethod
    def decode(cls, wire: bytes | memoryview) -> "HazardPacket":
        if len(wire) != PACKET_SIZE or CRC.unpack_from(wire, 60)[0] != crc32(wire[:60]):
            raise ValueError("packet size or CRC mismatch")
        session, version, control, weather, age, seq, tx_us = HEADER.unpack_from(wire)
        count, state = control >> 2, control & 3
        if version != VERSION or count > SLOTS or weather > 15:
            raise ValueError("invalid packet header")
        end = HEADER.size + count * THREAT.size
        if any(wire[end:60]):
            raise ValueError("unused threat slots must be zero")
        threats = tuple(
            Threat(Kind(kind), confidence, azimuth, distance, closing, ttc)
            for kind, confidence, azimuth, distance, closing, ttc in THREAT.iter_unpack(
                wire[HEADER.size : end]
            )
        )
        result = cls(
            seq,
            tx_us,
            State(state),
            Weather(weather),
            threats,
            session_id=session,
            observed_us=tx_us - age * 1000,
        )
        result.validate()
        return result
