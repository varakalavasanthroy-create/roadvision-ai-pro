"""Bounded bench recovery. Time in monotonic microseconds unless noted."""

from collections.abc import Callable, Generator, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from threading import Lock
from time import sleep

import numpy as np
import yaml

from pod.bench.edge import SIDE, Rgb
from pod.bench.streams import RadarFrame, RadarStream
from pod.fusion_kalman import Calibration
from pod.radar_fmcw import DATA_BAUD, data_baud
from scripts.hardware.validate_pinmux import PinLoader


def extrinsics(path: Path, mount: str, digest: str, *, simulation: bool = False) -> Calibration:
    raw = path.read_bytes()
    spec = yaml.load(raw, Loader=PinLoader)
    if (
        path.is_symlink()
        or sha256(raw).hexdigest() != digest
        or not mount.strip()
        or spec["frame"] != "leveled_right_down_forward_to_rectified_rgb640"
        or spec["mount"] != mount
        or (mount == "SIL") != simulation
        or spec["status"] != ("PHYSICAL_GATE_OPEN" if simulation else "BENCH_MEASURED")
    ):
        raise ValueError("mount, calibration or review mismatch")
    r, t, k = (
        np.array(spec[key], dtype=float) for key in ("rotation", "translation_m", "camera_matrix")
    )
    cal = Calibration(r, t, k)
    if not (0 <= k[0, 2] < SIDE and 0 <= k[1, 2] < SIDE and np.linalg.norm(t) < 1):
        raise ValueError("invalid camera centre or baseline")
    for a in (r, t, k):
        a.flags.writeable = False
    return cal


class LatestFrames:
    """One consumer. Transfer exclusive ownership of a contiguous RGB buffer on offer."""

    def __init__(self, capacity: int = 3) -> None:
        if not 1 <= capacity <= 8:
            raise ValueError("bounded RGB pool")
        self.capacity = capacity
        self.lock = Lock()
        self.pending: list[tuple[int, Rgb]] = []
        self.leased: Rgb | None = None
        self.last = -1
        self.dropped = 0

    def _drop(self) -> None:
        self.pending.pop(0)[1].fill(0)
        self.dropped += 1

    def offer(self, at: int, rgb: Rgb) -> None:
        with self.lock:
            if (
                rgb.dtype != np.uint8
                or rgb.shape != (SIDE, SIDE, 3)
                or not rgb.flags.c_contiguous
                or not rgb.flags.writeable
                or not rgb.flags.owndata
                or at <= self.last
                or self.leased is rgb
                or any(p is rgb for _, p in self.pending)
            ):
                raise ValueError("stale, shared or invalid capture")
            self.last = at
            if len(self.pending) == self.capacity:
                self._drop()
            self.pending.append((at, rgb))

    @contextmanager
    def latest(self, now: int) -> Iterator[tuple[int, Rgb]]:
        with self.lock:
            if self.leased is not None:
                raise RuntimeError("consumer busy")
            while len(self.pending) > 1:
                self._drop()
            if not self.pending or not 0 <= now - self.pending[0][0] < 10_000:
                if self.pending:
                    self._drop()
                raise TimeoutError("no fresh capture")
            at, rgb = self.pending.pop()
            self.leased = rgb
        try:
            yield at, rgb
        finally:
            with self.lock:
                rgb.fill(0)
                self.leased = None

    def clear(self) -> None:
        with self.lock:
            while self.pending:
                self._drop()


@dataclass
class WetLatch:
    wet: bool = False
    clear: int = 0
    last: int = -1

    def update(self, at: int, drop: float) -> bool:
        if at <= self.last or at - self.last > 37500 or drop > 1:
            self.clear = 0
        if drop >= 2:
            self.wet = True
        elif self.wet and drop <= 1 and at - self.last >= 25000:
            self.clear += 1
            if self.clear >= 8:
                self.wet = False
                self.clear = 0
        self.last = max(at, self.last)
        return self.wet


def reconnect(
    connect: Callable[[], Iterable[RadarFrame]],
    withdraw: Callable[[], None],
    stopped: Callable[[], bool],
    wait: Callable[[float], None] = sleep,
) -> Generator[RadarFrame, None, None]:
    """A connector owns and closes its transport. Never splice fragments across connections."""
    pause = 0.05
    while not stopped():
        try:
            stream = iter(connect())
            try:
                for frame in stream:
                    if stopped():
                        return
                    yield frame
                    pause = 0.05
            finally:
                close = getattr(stream, "close", None)
                if close:
                    close()
        except (OSError, ValueError):
            pass
        withdraw()
        if not stopped():
            wait(pause)
            pause = min(2.0, pause * 2)


def uart_frames(path: str, *, radar_baud: int = 921600) -> Iterator[RadarFrame]:
    from pod.bench.platform_io import linux_driver as import_module

    with import_module("serial").Serial(
        path, data_baud(radar_baud), timeout=0.1, exclusive=True
    ) as port:
        stream = RadarStream()
        while True:
            chunk = port.read(min(16384, port.in_waiting or 1))
            if not chunk:
                raise TimeoutError("no radar heartbeat")
            frames = stream.feed(chunk)
            if stream.gaps or stream.rejected:
                raise ValueError("lost radar continuity")
            yield from frames


def radar_service(
    *,
    withdraw: Callable[[], None],
    stopped: Callable[[], bool],
    path: str | None = None,
    source: str | None = None,
    bind: str = "127.0.0.1",
    port: int = 4098,
    udp: bool = False,
    radar_baud: int = DATA_BAUD,
) -> Iterator[RadarFrame]:
    import socket

    from pod.bench.radar import ethernet_frames

    if bool(path) == bool(source):
        raise ValueError("select one transport")

    if path:
        data_baud(radar_baud)  # reject unsupported configuration before reconnect

    def connect() -> Iterator[RadarFrame]:
        if path:
            yield from uart_frames(path, radar_baud=radar_baud)
            return
        with socket.socket(type=socket.SOCK_DGRAM if udp else socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((bind, port))
            if not udp:
                sock.listen(1)
            yield from ethernet_frames(sock, str(source), None, udp=udp)

    yield from reconnect(connect, withdraw, stopped)
