"""Bounded encrypted metadata queue. No free-text fields, location, pixels or identifiers."""

import json
import math
import os
from collections import deque
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from protocol.hazard_packet import HazardPacket, Kind, State, Weather

WINDOW_US = 60_000_000
# Two hex encodings, per-event nonce/tag and up to 3000 four-track records.
MAX_SNAPSHOT_HEX = 8_000_000
AAD = b"RoadVision/incident/v1/"
STATES = ("ALIGNED", "CAL_DEGRADED", "POD_DETACHED")


@dataclass(frozen=True, slots=True)
class Event:
    at_us: int
    speed_mps: float
    longitudinal_g: float
    tracks: tuple[tuple[float, float, float], ...]  # range, lateral, closing
    calibration: str
    fcw: int  # none, caution, urgent
    glare: bool

    def encode(self) -> bytes:
        def number(v: float, low: float, high: float) -> bool:
            return type(v) in (int, float) and math.isfinite(v) and low <= v <= high

        if (
            type(self.at_us) is not int
            or not 0 <= self.at_us < 2**63
            or not number(self.speed_mps, 0, 150)
            or not number(self.longitudinal_g, -20, 20)
            or type(self.glare) is not bool
            or type(self.fcw) is not int
            or self.fcw not in (0, 1, 2)
            or type(self.calibration) is not str
            or self.calibration not in STATES
            or type(self.tracks) is not tuple
            or len(self.tracks) > 4
            or any(
                type(t) is not tuple
                or len(t) != 3
                or not number(t[0], 0, 300)
                or not number(t[1], -150, 150)
                or not number(t[2], -150, 150)
                for t in self.tracks
            )
        ):
            raise ValueError("invalid incident metadata")
        return json.dumps(
            [
                self.at_us,
                self.speed_mps,
                self.longitudinal_g,
                self.tracks,
                self.calibration,
                self.fcw,
                self.glare,
            ],
            allow_nan=False,
        ).encode()


class IncidentRing:
    """One 40 Hz stream, one immutable freeze per arm. Persist only sealed snapshots."""

    def __init__(self, key: bytes, *, authorised: bool):
        if authorised is not True or len(key) != 32:
            raise ValueError("require recording authority and a dedicated 256-bit key")
        self._cipher = AESGCM(key)
        self._queue: deque[tuple[int, bytes]] = deque()
        self.snapshot: bytes | None = None

    def _seal(self, body: bytes, domain: bytes) -> bytes:
        nonce = os.urandom(12)
        return nonce + self._cipher.encrypt(nonce, body, AAD + domain)

    def _open(self, blob: bytes, domain: bytes) -> bytes:
        return self._cipher.decrypt(blob[:12], blob[12:], AAD + domain)

    def record(
        self,
        packet: HazardPacket,
        *,
        speed_mps: float,
        longitudinal_g: float,
        tracks: tuple[tuple[float, float, float], ...],
        calibration: str,
        glare: bool,
    ) -> bytes | None:
        """Recorder-worker input after authenticated fusion, never from a raw video stream."""
        packet.validate()
        fcw = 0
        if (
            calibration == "ALIGNED"
            and packet.state in (State.NOMINAL_FUSION, State.VISION_DEGRADED)
            and not packet.weather & Weather.WET_RADOME
        ):
            fcw = max(
                (
                    2 if t.ttc_ms <= 2000 else 1
                    for t in packet.threats
                    if t.kind == Kind.FCW and t.confidence_pct > 90 and t.closing_cms > 0
                ),
                default=0,
            )
        return self.append(
            Event(packet.tx_us, speed_mps, longitudinal_g, tracks, calibration, fcw, glare)
        )

    def append(self, e: Event) -> bytes | None:
        if self.snapshot is not None:
            return None
        if type(e) is not Event:
            raise ValueError("metadata only")
        payload = e.encode()
        if self._queue and e.at_us <= self._queue[-1][0]:
            raise ValueError("replayed sample")
        while self._queue and e.at_us - self._queue[0][0] >= WINDOW_US:
            self._queue.popleft()
        if len(self._queue) >= 3000:
            raise ValueError("exceeds 50 Hz recording contract")
        self._queue.append((e.at_us, self._seal(payload, b"frame")))
        if e.fcw == 2 or e.longitudinal_g < -0.6:
            # An outer tag binds count and order, not just individual records.
            self.snapshot = self._seal(
                json.dumps([v.hex() for _, v in self._queue]).encode(), b"freeze"
            )
            self._queue.clear()
        return self.snapshot

    def read(self, snapshot: bytes) -> list[Event]:
        result = []
        for blob in json.loads(self._open(snapshot, b"freeze")):
            at, v, g, tracks, status, fcw, glare = json.loads(
                self._open(bytes.fromhex(blob), b"frame")
            )
            result.append(Event(at, v, g, tuple(tuple(t) for t in tracks), status, fcw, glare))
        return result

    def envelope(self, snapshot: bytes) -> bytes:
        """Internal eDAR/iRAD staging. No plaintext fields or network publication."""
        events = self.read(snapshot)
        if not events or len(events) > 3000 or len(snapshot) * 2 > MAX_SNAPSHOT_HEX:
            raise ValueError("invalid event count")
        if events[-1].at_us - events[0].at_us >= WINDOW_US:
            raise ValueError("incident exceeds recording window")
        previous = -1
        for index, event in enumerate(events):
            event.encode()
            triggered = event.fcw == 2 or event.longitudinal_g < -0.6
            if event.at_us <= previous or triggered != (index == len(events) - 1):
                raise ValueError("invalid event order or trigger")
            previous = event.at_us
        return json.dumps(
            {"schema": "RV-incident-1", "alg": "AES-256-GCM", "snapshot_hex": snapshot.hex()},
            separators=(",", ":"),
        ).encode()

    def report(self, envelope: bytes) -> dict[str, float | int | bool]:
        """Authorized local prefill only. A stop is not proof of a collision."""
        if len(envelope) > MAX_SNAPSHOT_HEX + 100:
            raise ValueError("incident envelope size")
        data = json.loads(envelope)
        if not isinstance(data, dict) or type(data.get("snapshot_hex")) is not str:
            raise ValueError("missing encrypted snapshot")
        snapshot = bytes.fromhex(data["snapshot_hex"])
        if self.envelope(snapshot) != envelope:
            raise ValueError("unknown incident fields or noncanonical envelope")
        rows = self.read(snapshot)
        return {
            "duration_ms": (rows[-1].at_us - rows[0].at_us) / 1000,
            "vehicle_speed_kmh": rows[-1].speed_mps * 3.6,
            "minimum_longitudinal_g": min(e.longitudinal_g for e in rows),
            "fcw": rows[-1].fcw,
            "glare": rows[-1].glare,
        }
