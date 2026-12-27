"""Deterministic, keyboard-controlled driver and surrounding traffic for offline SIL."""

import math
import threading
from dataclasses import dataclass
from typing import Any

from simulation.virtual_loop.night_drive import NightScene, scene
from simulation.virtual_loop.road_hazards import WIDTH, Hazard, HazardRoute

RATE = 40
DT = 1 / RATE
LANE_M = 3.6
MAX_SPEED = 84 / 3.6  # Exercise stays within the wet-road SSD envelope.
INPUT_TIMEOUT = 0.65


@dataclass(frozen=True)
class Pedals:
    throttle: bool = False
    brake: bool = False
    lane: int = 0
    paused: bool = True
    heavy_rain: bool = False
    night: bool = False
    high_beams: bool = False
    dense_fog: bool = False


class Controls:
    """Each browser stream owns a separate latest-input mailbox."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seq = -1
        self._at = -math.inf
        self._input = Pedals()

    def apply(self, data: dict[str, object], now: float) -> bool:
        weather = {"heavy", "night", "beams", "dense"}
        if any(type(data.get(key, False)) is not bool for key in weather):
            raise ValueError("invalid weather")
        if set(data) - weather != {"seq", "throttle", "brake", "lane", "paused"}:
            raise ValueError("unexpected controls")
        seq, lane = data["seq"], data["lane"]
        throttle, brake, paused = data["throttle"], data["brake"], data["paused"]
        if (
            type(seq) is not int
            or not 0 <= seq < 2**53
            or type(lane) is not int
            or lane not in (0, 1)
            or type(throttle) is not bool
            or type(brake) is not bool
            or type(paused) is not bool
        ):
            raise ValueError("invalid controls")
        with self._lock:
            if seq <= self._seq:
                return False
            self._input = Pedals(
                throttle and not brake and not paused,
                brake and not paused,
                lane,
                paused,
                heavy_rain=bool(data.get("heavy")),
                night=bool(data.get("night")),
                high_beams=bool(data.get("beams")),
                dense_fog=bool(data.get("dense")),
            )
            self._seq, self._at = seq, now
            return True

    def snapshot(self, now: float) -> Pedals:
        with self._lock:
            if now - self._at > INPUT_TIMEOUT:
                return Pedals(
                    lane=self._input.lane,
                    heavy_rain=self._input.heavy_rain,
                    night=self._input.night,
                    high_beams=self._input.high_beams,
                    dense_fog=self._input.dense_fog,
                )
            return self._input


@dataclass
class Vehicle:
    lane: int
    number: int
    gap: float  # Longitudinal distance between ego front and other rear bumper.
    speed: float

    @property
    def truck(self) -> bool:
        return self.lane == 0 and self.number % 2 == 0

    @property
    def length(self) -> float:
        return 7.5 if self.truck else 4.64

    @property
    def width(self) -> float:
        return 2.48 if self.truck else 1.87

    def overlaps(self, x: float) -> bool:
        return abs(self.lane * LANE_M - x) < self.width / 2 + 0.9

    def render(self) -> tuple[int, int, float]:
        return (self.lane, -1 if self.truck else (self.number + self.lane * 2) % 4, self.gap)


class ManualDrive:
    """A two-lane virtual road. The HUD never controls pedals or steering."""

    def __init__(self, course: int = 0) -> None:
        self.route = HazardRoute(course) if course else None
        self.actor: Hazard | None = None
        self.road_cue: Hazard | None = None
        self.inputs = Pedals()
        self.speed = self.travel = self.lateral = self.vx = 0.0
        self.time = 0.0
        self.collision = False
        traffic = (
            [(0, 98.0, 135.0, 19.0), (1, 79.0, 152.0, 21.0)]
            if course
            else [(0, 24.0, 85.0, 8.5), (1, 43.0, 112.0, 15.5)]
        )
        self.vehicles = [
            Vehicle(lane, n, start + n * spacing, speed)
            for lane, start, spacing, speed in traffic
            for n in range(-1, 4)
        ]
        self.spacing = [row[2] for row in traffic]
        self._targets()

    def _targets(self) -> None:
        in_path = [v for v in self.vehicles if v.overlaps(self.lateral)]
        self.collision = self.collision or any(-4.45 - v.length <= v.gap <= 0 for v in in_path)
        ahead = min((v for v in in_path if 0 < v.gap <= 150), key=lambda v: v.gap, default=None)
        self.target = (ahead.lane, ahead.number) if ahead else None
        self.gap = ahead.gap if ahead else 151.0
        self.closing = self.speed - ahead.speed if ahead else 0.0
        self.bearing_deg = (
            math.degrees(math.atan2(ahead.lane * LANE_M - self.lateral, self.gap)) if ahead else 0.0
        )
        self.actor = None
        self.road_cue = None
        if self.route:
            self.route.sample(self.travel, self.time, self.speed, self.lateral)
            self.road_cue = self.route.surface(self.lateral, self.speed, self.inputs.heavy_rain)
            for item in self.route.items:
                if item.kind not in WIDTH:
                    continue
                self.collision |= item.contact(self.lateral)
                if 0 < item.gap < self.gap and item.conflict(self.lateral, self.speed):
                    self.actor = item
                    self.target = (-1, item.uid)
                    self.gap = item.gap
                    self.closing = self.speed - item.speed
                    self.bearing_deg = item.heading(self.lateral)
        self.blind = [
            any(v.lane == lane and -v.length - 10 < v.gap < 3 for v in self.vehicles)
            for lane in (0, 1)
        ]

    def _traffic(self, ds: float) -> None:
        for lane, spacing in enumerate(self.spacing):
            line = [v for v in self.vehicles if v.lane == lane]
            # The car behind cannot drive through a stationary driver. Queue followers.
            limit = math.inf
            for v in reversed(line):
                if v.overlaps(self.lateral) and v.gap < -4.45 - v.length:
                    limit = min(limit, -v.length - 7.0)
                if self.route:
                    # Keep passing traffic behind active crossings and the merging bike.
                    for actor in self.route.items:
                        if actor.kind not in WIDTH or v.gap + v.length > actor.gap:
                            continue
                        if actor.conflict(lane * LANE_M, v.speed):
                            stop_at = actor.gap - v.length - 3.0
                            limit = min(limit, max(v.gap, stop_at) - ds)
                v.gap = min(limit, v.gap + v.speed * DT - ds)
                limit = v.gap - v.length - 9
            if line[0].gap > -28:
                first = line[0]
                self.vehicles.insert(
                    0, Vehicle(lane, first.number - 1, first.gap - spacing, first.speed)
                )
            if line[-1].gap < 190:
                last = line[-1]
                self.vehicles.append(Vehicle(lane, last.number + 1, last.gap + spacing, last.speed))
        self.vehicles = [v for v in self.vehicles if -175 < v.gap < 360]

    def read(self) -> tuple[float, float, float]:
        """One 25 ms physics step, sampled once per independent radar frame."""
        if not self.inputs.paused and not self.collision:
            start = self.speed
            if self.inputs.brake:
                acceleration = -3.4
            elif self.inputs.throttle:
                acceleration = 3.4 - 0.0022 * start**2
            else:
                acceleration = -0.27 - 0.0012 * start**2
            self.speed = max(0.0, min(MAX_SPEED, start + acceleration * DT))
            ds = (start + self.speed) * 0.5 * DT
            self.travel += ds
            self.time += DT
            error = self.inputs.lane * LANE_M - self.lateral
            # Damped steering, limited by forward speed, with no stationary sidestep.
            limit = min(2.45, self.speed * 0.24)
            command = max(-limit, min(limit, error * 3.5))
            self.vx += max(-3.2 * DT, min(3.2 * DT, command - self.vx))
            self.vx = max(-limit, min(limit, self.vx))
            if self.vx * error >= 0 and abs(error) <= max(0.003, abs(self.vx * DT)):
                self.lateral, self.vx = self.inputs.lane * LANE_M, 0.0
            else:
                self.lateral = max(0.0, min(LANE_M, self.lateral + self.vx * DT))
            self._traffic(ds)
            self._targets()
        return self.speed * 3.6, self.gap, self.closing

    @property
    def night_scene(self) -> NightScene | None:
        if not self.inputs.night:
            return None
        return scene(self.travel, self.time, self.lateral, self.inputs.high_beams)

    def view(self) -> dict[str, Any]:
        lighting = self.night_scene
        return dict(
            lights=(lighting.near, lighting.far, *lighting.beams) if lighting else None,
            lux=lighting.lux if lighting else 60.0,
            fog_bank=lighting.bank if lighting and self.inputs.dense_fog else None,
            t=self.time,
            s=self.travel,
            speed=self.speed * 3.6,
            gap=self.gap if self.target else None,
            closing=self.closing,
            x=self.lateral,
            steer=self.vx,
            lane=self.inputs.lane,
            brake=self.inputs.brake,
            throttle=self.inputs.throttle,
            blind=self.blind,
            crashed=self.collision,
            hazards=[item.data() for item in self.route.items] if self.route else [],
            pitch=self.route.pitch if self.route else 0.0,
            course=self.route.start if self.route else 0,
            vehicles=[v.render() for v in self.vehicles if -25 < v.gap <= 190],
        )
