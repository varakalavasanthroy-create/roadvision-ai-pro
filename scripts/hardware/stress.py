"""SIL-only monsoon replay with noisy RGB, scripted head, TI OOB bytes and a paired peer."""

import asyncio
import json
import struct
import subprocess
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from time import perf_counter_ns
from typing import Any

import numpy as np

from ml.training.synthetic import ROOT
from pod.bench import loop
from pod.bench.companion import BLANK, PX_PER_DEG, Companion
from pod.bench.edge import YOLO, Rgb, Tensor
from pod.bench.recovery import LatestFrames, extrinsics
from pod.bench.runtime import Capture, PodRuntime
from pod.bench.sil import Loopback
from pod.bench.streams import HEADER, MAGIC, RadarStream
from pod.time_sync import TimeSync
from protocol.link_transport import Session
from simulation.virtual_loop.run_virtual_glasses_e2e import verify_stroke
from validation.hil.hil_replay_harness import bridge


def rain_scene(seed: int) -> Rgb:
    rng = np.random.default_rng(seed)
    im = rng.integers(20, 70, (640, 640, 3), dtype=np.uint8)
    for x in rng.integers(0, 600, 100):
        y = int(rng.integers(0, 600))
        im[y : y + 32, x : x + 2] += 70
    im[280:370, 480:520] = 255
    return im


def head(x: Tensor) -> list[Tensor]:
    if x.shape != (1, 3, 640, 640) or x[0, 0, 300, 505] != 1:
        raise ValueError("missing glare")
    out = np.zeros((1, 8400, 11), np.float32)
    for i, (cx, label) in enumerate(((320, 2), (286, 1), (354, 3), (385, 4), (500, 2))):
        out[0, i, :5] = [cx, 320, 22, 60, 1]
        out[0, i, 5 + label] = 0.99
    return [out]


def wire(i: int, at: int, empty: bool) -> bytes:
    delta = (i % 12) * 0.25
    points = [] if empty else [(0, 19.5 - delta), (-1, 15.5 - delta), (1, 15.5 - delta)]
    data = b"".join(struct.pack("<4f", x, y, 0, -10) for x, y in points)
    side = struct.pack("<hh", 230, 80) * len(points)
    tlvs = struct.pack("<II", 1, len(data)) + data + struct.pack("<II", 7, len(side)) + side
    n = ((HEADER.size + len(tlvs) + 31) // 32) * 32
    return (HEADER.pack(MAGIC, 0x04070201, n, 0xA2944, i, at, len(points), 2, 0) + tlvs).ljust(
        n, b"\0"
    )


async def run(n: int = 1024) -> dict[str, Any]:
    fusion, scenes = loop.scenario()
    calibration = ROOT / "config/extrinsics_arch_c.yaml"
    fusion.calibration = extrinsics(
        calibration, "SIL", sha256(calibration.read_bytes()).hexdigest(), simulation=True
    )
    timers = TimeSync()
    for c in timers.clocks.values():
        c.edge(0, 0)
        c.edge(1000000, 1000000)
    session = Session(42)
    pod = PodRuntime(timers, fusion, YOLO, head, session)
    display = [BLANK]
    peer = Companion(session, lambda data: display.__setitem__(0, data))
    radar = RadarStream()
    queue = LatestFrames(2)
    scenes_rgb = [rain_scene(i) for i in range(5)]
    counts: Counter[str] = Counter()
    labels: Counter[str] = Counter()
    trace: list[str] = []
    timings = []
    link_us = []
    accepted_us = []
    first = None
    start = 1100000
    # Arrival supplied on the simulated peer clock. Host-only cycle timing below includes inference.
    for i in range(n):
        at = start + 25000 * i
        now = at + 500
        phase = i % 80
        if not at % 1000000:
            for c in timers.clocks.values():
                c.edge(at, at)
        empty = 62 <= phase < 69
        payload = wire(i, at, empty)
        if i % 17 == 7:
            radar.feed(HEADER.pack(MAGIC, 1, 64000, 0xA2944, i, at, 2, 2, 0) + b"partial")
        frames = radar.feed(payload[:13]) + radar.feed(payload[13:])
        if len(frames) != 1 or frames[0].frame_id != i:
            raise ValueError("TLV resynchronization")
        hot = {n - 3: 41.5, n - 2: 42.3, n - 1: 43.0}.get(i, 36.0 + (i % 3) / 16)
        z = 8 if phase in (13, 22) else 1
        motion = replace(scenes[0].imu[0], edge_us=at - 200, accel_mps2=(0.0, 0.0, 9.80665 * z))
        failed = 10 <= phase <= 13 or 20 <= phase <= 23
        wet = 20 <= phase <= 24
        glitch = 44 <= phase <= 51
        fix = scenes[0].fix if not i % 4 and not glitch else None
        if i % 19 == 9:
            queue.offer(at - 12000, scenes_rgb[1].copy())
        if phase != 56:
            queue.offer(at - 800, scenes_rgb[i % 5].copy())
        event = Capture(
            frames[0],
            at,
            scenes_rgb[0],
            0,
            (None if failed else motion, motion),
            fix,
            at - 5000,
            51000.0 + i % 100,
            (23, 20.5 if wet else 23),
            "monsoon",
            temperatures=(hot, hot - 1),
        )

        def inputs(exposure: int, rgb: Rgb, current: Capture = event) -> Capture:
            return replace(current, rgb=rgb, exposure_us=exposure)

        def clock(t: int = now) -> int:
            return t

        arrival = now + 2000 + (i * 179) % 6001
        before = peer.receiver.packet
        started = perf_counter_ns()
        hazards = await pod.latest(queue, inputs, clock, Loopback(peer, arrival))
        timings.append((perf_counter_ns() - started) / 1e6)
        packet = peer.receiver.packet
        if packet is not None and packet is not before:
            accepted_us.append(arrival - packet.tx_us)
            if pod.link_ns is None:
                raise ValueError("unmeasured delivery")
            link_us.append(pod.link_ns / 1000)
        if packet is None:
            raise ValueError("no initial session packet")
        # The C bridge accepts the same checked 64 bytes, with no RX event on coalesced ticks.
        flags = 16 | (64 if i == 2 else 0)
        trace.append(
            f"{arrival} {42 if packet is not before else 0} 3 {flags} 1 1 0 36 {hot} {hot - 1} {event.lux} {packet.encode().hex()}"
        )
        peer.tick(arrival)
        counts["glare_only_frames"] += int(empty)
        counts["unconfirmed"] += int(
            (empty and bool(hazards or peer.visible))
            or any(abs(h.lateral_offset_m) > 1.5 for h in hazards)
        )
        counts["failover"] += int(any("imu_1_fault" in h.source_flags for h in hazards))
        counts["holdover"] += int(any("gnss_holdover" in h.source_flags for h in hazards))
        counts["shock"] += int(phase in (13, 22) and pod.health.impulse)
        counts["wet"] += int(fusion.wet.wet)
        counts["denied"] += int(glitch and pod.navigation == "DENIED")
        if (
            wet
            or fusion.wet.wet
            or phase == 56
            or (glitch and pod.navigation == "DENIED")
            or i >= n - 3
        ) and display[0] != BLANK:
            raise ValueError(f"unsafe HUD {i} {packet} {pod.navigation}")
        if hazards and first is None:
            first = at - start
        labels.update(h.label for h in hazards)
        if display[0] != BLANK:
            counts["visible"] += 1
            y, x = np.nonzero(
                np.unpackbits(np.frombuffer(display[0], dtype=np.uint8)).reshape(480, 640)
            )
            counts["foveal"] += int(
                np.count_nonzero((x - 320) ** 2 + (y - 240) ** 2 <= (5 * PX_PER_DEG) ** 2)
            )
    result = subprocess.run(
        [str(bridge()), "--hud"],
        input="\n".join(trace) + "\n",
        text=True,
        capture_output=True,
        check=True,
        timeout=15,
    )
    ticks = [line.split() for line in result.stdout.splitlines()]
    if (
        len(ticks) != n
        or sum(int(t[6]) for t in ticks) != len(accepted_us)
        or [t[4] for t in ticks[-3:]] != ["1", "1", "2"]
        or any(t[5] != "0" for t in ticks[-2:])
    ):
        raise ValueError("C receiver or thermal state drift")
    for tick in ticks:
        for j in range(10, len(tick), 4):
            verify_stroke(*map(float, tick[j : j + 4]))
            counts["checked_strokes"] += 1
    return dict(
        status="PHYSICAL_GATE_OPEN",
        source="SIL noisy RGB + scripted YOLOX output; no real images",
        frames=n,
        counts=counts,
        labels=labels,
        packets=len(accepted_us),
        resynced=radar.rejected,
        dropped_camera=queue.dropped,
        first_confirmation_us=first,
        modeled_packet_p95_us=float(np.percentile(accepted_us, 95)),
        modeled_packet_max_us=max(accepted_us),
        host_packet_p95_us=float(np.percentile(link_us, 95)),
        host_packet_max_us=max(link_us),
        host_cycle_p95_ms=float(np.percentile(timings, 95)),
        host_cycle_max_ms=max(timings),
        thermal=pod.thermal.state,
        c_ticks=len(ticks),
        modeled_c_watchdog_us=int(ticks[2][9]),
    )


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), indent=2))
