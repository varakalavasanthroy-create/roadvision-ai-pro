"""Desktop mirror of firmware policy, plus synthetic SOS and head-nod events."""
from dataclasses import dataclass, field
from math import hypot, isfinite

from protocol.hazard_packet import Kind, State
from protocol.link_transport import Receiver


@dataclass(frozen=True)
class Glyph:
    name: str
    x_deg: float
    y_deg: float

    def __post_init__(self) -> None:
        if not 6 <= hypot(self.x_deg, self.y_deg) <= 10:
            raise ValueError("glyph center outside the 6–10 degree peripheral annulus")


@dataclass(frozen=True)
class Frame:
    state: State
    glyphs: tuple[Glyph, ...] = ()
    green_nits: float = 0
    chime: str | None = None
    ble_only: bool = False
    hard_shutdown: bool = False

    def preview(self) -> str:
        glyphs = " ".join(f"{g.name}@({g.x_deg:+.0f}°, {g.y_deg:+.0f}°)" for g in self.glyphs)
        return f"{self.state.name} | {glyphs or 'BLANK'} | {self.green_nits:g} nits"


GLYPHS = {Kind.FCW: "❯", Kind.LANE: "LANE", Kind.POTHOLE: "POTHOLE", Kind.SIGN: "SIGN"}
ALLOWED = {
    State.NOMINAL_FUSION: frozenset(Kind),
    State.VISION_DEGRADED: frozenset({Kind.FCW}),
    State.RADAR_BLOCKED: frozenset({Kind.LANE, Kind.SIGN}),
    State.CRITICAL_FAULT: frozenset(),
}


@dataclass
class DesktopHud:
    receiver: Receiver
    thermal: int = 0
    day: bool = False
    since_us: int | None = None
    last_als_us: int = 0

    def _thermal(self, left: float, right: float) -> int:
        if self.thermal == 3 or not all(isfinite(v) and -40 <= v <= 125 for v in (left, right)):
            return 3
        hot = max(left, right)
        if abs(left - right) > 8 or hot >= 43.0:
            return 3
        if hot >= 42.3 or (self.thermal == 2 and hot >= 41.8):
            return 2
        return int(hot >= 41.5 or (self.thermal != 0 and hot >= 41.0))

    def _nits(self, lux: float, now_us: int) -> float:
        if not isfinite(lux) or lux < 0 or now_us < self.last_als_us:
            self.day, self.since_us, self.last_als_us = False, None, 0
            return 0
        self.last_als_us = now_us
        change = lux <= 100 if self.day else lux >= 200
        if not change:
            self.since_us = None
        elif self.since_us is None:
            self.since_us = now_us
        elif now_us - self.since_us >= 20_000_000:
            self.day, self.since_us = not self.day, None
        if not self.day or lux < 200:
            return min(15.0, 5 + lux / 10)
        return min(1500.0, 15 + (lux - 200) * 0.30)

    def tick(self, now_us: int, left_c: float, right_c: float, lux: float) -> Frame:
        self.thermal = self._thermal(left_c, right_c)
        ble_only = self.thermal >= 1
        hard = self.thermal == 3
        packet = self.receiver.packet
        if (hard or packet is None or self.receiver.stale(now_us)
                or packet.state == State.CRITICAL_FAULT):
            return Frame(State.CRITICAL_FAULT, ble_only=ble_only, hard_shutdown=hard)
        nits = self._nits(lux, now_us)
        if self.thermal == 1:
            nits *= 0.5
        if not self.day or lux < 200:
            nits = min(15.0, nits)
        draw = self.thermal < 2 and nits >= 5.0
        glyphs: list[Glyph] = []
        if draw and packet.state == State.VISION_DEGRADED:
            glyphs.append(Glyph("VISION LIMITED", 0, 8))
        chime = None
        priority = (Kind.FCW, Kind.LANE, Kind.POTHOLE, Kind.SIGN)
        occupied: set[int] = set()
        for threat in sorted(packet.threats, key=lambda t: priority.index(t.kind)):
            if threat.kind not in ALLOWED[packet.state]:
                continue
            left = threat.azimuth_cdeg < 0
            if threat.kind == Kind.FCW and chime is None:
                chime = "left" if left else "right" if threat.azimuth_cdeg else "center"
            slot = -8 if left else 8
            if draw and slot not in occupied:
                glyphs.append(Glyph(GLYPHS[threat.kind], slot, 0))
                occupied.add(slot)
        return Frame(packet.state, tuple(glyphs), nits if glyphs else 0.0, chime, ble_only)


@dataclass
class CrashSos:
    """Emit a local desktop event after a 30 s cancellable countdown."""
    due_us: int | None = None
    last_us: int | None = None
    signalled: bool = False

    def update(self, now_us: int, accel_axes_g: tuple[float, float, float],
               *, cancel: bool = False) -> bool:
        if (now_us < 0 or self.last_us is not None and now_us < self.last_us
                or any(not isfinite(a) for a in accel_axes_g)):
            raise ValueError("invalid SOS sensor input")
        self.last_us = now_us
        magnitude = hypot(*(max(-16.0, min(16.0, a)) for a in accel_axes_g))
        if cancel:
            self.due_us = None
            self.signalled = True
        if self.signalled:
            return False
        if self.due_us is None and magnitude >= 8:
            self.due_us = now_us + 30_000_000
        if self.due_us is not None and now_us >= self.due_us:
            self.due_us, self.signalled = None, True
            return True
        return False


@dataclass
class HeadNodMonitor:
    """Require three resolved downward-and-recover cycles within 60 seconds."""
    down_us: int | None = None
    events: list[int] = field(default_factory=list)
    last_us: int | None = None

    def update(self, now_us: int, pitch_relative_deg: float, *, highway: bool) -> bool:
        if (now_us < 0 or self.last_us is not None and now_us < self.last_us
                or not isfinite(pitch_relative_deg)):
            raise ValueError("invalid head-nod sample")
        self.last_us = now_us
        if not highway:
            self.down_us = None
            self.events.clear()
            return False
        if self.down_us is not None and now_us - self.down_us > 2_000_000:
            self.down_us = None
        if self.down_us is None and pitch_relative_deg <= -16:
            self.down_us = now_us
        elif self.down_us is not None and pitch_relative_deg >= -5:
            if now_us - self.down_us >= 200_000:
                self.events.append(now_us)
            self.down_us = None
        self.events = [t for t in self.events if now_us - t <= 60_000_000]
        return len(self.events) >= 3
