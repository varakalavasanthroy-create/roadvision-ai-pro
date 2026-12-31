"""Right, forward, up. TI closing speed is minus signed radial velocity."""

from collections import deque
from math import acos, atan2, cos, degrees, hypot, isfinite, radians, sin, sqrt
from statistics import median, stdev

from pod.bench.sensors import Attitude, level_pose
from pod.bench.streams import Point
from pod.mount import Mount


def clutter_yaw(points: tuple[Point, ...], pose: Attitude, speed: float) -> float | None:
    """Median seed per flank, then Huber refinement of v_r = -v cos(theta + yaw)."""
    if not 5 <= speed <= 45:
        return None
    rows = []
    for point in points:
        x, y, z = pose.level(point.right_m, point.forward_m, point.up_m)
        angle = atan2(x, y)
        ratio = point.closing_mps / speed
        if (
            not 20 <= abs(degrees(angle)) <= 70
            or not 5 <= hypot(x, y) <= 120
            or not abs(z) < 0.06 * hypot(x, y)
            or not point.snr_db >= 10
            or not 0 < ratio < 1
        ):
            continue
        rows.append((angle, ratio))
    estimates = []
    for sign in (-1, 1):
        seeds = [sign * acos(r) - a for a, r in rows if a * sign > 0]
        if len(seeds) < 4:
            return None
        estimates.append(median(seeds))
    if abs(degrees(estimates[0] - estimates[1])) > 1:
        return None
    delta = median(estimates)
    for _ in range(4):
        total = weight = 0.0
        left = right = 0
        for a, r in rows:
            residual = cos(a + delta) - r
            if abs(residual) * speed > 0.4:
                continue
            slope = sin(a + delta)
            w = min(1, 0.06 / max(1e-9, abs(residual) * speed))
            total += w * slope * residual
            weight += w * slope * slope
            left += int(a < 0)
            right += int(a > 0)
        if min(left, right) < 3 or left + right < 0.6 * len(rows) or weight < 0.5:
            return None
        delta += total / weight
    return degrees(delta)


class OnlineMountCalibrator:
    """One D5 attachment only. Feed independent epochs on a level, straight segment."""

    def __init__(self, mount: Mount) -> None:
        self.mount = mount
        self.generation = mount.generation
        self._history: deque[tuple[int, float, float, float]] = deque(maxlen=24)
        self._gravity: deque[tuple[float, float]] = deque(maxlen=12)
        self._last = -1
        self._good = -1
        self._fall: int | None = None
        self._stop = False
        self.yaw = self.pitch = self.roll = 0.0
        self.status = "CAL_DEGRADED"
        self.mount.enabled = False

    def _block(self, *, detached: bool = False, latch: bool = False) -> None:
        self._history.clear()
        self._gravity.clear()
        self._stop |= latch or detached
        self._good = -1
        self.status = (
            "POD_DETACHED" if detached or self.status == "POD_DETACHED" else "CAL_DEGRADED"
        )
        if self.generation == self.mount.generation:
            self.mount.enabled = False
            self.mount.guidance = self.status
            if detached:
                self.mount.impact()

    def monitor(self, at_us: int, g: float, *, retained: bool) -> None:
        """High-rate independent IMU/tamper input. A pothole alone is not separation."""
        if not retained or self.generation != self.mount.generation:
            self._block(detached=True)
        elif not isfinite(g) or g < 0:
            self._block()
        elif g < 0.25:
            if self._fall is None:
                self._fall = at_us
            self._block(detached=at_us - self._fall >= 80_000)
        else:
            if self._fall is not None and g >= 3 and 20_000 <= at_us - self._fall <= 300_000:
                self._block(detached=True)
            self._fall = None

    def ready(self, at_us: int) -> bool:
        if self.generation != self.mount.generation:
            self._block(detached=True)
        if self._good >= 0 and not 0 <= at_us - self._good <= 2_000_000:
            self._block()
        return self.status == "ALIGNED" and self.mount.enabled and not self._stop

    def lateral_bound(self, distance_m: float) -> float:
        return abs(distance_m) * sin(radians(0.5 if self.status == "ALIGNED" else 10))

    def correct(self, point: Point) -> tuple[float, float, float]:
        if (
            self.status != "ALIGNED"
            or not self.mount.enabled
            or self.generation != self.mount.generation
        ):
            raise ValueError(self.status)
        x, y, z = Attitude(radians(self.pitch), radians(self.roll), False).level(
            point.right_m, point.forward_m, point.up_m
        )
        a = radians(self.yaw)
        return x * cos(a) + y * sin(a), y * cos(a) - x * sin(a), z

    def update(
        self,
        at_us: int,
        accel: tuple[float, float, float],
        speed: float,
        points: tuple[Point, ...],
        *,
        steady: bool,
    ) -> bool:
        was = self.ready(at_us)
        if self._stop or at_us <= self._last or self.mount.mount_class is None:
            self._block()
            return False
        self._last = at_us
        if not all(isfinite(v) for v in (*accel, speed)) or speed < 0:
            self._block()
            return False
        if not steady or not abs(hypot(*accel) - 9.80665) < 0.18:
            return was
        try:
            pose = level_pose(*accel)
        except ValueError:
            self._block()
            return False
        pitch, roll = degrees(pose.pitch), degrees(pose.roll)
        yaw = clutter_yaw(points, pose, speed)
        if max(abs(pitch), abs(roll), abs(yaw or 0)) > 10:
            self._block(latch=True)
            return False
        if was and max(abs(pitch - self.pitch), abs(roll - self.roll)) > 0.5:
            self._block()
            return False
        if not was:
            # Leveling is observable even while parked. Never grant D5 on gravity alone.
            self._gravity.append((pitch, roll))
            self.pitch = median(p for p, _ in self._gravity)
            self.roll = median(r for _, r in self._gravity)
        if yaw is None:
            return was
        if was and abs(yaw - self.yaw) > 0.5:
            self._block()
            return False
        if self._history and at_us - self._history[-1][0] < 500_000:
            return was
        if self._history and at_us - self._history[-1][0] > 2_000_000:
            self._block()
            was = False
        self._history.append((at_us, yaw, pitch, roll))
        if len(self._history) < 12:
            return False
        values = [[row[i] for row in self._history] for i in (1, 2, 3)]
        centers = [median(v) for v in values]
        # Engineering convergence bound on epoch scatter, not ground-truth accuracy.
        bounds = [
            abs(v[-1] - m) + 3 * stdev(v) / sqrt(len(v))
            for v, m in zip(values, centers, strict=True)
        ]
        if max(bounds) > 0.5:
            self._block()
            return False
        gain = 0.05 if was else 1.0
        self.yaw, self.pitch, self.roll = (
            a + gain * (b - a)
            for a, b in zip((self.yaw, self.pitch, self.roll), centers, strict=True)
        )
        if not self.mount.verify(
            self.generation, abs(yaw - self.yaw), abs(pitch - self.pitch), certain=True
        ):
            self._block()
            return False
        self._good = at_us
        self.status = "ALIGNED"
        return True
