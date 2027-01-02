"""Optional bench sender process. All inference and image decoding run in a spawned child."""

import os
import sys
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from time import perf_counter_ns, sleep

from pod.bench.fusion import Fusion, Snapshot
from pod.bench.scheduling import bench_writer
from pod.bench.vision_worker import VisionWorker
from protocol.hazard_packet import HazardPacket, State
from protocol.link_transport import HEARTBEAT_US, fifo_priority


@contextmanager
def bench_window(*, realtime: bool = False) -> Iterator[int]:
    """Reserve a writer CPU apart from the spawned worker during bounded replay."""
    with bench_writer():
        previous = None
        guard = 2_000_000
        if sys.platform == "linux":
            try:
                cpus = os.sched_getaffinity(0)
                if len(cpus) > 1:
                    from pod.bench.loaded import reserve_writer

                    _, probe = reserve_writer(cpus, max(cpus))
                    guard = probe
                    previous = cpus
            except OSError:
                pass
        try:
            with fifo_priority(realtime):
                yield guard // 1000
        finally:
            if sys.platform == "linux" and previous is not None:
                os.sched_setaffinity(0, previous)


def deadlines(count: int) -> Iterator[tuple[int, bool, bool]]:
    """Absolute deadlines in microseconds. Radar precedes simultaneous TX."""
    sensor = packet = 0
    while packet < count * HEARTBEAT_US:
        due = min(sensor, packet)
        yield due, due == sensor, due == packet
        if sensor == due:
            sensor += 25_000
        if packet == due:
            packet += HEARTBEAT_US
    while sensor < count * HEARTBEAT_US:
        yield sensor, True, False
        sensor += 25_000


@dataclass
class SafetyRuntime:
    fusion: Fusion
    worker: VisionWorker
    latest: HazardPacket | None = None
    last_observed: int = -1
    sequence: int = 0
    fresh: int = 0
    stale: int = 0
    invalid: int = 0
    wake_ns: list[int] = field(default_factory=list)
    cpu: int | None = None
    guard_us: int = 0
    fifo: bool = False

    def withdraw(self, now: int) -> HazardPacket:
        return HazardPacket(
            self.sequence,
            now,
            State.CRITICAL_FAULT,
            session_id=self.fusion.session_id,
            observed_us=now,
        )

    def radar_tick(self, s: Snapshot, now: int) -> HazardPacket:
        """A stale result is discarded. Radar can request reacquisition but cannot invent a class."""
        self.latest = None
        try:
            p = (
                self.worker.borrow_prediction()
                if isinstance(self.worker, VisionWorker)
                else self.worker.poll()
            )
            if p is not None and p.fresh(s.at_us, now, self.fusion.last_image):
                self.fresh += 1
                snap = replace(s, image_us=p.exposure_us, objects=p.objects, vision_available=True)
            else:
                self.stale += int(p is not None)
                snap = replace(s, image_us=0, objects=(), vision_available=False)
            packet, _ = self.fusion.step(snap, now)
            if not snap.vision_available and packet.state == State.RADAR_BLOCKED:
                packet = replace(packet, state=State.CRITICAL_FAULT, threats=())
            self.latest = packet
        except (ValueError, RuntimeError, OSError, KeyError, IndexError):
            self.invalid += 1
            self.fusion.tracker.tracks.clear()
            self.latest = self.withdraw(now)
        return self.latest

    def packet_tick(self, now: int) -> HazardPacket:
        self.sequence += 1
        p = self.latest
        if (
            p is None
            or not 0 <= now - p.tx_us <= 25000
            or not 0 <= now - p.observed_us <= 35000
            or p.observed_us <= self.last_observed
            # ICD-07 rounds age up to milliseconds. A newer source timestamp
            # can still decode behind the previous observation after catch-up.
            or now - ((now - p.observed_us + 999) // 1000) * 1000 < self.last_observed
        ):
            self.last_observed = now
            return self.withdraw(now)
        self.last_observed = p.observed_us
        return replace(p, seq=self.sequence, tx_us=now)


async def run_safety(
    runtime: SafetyRuntime,
    count: int,
    acquire: Callable[[int, int], Snapshot],
    send: Callable[[HazardPacket, int], Awaitable[None]],
    camera: Callable[[int, int], None],
    *,
    camera_hz: int = 40,
    realtime: bool = False,
) -> None:
    """Pace capture independently of the 25 Hz transmitter.

    Offer the next real exposure after the current poll and any due write.
    At 40 Hz this allows three successive radar ticks to get distinct images.
    Historical 25 Hz sources must opt into their native cadence. Never duplicate
    a frame to fill a missing observation or rebase the schedule after a stall.
    """
    if camera_hz not in (25, 40) or count <= 0:
        raise ValueError("expected a positive packet count and a 25 or 40 Hz source")
    camera_period = 25_000 if camera_hz == 40 else HEARTBEAT_US
    with bench_window(realtime=realtime) as guard:
        runtime.guard_us = guard
        runtime.wake_ns = [0] * count
        if sys.platform == "linux":
            try:
                runtime.fifo = os.sched_getscheduler(0) == os.SCHED_FIFO
                cpus = os.sched_getaffinity(0)
                if len(cpus) == 1:
                    runtime.cpu = next(iter(cpus))
            except OSError:
                pass
        start = perf_counter_ns() // 1000
        for offset, radar, packet in deadlines(count):
            due = start + offset
            while (left := due - perf_counter_ns() // 1000) > 0:
                if left > guard:
                    sleep((left - guard) / 1e6)
            if packet:
                runtime.wake_ns[offset // HEARTBEAT_US] = perf_counter_ns() - due * 1000
            if radar:
                sample = acquire(offset // 25000, due)
                runtime.radar_tick(sample, perf_counter_ns() // 1000)
            if packet:
                await send(runtime.packet_tick(perf_counter_ns() // 1000), due)
            if (camera_hz == 40 and radar) or (camera_hz == 25 and packet):
                camera(offset // camera_period, due)
