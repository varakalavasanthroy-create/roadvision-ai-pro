"""Wall-paced 40 Hz radar and 25 Hz ICD-07 deadlines under concurrent scripted vision."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event
from time import perf_counter_ns, sleep
from typing import Any

import numpy as np

from pod.bench.companion import Companion
from pod.bench.edge import YOLO, Tensor
from pod.bench.loop import latency_stats, mock_head, scenario
from pod.bench.recovery import LatestFrames
from pod.bench.runtime import Capture, PodRuntime
from pod.bench.sil import Loopback
from pod.time_sync import TimeSync
from protocol.hazard_packet import State
from protocol.link_transport import HEARTBEAT_US, Session


async def loaded_packets(count: int = 250) -> dict[str, Any]:
    """Measure every authenticated write. Report timer wakeup separately from wire processing."""
    if count < 1:
        raise ValueError("positive repeat count required")
    fusion, scenes = scenario()
    timers = TimeSync()
    for clock in timers.clocks.values():
        clock.edge(0, 0)
        clock.edge(1000000, 1000000)
    stalls = 0
    calls = 0

    def slow_engine(x: Tensor) -> list[Tensor]:
        nonlocal calls, stalls
        calls += 1
        # Exercise an accelerator stall beyond an entire heartbeat, in
        # addition to the real 640-square normalization and decoding work.
        if calls % 30 == 1:
            stalls += 1
            sleep(0.060)
        return mock_head(x)

    pod = PodRuntime(timers, fusion, YOLO, slow_engine, Session(42))
    peer = Companion(pod.session, lambda image: None)
    link = Loopback(peer, 0)
    frames = LatestFrames(1)
    stop = Event()
    times: list[int] = []
    wake: list[int] = []
    extra: list[int] = []
    valid = visible = 0
    start = perf_counter_ns()
    epoch = 1100000

    def local() -> int:
        return epoch + (perf_counter_ns() - start) // 1000

    def vision() -> int:
        # Continuous native preprocessing and 640-square inference fixture.
        # Offer pairs faster than the worker can drain them to exercise eviction.
        done = 0
        while not stop.is_set():
            began = perf_counter_ns()
            for _ in range(2):
                pixels = np.full((640, 640, 3), 255, np.uint8)
                frames.offer(local(), pixels)
            try:
                pod.infer_latest(frames, local)
            except TimeoutError:
                continue
            done += 1
            # Cap the camera producer at 60 Hz instead of spinning without limit.
            stop.wait(max(0, 1 / 60 - (perf_counter_ns() - began) / 1e9))
        return done

    sample = scenes[0]
    with ThreadPoolExecutor(max_workers=1) as pool:
        task = pool.submit(vision)
        try:
            radar_at = epoch
            # Offset the two streams to avoid simultaneous timers.
            beat_at = epoch + 2000
            index = 0
            while len(times) < count:
                at = min(radar_at, beat_at)
                due = start + (at - epoch) * 1000
                remaining = due - perf_counter_ns()
                # Sleep outside the final millisecond, then use the high-resolution
                # counter so the last scheduler quantum does not set the deadline.
                if remaining > 1_000_000:
                    sleep((remaining - 1_000_000) / 1e9)
                while perf_counter_ns() < due:
                    pass
                link.now = at

                def clock_us(t: int = at) -> int:
                    return t

                if at == radar_at:
                    radar_at += fusion.tracker.period_us
                    if at % 1000000 == 0:
                        for clock in timers.clocks.values():
                            clock.edge(at, at)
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
                    await pod.cycle(raw, clock_us, link)
                    if pod.link_ns is not None:
                        extra.append(pod.link_ns)
                    continue
                beat_at += HEARTBEAT_US
                await pod.heartbeat(clock_us, link)
                wake.append(perf_counter_ns() - due)
                if (
                    pod.link_ns is None
                    or peer.receiver.packet is None
                    or peer.receiver.packet.tx_us != at
                ):
                    raise RuntimeError("lost periodic write")
                times.append(pod.link_ns)
                valid += int(peer.receiver.packet.state == State.NOMINAL_FUSION)
                visible += int(peer.visible)
        finally:
            stop.set()
    frames.clear()
    return dict(
        **latency_stats(times),
        inferences=task.result(),
        dropped=frames.dropped,
        inference_stalls=stalls,
        radar_ticks=index,
        nominal=valid,
        visible=visible,
        event_writes=len(extra),
        event_max_ms=max(extra, default=0) / 1e6,
        timer_to_sink_max_ms=max(wake) / 1e6,
        timer_over_10ms=sum(ns > 10_000_000 for ns in wake),
        timer=latency_stats(wake),
    )
