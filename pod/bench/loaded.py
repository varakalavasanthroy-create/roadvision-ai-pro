"""Wall-paced radar and 25 Hz ICD-07 deadlines with isolated, stalled vision."""

import multiprocessing as mp
import os
import sys
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from time import perf_counter_ns, sleep
from typing import Any

import numpy as np

from pod.bench.companion import Companion
from pod.bench.edge import YOLO, Tensor
from pod.bench.loop import latency_stats, mock_head, scenario
from pod.bench.mailbox import Mailbox
from pod.bench.recovery import LatestFrames
from pod.bench.runtime import Capture, PodRuntime
from pod.bench.sil import Loopback
from pod.time_sync import TimeSync
from protocol.hazard_packet import State
from protocol.link_transport import HEARTBEAT_US, WATCHDOG_US, PacketBuffer, Session, fifo_priority

EPOCH = 1_100_000


def _cpu_ticks(platform: str = sys.platform) -> dict[int, tuple[int, int]]:
    """Linux scheduler diagnostics. No reads on the timed packet path."""
    if platform != "linux":
        return {}
    try:
        rows = {}
        for line in Path("/proc/stat").read_text(encoding="ascii").splitlines():
            name, *fields = line.split()
            if name.startswith("cpu") and name[3:].isdigit():
                # user, nice, system, idle, iowait, irq, softirq, stolen
                ticks = list(map(int, fields[:8]))
                rows[int(name[3:])] = sum(ticks) - ticks[3], ticks[7]
        return rows
    except (OSError, ValueError, IndexError):
        return {}


def _writer_cpu(
    cpus: set[int], before: dict[int, tuple[int, int]], after: dict[int, tuple[int, int]]
) -> int:
    """Leave the vision core alone. Prefer spare capacity over a fixed vCPU."""
    candidates = cpus - {min(cpus)}
    online = candidates & before.keys() & after.keys()
    if not online:
        return max(cpus)
    return min(
        online,
        key=lambda i: (after[i][0] - before[i][0], after[i][1] - before[i][1], -i),
    )


def _wake_guard_ns(probes: list[int]) -> int:
    """Bound busy waiting on a shared vCPU. Never move the absolute deadline."""
    # A single deschedule cannot be recovered by spinning for milliseconds on
    # every subsequent radar and heartbeat tick. Use the local P95 sleep tail.
    tail = sorted(probes)[(95 * len(probes) - 1) // 100]
    return min(500_000, max(100_000, 2 * tail))


if sys.platform == "linux":

    def reserve_writer(cpus: set[int], preferred: int) -> tuple[int, int]:
        """Sample wake jitter across cores before either clock starts."""
        candidates = [preferred, *sorted(cpus - {min(cpus), preferred})[:3]]
        probes: dict[int, list[int]] = {cpu: [] for cpu in candidates}
        before = _cpu_ticks()
        probe_start = perf_counter_ns()
        try:
            # Interleave probes so a brief steal burst does not bias every
            # sample on a single core. Never share the camera's reserved CPU.
            for _ in range(16):
                for cpu in candidates:
                    os.sched_setaffinity(0, {cpu})
                    for _ in range(8):
                        due = perf_counter_ns() + 4_000_000
                        sleep(0.004)
                        probes[cpu].append(perf_counter_ns() - due)
            after = _cpu_ticks()

            # /proc/stat uses USER_HZ. Compare the expected stolen share
            # over one 40 ms heartbeat to the observed tail in nanoseconds.
            span = max(1, perf_counter_ns() - probe_start)
            tick_ns = 1_000_000_000 // os.sysconf("SC_CLK_TCK")

            def rank(cpu: int) -> tuple[int, int]:
                lost = after.get(cpu, (0, 0))[1] - before.get(cpu, (0, 0))[1]
                # Charge recent stolen time as well as the worst timer wake.
                penalty = max(0, lost) * tick_ns * (HEARTBEAT_US * 1000) // span
                return max(probes[cpu]) + penalty, max(probes[cpu])

            chosen = min(candidates, key=rank)
            os.sched_setaffinity(0, {chosen})
            return chosen, _wake_guard_ns(probes[chosen])
        except BaseException:
            os.sched_setaffinity(0, cpus)
            raise


class WallLink(Loopback):
    """Sample arrival at the receiver, including elapsed time during a writer stall."""

    def __init__(self, peer: Companion, start: int, timers: TimeSync):
        super().__init__(peer, EPOCH)
        self.start = start
        self.timers = timers
        self.pulses = 0
        self.next_pps = (EPOCH // 1_000_000 + 1) * 1_000_000
        self.max_gap_us = 0
        self.expirations = 0

    def clock(self) -> int:
        now = EPOCH + (perf_counter_ns() - self.start) // 1000
        # Independent simulated PPS edges. Deliver before any clock use even
        # when the writer wakes late across the boundary. Never rebase a write.
        while now >= self.next_pps:
            for clock in self.timers.clocks.values():
                clock.edge(self.next_pps, self.next_pps)
            self.pulses += 1
            self.next_pps += 1_000_000
        return now

    def write_buffer(self, buffer: PacketBuffer) -> None:
        self.now = self.clock()
        if self.peer.receiver.packet is not None:
            self.max_gap_us = max(self.max_gap_us, self.now - self.peer.receiver.packet.observed_us)
            if self.peer.receiver.stale(self.now):
                self.expirations += 1
                self.peer.tick(self.now)
        super().write_buffer(buffer)


def _vision(mailbox: Mailbox, ready: Any, go: Any, stop: Any, start: Any, counts: Any) -> None:
    """Spawn with a separate interpreter and no writer credentials."""
    if sys.platform == "linux":
        try:
            os.nice(5)
            cpus = os.sched_getaffinity(0)
            if len(cpus) > 1:
                os.sched_setaffinity(0, {min(cpus)})
        except OSError:
            pass
    frames = LatestFrames(1)

    def local() -> int:
        return EPOCH + (perf_counter_ns() - int(start.value)) // 1000

    def slow_engine(x: Tensor) -> list[Tensor]:
        counts[0] += 1
        if counts[0] % 30 == 1:
            counts[1] += 1
            sleep(0.060)
        return mock_head(x)

    pod = PodRuntime(TimeSync(), scenario()[0], YOLO, slow_engine, Session())
    # One synchronous consumer releases both captures before the next pair.
    # Fault in private pages before the start signal, keeping every timed copy.
    captures = [np.full((640, 640, 3), 255, np.uint8) for _ in range(2)]
    scratch = np.empty((1, 3, 640, 640), np.float32)
    scratch.fill(0)
    ready.set()
    if not go.wait(30):
        raise TimeoutError("writer startup")
    while not stop.is_set():
        began = perf_counter_ns()
        for pixels in captures:
            pixels.fill(255)
            frames.offer(local(), pixels)
        try:
            pod.infer_latest(frames, local, scratch=scratch)
        except TimeoutError:
            continue
        mailbox.offer(pod.vision.pop())
        counts[2] += 1
        counts[3] = frames.dropped
        delay = max(0, 1 / 60 - (perf_counter_ns() - began) / 1e9)
        if sys.platform == "win32":
            # Event.wait can round a camera period to two Windows timer ticks.
            # Use Python's high-resolution sleep and check stop at the loop head.
            sleep(delay)
        else:
            stop.wait(delay)
    frames.clear()


async def loaded_packets(count: int = 250, *, realtime: bool = False) -> dict[str, Any]:
    """Keep every due time, including scheduler lateness. Do not rebase the timer."""
    from pod.bench.scheduling import bench_writer

    with bench_writer():
        return await _loaded_packets(count, realtime)


async def _loaded_packets(count: int, realtime: bool) -> dict[str, Any]:
    if count < 1:
        raise ValueError("positive repeat count required")
    fusion, scenes = scenario()
    timers = TimeSync()
    for clock in timers.clocks.values():
        clock.edge(0, 0)
        clock.edge(1000000, 1000000)
    pod = PodRuntime(timers, fusion, YOLO, mock_head, Session(42))
    peer = Companion(pod.session, lambda image: None)
    ctx = mp.get_context("spawn")
    mailbox = Mailbox()
    ready, go, stop = ctx.Event(), ctx.Event(), ctx.Event()
    start = ctx.RawValue("q", 0)
    counts = ctx.RawArray("q", 4)
    worker = ctx.Process(
        target=_vision, args=(mailbox, ready, go, stop, start, counts), daemon=True
    )
    times: list[int] = []
    wake: list[int] = []
    extra: list[int] = []
    late: list[int] = []
    cpu: list[int] = []
    valid = visible = index = 0
    sample = scenes[0]
    radar_at = EPOCH
    beat_at = EPOCH + 2000
    before = _cpu_ticks()
    writer_cpu: int | None = None
    guard_ns = 2_000_000
    scheduling = ExitStack()
    worker.start()
    original: set[int] | None = None
    try:
        if not ready.wait(30):
            raise TimeoutError("vision startup")
        active = _cpu_ticks()
        if sys.platform == "linux":
            try:
                cpus = os.sched_getaffinity(0)
                if len(cpus) > 1:
                    writer_cpu, guard_ns = reserve_writer(cpus, _writer_cpu(cpus, before, active))
                    active = _cpu_ticks()
                    original = cpus
            except OSError:
                pass
        fifo = scheduling.enter_context(fifo_priority(realtime))
        start.value = perf_counter_ns()
        link = WallLink(peer, start.value, timers)
        go.set()
        while len(times) < count:
            at = min(radar_at, beat_at)
            due = start.value + (at - EPOCH) * 1000
            # Absolute deadlines. Only the writer occupies the final scheduling quantum.
            remaining = due - perf_counter_ns()
            if remaining > guard_ns:
                sleep((remaining - guard_ns) / 1e9)
            while perf_counter_ns() < due:
                pass
            if at == radar_at:
                radar_at += fusion.tracker.period_us
                ready_frame = mailbox.take()
                if ready_frame is not None:
                    pod.vision.append(ready_frame)
                raw = Capture(
                    replace(sample.radar, frame_id=index),
                    at,
                    None,
                    0,
                    (replace(sample.imu[0], edge_us=at), replace(sample.imu[1], edge_us=at)),
                    sample.fix,
                    at,
                    1000,
                    sample.reference,
                    sample.profile,
                    temperatures=(36 + index % 2 / 16, 35 + index % 2 / 16),
                )
                index += 1
                await pod.cycle(raw, link.clock, link)
                if pod.link_ns is not None:
                    extra.append(pod.link_ns)
                continue
            late.append(perf_counter_ns() - due)
            beat_at += HEARTBEAT_US
            await pod.heartbeat(link.clock, link, due_us=at)
            wake.append(perf_counter_ns() - due)
            packet = peer.receiver.packet
            if (
                pod.link_ns is None
                or packet is None
                or packet.seq != fusion.seq
                or packet.tx_us < at
            ):
                raise RuntimeError("lost periodic write")
            assert pod.link_cpu_ns is not None
            cpu.append(pod.link_cpu_ns)
            times.append(pod.link_ns)
            valid += int(packet.state == State.NOMINAL_FUSION)
            visible += int(peer.visible)
    finally:
        try:
            scheduling.close()
            finished = _cpu_ticks()
            if sys.platform == "linux" and original is not None:
                os.sched_setaffinity(0, original)
        finally:
            stop.set()
            worker.join(3)
            if worker.is_alive():
                worker.terminate()
                worker.join()
    if worker.exitcode != 0:
        raise RuntimeError("vision worker failed")
    return dict(
        **latency_stats(times),
        inferences=counts[2],
        dropped=counts[3],
        inference_stalls=counts[1],
        radar_ticks=index,
        pps_edges=link.pulses,
        nominal=valid,
        visible=visible,
        event_writes=len(extra),
        event_max_ms=max(extra, default=0) / 1e6,
        timer_to_sink_max_ms=max(wake) / 1e6,
        timer_over_10ms=sum(ns > 10_000_000 for ns in wake),
        timer=latency_stats(wake),
        wake_lateness=latency_stats(late),
        writer_cpu=latency_stats(cpu),
        writer_cpu_id=writer_cpu,
        fifo=fifo,
        scheduling_guard_us=guard_ns / 1000,
        writer_vcpu_steal_ticks=(
            finished[writer_cpu][1] - active[writer_cpu][1]
            if writer_cpu is not None and writer_cpu in finished and writer_cpu in active
            else None
        ),
        watchdog_us=WATCHDOG_US,
        watchdog_expirations=link.expirations,
        max_observation_age_ms=link.max_gap_us / 1000,
    )
