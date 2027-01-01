"""Closed loop through the Python companion and host-compiled C supervisor."""

import struct
import subprocess
from time import perf_counter_ns
from typing import Any

import numpy as np

from pod.bench.companion import BLANK, PX_PER_DEG, Companion, send
from pod.bench.edge import YOLO, Tensor, detect
from pod.bench.fusion import Fusion, Snapshot
from pod.bench.rl_policy import Proposal
from pod.bench.sensors import Icm42688, contact_c, light_lux, lighting, start_light
from pod.bench.sil import I2cFixture, Loopback, SpiFixture, nav_bytes
from pod.bench.streams import HEADER, MAGIC, Landmark, Navigation, RadarStream
from pod.fusion_kalman import Calibration
from pod.mount import Mount
from protocol.link_transport import PacketBuffer, Session, SimulatedLink
from validation.hil.hil_replay_harness import bridge


def mock_head(x: Tensor) -> list[Tensor]:
    if x.shape != (1, 3, 640, 640) or x.max() != 1:
        raise ValueError("expected glare fixture")
    out = np.zeros((1, 8400, 11), np.float32)
    for i, (cx, label) in enumerate(((320, 2), (368, 4), (500, 2))):
        out[0, i, :5] = [cx, 320, 32, 52, 1]
        out[0, i, 5 + label] = 0.99
    return [out]


def scenario() -> tuple[Fusion, list[Snapshot]]:
    mount = Mount()
    generation = mount.attach("SUV", "painted_metal", keyed=True, retained=True)
    mount.verify(generation, 0, 0, certain=True)
    fusion = Fusion(
        Calibration(np.eye(3), np.zeros(3), np.array([[480.0, 0, 320], [0, 480, 320], [0, 0, 1]])),
        mount,
        42,
    )
    radar = RadarStream()
    nav = Navigation((Landmark(0, 0, "pothole"),))
    bus = I2cFixture()
    start_light(bus)
    spi = SpiFixture(), SpiFixture()
    imus = Icm42688(spi[0]), Icm42688(spi[1])
    for imu in imus:
        imu.configure()
    bus.words[0x10, 4] = [50, 0]
    previous = light_lux(bus)
    snapshots = []
    for i in range(5):
        at = 100000 + i * 25000
        # Two tracked radar objects. The third visual box is an uncorroborated glare artifact.
        points = struct.pack("<8f", 0, 20 - i * 0.25, 0, -10, 1, 10 - i * 0.25, 0, -10)
        body = (
            struct.pack("<II", 1, len(points))
            + points
            + struct.pack("<II4h", 7, 8, 200, 80, 200, 90)
        )
        wire = HEADER.pack(MAGIC, 0x04070201, 96, 0xA2944, i, at, 2, 2, 0) + body
        radar.feed(wire[:7])
        (frame,) = radar.feed(wire[7:])
        bus.words[0x10, 4] = [0, 16]
        for fixture in spi:
            struct.pack_into(">h", fixture.regs, 0x23, 16000 if i == 2 else 8192)
        rgb = np.full((640, 640, 3), 185, np.uint8)
        rgb[:100, 400:] = 255
        objects = tuple(detect(rgb, YOLO, mock_head))
        snapshots.append(
            Snapshot(
                at,
                frame,
                at - 1000,
                objects,
                (imus[0].sample(at - 250), imus[1].sample(at - 100)),
                95000 + (i // 4) * 100000,  # 10 Hz speed fix, 40 Hz radar
                nav.feed(nav_bytes())[0],
                lighting(light_lux(bus), previous),
                "fog",
                (20, 18 if i == 4 else 20),
            )
        )
    return fusion, snapshots


async def closed_loop(
    ble_delay_us: int = 6000, *, policy: Proposal | None = None
) -> dict[str, Any]:
    fusion, frames = scenario()
    fusion.policy = policy
    session = Session(42)
    link = SimulatedLink(session=session, ble_delay_us=ble_delay_us)
    slot = PacketBuffer()
    arrivals: list[int] = []
    accepted = []
    images: list[bytes] = []
    peer = Companion(session, images.append)
    bus = I2cFixture()
    rows = []
    hazards = []
    durations = []
    foveal = lit = 0
    for i, frame in enumerate(frames):
        tx = frame.at_us + 500
        packet, verified = fusion.step(frame, tx)
        delivery = link.transmit(packet, wifi=False, ble_only=True, framing_bytes=7)
        now = tx + ble_delay_us
        accepted.append(delivery is not None)
        if delivery:
            arrivals.append(delivery.at_us - packet.tx_us)
            started = perf_counter_ns()
            await send(Loopback(peer, delivery.at_us), session, packet, slot)
            durations.append((perf_counter_ns() - started) / 1000)
        else:
            peer.tick(now)
        y, x = np.nonzero(
            np.unpackbits(np.frombuffer(images[-1], dtype=np.uint8)).reshape(480, 640)
        )
        foveal += int(np.count_nonzero((x - 320) ** 2 + (y - 240) ** 2 <= (5 * PX_PER_DEG) ** 2))
        if i < 2 and len(x):
            raise ValueError("premature D1 hazard")
        if i == 2:
            hazards = [h.record() for h in verified]
            lit = len(x)
        # Replay exactly the authenticated ICD bytes with separate simulated contact inputs.
        bus.words[0x48, 0] = [43 if i >= 3 else 38, 0]
        temp = contact_c(bus, 0x48)
        rows.append(
            f"{now} {42 if delivery else 0} 3 {64 if i == 2 else 0} 1 1 0 36 {temp} {temp} 230 {packet.encode().hex()}"
        )
    result = subprocess.run(
        [str(bridge()), "--hud"],
        input="\n".join(rows) + "\n",
        text=True,
        capture_output=True,
        check=True,
        timeout=5,
    )
    ticks = [s.split() for s in result.stdout.splitlines()]
    cutoff = int(ticks[2][9])
    if (
        len(ticks) != 5
        or [t[6] == "1" for t in ticks] != accepted
        or not arrivals
        or max(arrivals) >= 10000
        or not accepted[2]
        or not accepted[-1]
        or not lit
        or foveal
        or not 0 < cutoff <= 8000
        or ticks[3][4:6] != ["2", "0"]
        or ticks[4][5] != "0"
        or images[-1] != BLANK
        or len(hazards) != 2
    ):
        raise ValueError("closed-loop safety check failed")
    return dict(
        status="PHYSICAL_GATE_OPEN",
        hazards=hazards,
        unconfirmed_glare_suppressed=len(hazards) == 2
        and {h["class"] for h in hazards} == {"pedestrian", "pothole"},
        light=frames[2].light,
        weather=frames[2].profile,
        confirmed_after_us=frames[2].at_us - frames[0].at_us,
        modeled_link_us=max(arrivals),
        sent=len(arrivals),
        host_encode_to_buffer_us=durations,
        lit_pixels=lit,
        foveal_pixels=foveal,
        modeled_watchdog_cutoff_us=cutoff,
        thermal_shutdown_latched=True,
        wet_withdrawal=True,
    )


async def repeat_packets(count: int = 1000, *, fifo: bool = False) -> dict[str, float | int]:
    """Time every encode through authenticated synchronous sink return, without sleeps."""
    from pod.bench.scheduling import bench_writer
    from protocol.hazard_packet import HazardPacket, Kind, State, Threat
    from protocol.link_transport import HEARTBEAT_US, fifo_priority

    if count < 1:
        raise ValueError("positive repeat count required")
    session = Session(42)
    peer = Companion(session, lambda image: None)
    transport = Loopback(peer, 0)
    slot = PacketBuffer()
    times = [0] * count
    threats = (Threat(Kind.FCW, 99, -500, 500, 1200, 3200),)
    with bench_writer(), fifo_priority(fifo) as scheduled:
        for index in range(count):
            at = (index + 1) * HEARTBEAT_US
            transport.now = at
            packet = HazardPacket(
                index,
                at,
                State.NOMINAL_FUSION,
                threats=threats,
                session_id=session.session_id,
                observed_us=at,
            )
            start = perf_counter_ns()
            await send(transport, session, packet, slot)
            times[index] = perf_counter_ns() - start
            if not peer.visible or peer.receiver.packet != packet:
                raise RuntimeError("missing or stale heartbeat")
    return dict(**latency_stats(times), fifo=scheduled)


def latency_stats(times: list[int]) -> dict[str, float | int]:
    from math import ceil

    count = len(times)
    times.sort()
    return dict(
        count=count,
        mean_ms=sum(times) / count / 1e6,
        p95_ms=times[ceil(0.95 * count) - 1] / 1e6,
        p99_ms=times[ceil(0.99 * count) - 1] / 1e6,
        max_ms=times[-1] / 1e6,
        over_10ms=sum(v > 10_000_000 for v in times),
    )


if __name__ == "__main__":
    import argparse
    import asyncio
    import json

    parser = argparse.ArgumentParser(description="Time 1,000 authenticated ICD-07 loopback writes")
    parser.add_argument("--fifo", action="store_true", help="Dedicated Linux bench thread only")
    print(json.dumps(asyncio.run(repeat_packets(fifo=parser.parse_args().fifo))))
