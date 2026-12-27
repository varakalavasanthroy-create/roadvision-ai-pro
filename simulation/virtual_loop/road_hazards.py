"""Offline Indian-road fixtures. Coordinates are metres from the ego front bumper."""

from dataclasses import dataclass
from math import atan2, cos, degrees, exp, pi, sin
from typing import Any

KINDS = ("pothole", "pedestrian", "cattle", "bike", "breaker")
# Distance to the first encounter and separation following each encounter.
FIRST = (21.0, 36.0, 43.0, 24.0, 32.0)
SPACING = (63.0, 82.0, 91.0, 120.0, 76.0)
PERIOD = sum(SPACING)
WIDTH = {"pedestrian": 0.54, "cattle": 2.05, "bike": 0.8}
DEPTH = {"pedestrian": 0.48, "cattle": 0.79, "bike": 2.05}


@dataclass
class Hazard:
    uid: int
    kind: str
    x: float
    gap: float
    vx: float = 0.0
    speed: float = 0.0
    phase: float = 0.0

    def heading(self, lateral: float) -> float:
        return degrees(atan2(self.x - lateral, max(0.1, self.gap)))

    def conflict(self, lateral: float, ego_speed: float) -> bool:
        """Use predicted crossing occupancy and the current vehicle footprint."""
        half = 0.9 + WIDTH[self.kind] * 0.5
        if abs(self.x - lateral) <= half:
            return True
        approach = ego_speed - self.speed
        if approach <= 0 or not 0 < self.gap / approach <= 4.5:
            return False
        future = self.x + self.vx * (self.gap / approach)
        return abs(future - lateral) < half

    def contact(self, lateral: float) -> bool:
        return (
            -4.45 - DEPTH[self.kind] <= self.gap <= 0
            and abs(self.x - lateral) <= 0.9 + WIDTH[self.kind] / 2
        )

    def data(self) -> dict[str, Any]:
        return dict(
            id=self.uid,
            kind=self.kind,
            x=self.x,
            gap=self.gap,
            vx=self.vx,
            phase=self.phase,
            speed=self.speed,
        )


class HazardRoute:
    """Repeatable mixed route. A selected encounter rotates the start of the route."""

    def __init__(self, start: int) -> None:
        if not 1 <= start <= len(KINDS):
            raise ValueError("select a hazard from 1 to 5")
        index = start - 1
        self.start = start
        self.plan = []
        pos = FIRST[index]
        for offset in range(len(KINDS)):
            k = (index + offset) % len(KINDS)
            self.plan.append((pos, KINDS[k]))
            pos += SPACING[k]
        self.triggers: dict[int, float] = {}
        self.items: list[Hazard] = []
        self.pitch = 0.0

    def sample(self, s: float, t: float, speed: float, lateral: float) -> None:
        self.items = []
        self.pitch = 0.0
        # Keep motion continuous while passing the boundary between repetitions.
        cycle = int(s // PERIOD)
        for lap in range(max(0, cycle - 1), cycle + 2):
            for i, (base, kind) in enumerate(self.plan):
                uid = lap * len(KINDS) + i + 1
                gap = lap * PERIOD + base - s
                if gap > 175 or (gap < -12 and kind != "bike"):
                    continue
                if kind in ("pothole", "breaker"):
                    x = -0.68 if lap % 2 == 0 else 4.28
                    if kind == "breaker":
                        x = 1.8
                    if kind == "breaker" or abs(abs(x - lateral) - 0.73) < 0.57:
                        # Wheel contact and rear axle follow-through, desktop view only.
                        for axle, scale in ((0.86, 1.0), (3.5, -0.64)):
                            u = gap + axle
                            rise = (
                                0.011 * exp(-u * u / 1.5)
                                if kind == "breaker"
                                else -0.006 * exp(-u * u / 0.22)
                            )
                            self.pitch += scale * rise * min(1, speed / 6)
                    self.items.append(Hazard(uid, kind, x, gap))
                    continue
                if kind == "bike":
                    # Helmeted rider pulls out from the shoulder into the near lane.
                    if gap <= 42 and speed >= 1 and uid not in self.triggers:
                        self.triggers[uid] = t
                    dt = max(0.0, t - self.triggers.get(uid, t))
                    velocity = min(6.5, dt * 2.6)
                    advance = 1.3 * min(2.5, dt) ** 2 + 6.5 * max(0.0, dt - 2.5)
                    # The rider follows a fixed merge path even if the driver evades.
                    u = min(1.0, max(0.0, (dt - 1.25) / 3.2))
                    x = -2.42 + 1.94 * (0.5 - 0.5 * cos(pi * u))
                    vx = 1.94 * 0.5 * pi * sin(pi * u) / 3.2
                    if -9 <= gap + advance <= 140:
                        self.items.append(
                            Hazard(uid, kind, x, gap + advance, vx, velocity, advance / 0.32)
                        )
                    continue
                # A person steps off the left shoulder. A cow enters from the median.
                person = kind == "pedestrian"
                start_x = -2.52 if person else 4.35
                vx = 1.26 if person else -1.13
                horizon = 3.1 if person else 4.3
                if (
                    uid not in self.triggers
                    and speed > 0.5
                    and gap <= max(10.0, min(46.0, speed * horizon))
                ):
                    self.triggers[uid] = t
                duration = max(0.0, t - self.triggers.get(uid, t))
                x = start_x + vx * duration
                # End a crossing beyond the active lanes.
                if -3.65 < x < 5.45:
                    self.items.append(
                        Hazard(
                            uid,
                            kind,
                            x,
                            gap,
                            vx if uid in self.triggers else 0.0,
                            0.0,
                            duration * (5.9 if person else 4.05),
                        )
                    )
        self.triggers = {k: v for k, v in self.triggers.items() if k >= (cycle - 1) * len(KINDS)}

    def surface(self, lateral: float, speed: float, heavy: bool) -> Hazard | None:
        if speed < 0.5:
            return None
        for item in self.items:
            if item.kind == "pothole" and (
                not heavy
                and speed * 3.6 <= 40
                and abs(abs(item.x - lateral) - 0.73) < 0.57
                and 0.3 < item.gap <= 15.8
            ):
                return item
            if item.kind == "breaker" and 0.3 < item.gap <= min(30.0, max(12.0, 3.2 * speed)):
                return item
        return None
