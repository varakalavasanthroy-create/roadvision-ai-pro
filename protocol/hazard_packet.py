"""Version 1 little-endian packet. CRC detects accidental corruption."""
from dataclasses import dataclass
from enum import IntEnum, IntFlag
from struct import Struct
from zlib import crc32

HEADER = Struct("<4sBBBBIQ")
THREAT = Struct("<BBhHhH")
CRC = Struct("<I")
PACKET_SIZE = 64
SLOTS = 4
MAGIC = b"RVAI"
VERSION = 1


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

    def encode(self) -> bytes:
        bounded(self.kind, 1, 4)
        bounded(self.confidence_pct, 0, 100)
        bounded(self.azimuth_cdeg, -18_000, 18_000)
        bounded(self.distance_dm, 0, 65_535)
        bounded(self.closing_cms, -32_768, 32_767)
        bounded(self.ttc_ms, 0, 65_535)
        return THREAT.pack(self.kind, self.confidence_pct, self.azimuth_cdeg,
                           self.distance_dm, self.closing_cms, self.ttc_ms)


@dataclass(frozen=True)
class HazardPacket:
    seq: int
    tx_us: int
    state: State
    weather: Weather = Weather.CLEAR
    threats: tuple[Threat, ...] = ()

    def encode(self) -> bytes:
        bounded(self.seq, 0, 2**32 - 1)
        bounded(self.tx_us, 0, 2**64 - 1)
        bounded(self.state, 0, 3)
        bounded(self.weather, 0, 15)
        bounded(len(self.threats), 0, SLOTS)
        header = HEADER.pack(MAGIC, VERSION, self.state, self.weather,
                             len(self.threats), self.seq, self.tx_us)
        payload = header + b"".join(t.encode() for t in self.threats)
        payload += bytes(THREAT.size * (SLOTS - len(self.threats)))
        return payload + CRC.pack(crc32(payload))

    @classmethod
    def decode(cls, wire: bytes) -> "HazardPacket":
        if len(wire) != PACKET_SIZE or CRC.unpack_from(wire, 60)[0] != crc32(wire[:60]):
            raise ValueError("packet size or CRC mismatch")
        magic, version, state, weather, count, seq, tx_us = HEADER.unpack_from(wire)
        if magic != MAGIC or version != VERSION or count > SLOTS or weather > 15:
            raise ValueError("invalid packet header")
        end = HEADER.size + count * THREAT.size
        if any(wire[end:60]):
            raise ValueError("unused threat slots must be zero")
        threats = tuple(
            Threat(Kind(kind), confidence, azimuth, distance, closing, ttc)
            for kind, confidence, azimuth, distance, closing, ttc
            in THREAT.iter_unpack(wire[HEADER.size:end])
        )
        result = cls(seq, tx_us, State(state), Weather(weather), threats)
        result.encode()
        return result
