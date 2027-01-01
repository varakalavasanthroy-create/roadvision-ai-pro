"""Desktop mirror of firmware policy, plus synthetic SOS and head-nod events."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from math import hypot, isfinite
from typing import Any

from protocol.hazard_packet import SURFACE_KINDS, Kind, State
from protocol.link_transport import Receiver


def urgent_accent(now_us: int, ttc_ms: int) -> bool:
    """Four pulses per second, only on urgent collision chevrons."""
    if now_us < 0 or ttc_ms < 0:
        raise ValueError("invalid clock or TTC")
    return ttc_ms <= 2000 and (now_us // 125_000) % 2 == 0


def optical_screen(
    transmission: tuple[float, float, float], emitter_nm: int, pupil_mm: float, nits: float
) -> float:
    """Return differential transmission for a neutral, three-band SIL fixture."""
    if (
        emitter_nm != 525
        or not 2.5 <= pupil_mm <= 4
        or not 5 <= nits <= 15
        or len(transmission) != 3
        or not all(0.85 <= t <= 1 for t in transmission)
    ):
        raise ValueError("outside optical screen")
    bias = max(transmission) - min(transmission)
    if bias:
        raise ValueError("non-neutral transmission")
    return bias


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


GLYPHS = {
    Kind.FCW: "❯",
    Kind.LANE: "LANE",
    Kind.POTHOLE: "POTHOLE",
    Kind.SIGN: "SIGN",
    Kind.GLYPH_SPEED_BREAKER: "SPEED BREAKER",
    Kind.GLYPH_SURFACE_CRACK_D20: "CRACK D20",
}

# Angular vertices, mirrored in the C stroke templates.
SURFACE_STROKES = {
    "POTHOLE": ((-0.6, 0.35), (-0.3, -0.45), (0.3, -0.45), (0.6, 0.35)),
    "SPEED BREAKER": ((-0.6, -0.35), (-0.3, 0.45), (0.3, 0.45), (0.6, -0.35)),
    "CRACK D20": ((-0.45, 0.6), (0.2, 0.2), (-0.2, -0.2), (0.45, -0.6)),
}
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
        priority = (Kind.FCW, Kind.LANE, *SURFACE_KINDS, Kind.SIGN)
        occupied: set[int] = set()
        for threat in sorted(packet.threats, key=lambda t: priority.index(t.kind)):
            if threat.kind not in ALLOWED[packet.state]:
                continue
            if chime is not None and threat.kind in SURFACE_KINDS:
                continue
            left = threat.azimuth_cdeg < 0
            if threat.kind == Kind.FCW and chime is None:
                chime = "left" if left else "right" if threat.azimuth_cdeg else "center"
            slot = -8 if left else 8
            if draw and slot not in occupied:
                glyphs.append(Glyph(GLYPHS[threat.kind], slot, 0))
                occupied.add(slot)
        if (
            chime is None
            and draw
            and self.thermal == 0
            and packet.state == State.NOMINAL_FUSION
            and any(g.name in SURFACE_STROKES for g in glyphs)
        ):
            chime = "surface-soft"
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



def show_lab(source: Callable[[], Iterator[dict[str, Any]]]) -> None:
    """Draw C strokes on a calibrated angular grid. Telemetry stays outside the HUD."""
    import tkinter as tk
    from time import monotonic

    window=tk.Tk()
    window.title("RoadVision   /   Architecture C    •    SIL cockpit")
    canvas=tk.Canvas(window,width=980,height=620,bg="#080f14",highlightthickness=0)
    canvas.pack()
    def label(x: int,y: int,s: str,size: int=11,color: str="#a6bdcb") -> None:
        canvas.create_text(x,y,text=s,fill=color,font=("Consolas",size),anchor="w")
    stream=source()
    paused=False
    def toggle(event: tk.Event[tk.Misc]) -> None:
        nonlocal paused
        paused=not paused
    window.bind("<space>",toggle)
    window.bind("<Escape>",lambda e:window.destroy())
    def update() -> None:
        nonlocal stream
        start=monotonic()
        if not paused:
            row=next(stream,None)
            if row is None:
                stream=source()
                window.after(300,update)
                return
            canvas.delete("all")
            label(30,33,"ROADVISION    /    C     +     "+row["scene"].upper(),15,"#dfecf1")
            label(650,33,"VIRTUAL  •  525 nm   /   SIL",11,"#6edbb4")
            canvas.create_rectangle(24,71,622,577,fill="#020706",outline="#263943")
            # Guides are simulator overlays. No telemetry enters the foveal region.
            for r in (5,6,10):
                d=r*22
                canvas.create_oval(323-d,324-d,323+d,324+d,outline="#20313b",dash=(3,7))
                label(334,316-d,str(r)+"°",9,"#627882")
            for x,y,u,v in row["strokes"]:
                canvas.create_line(323+22*x,324-22*y,323+22*u,324-22*v,
                   fill=f"#18{int(255*row['nits']/15):02x}46",width=3,capstyle="round")
            fields=[("SUPERVISOR",row["state"]),("DISPLAY ENABLE",f"{row['nits']:g} nit"),
                    ("TRANSPORT",row["bearer"]),("EGO SPEED",f"{row['speed']:g} km/h"),
                    ("TTC",str(row["ttc_ms"])+" ms" if row["ttc_ms"] else "INHIBITED / NONE"),
                    ("D6 RELATIVE YAW",f"{row['relative_yaw']:.2f}°" if row["relative_yaw"] is not None else "INHIBITED"),
                    ("D2 MODELED CUTOFF",f"{row['cutoff_us']/1000:g} ms" if row["cutoff_us"] else "ARMED")]
            for j,(k,val) in enumerate(fields):
                label(650,90+64*j,k,10)
                label(650,114+64*j,val,14,"#66edb3" if j else "#ffffff")
            label(650,550,row["advisory"] or "5° EXCLUSION   /   PASS",10,"#f8c767")
            label(30,600,"SPACE  pause/resume      ESC  close       "+f"RADAR FRAME   {row['tick']:04d}",10)
        window.after(max(1,25-round((monotonic()-start)*1000)),update)
    window.after(1,update)
    window.mainloop()
