"""Wall-clock 40 Hz radar/camera and 25 Hz ICD-07 probe with a synthetic R34 head."""

import argparse
import asyncio
import hashlib
import json
import tempfile
import time
from dataclasses import replace
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np

from pod.bench.companion import Companion, send
from pod.bench.edge import NAMES, R34, SHAPES, SIDE, Rgb
from pod.bench.fusion import Snapshot
from pod.bench.loaded import _cpu_ticks
from pod.bench.loop import latency_stats, scenario
from pod.bench.process_loop import SafetyRuntime, run_safety
from pod.bench.sil import Loopback
from pod.bench.vision_worker import VisionWorker
from protocol.hazard_packet import HazardPacket
from protocol.link_transport import WATCHDOG_US, PacketBuffer, Session


def source(index: int) -> Rgb:
    if index % 30 == 1:
        time.sleep(0.060)
    return np.full((SIDE, SIDE, 3), 123, np.uint8)


def fixture(path: Path) -> None:
    onnx = import_module("onnx")
    h = onnx.helper
    f = onnx.TensorProto.FLOAT
    heads = [np.full(s, -12.0, np.float32) for s in SHAPES[R34]]
    heads[0][0, 0, 2] = 9.0
    heads[1][0, 0] = (0.5, 0.5, 0.05, 0.08)
    outputs = [
        h.make_tensor_value_info(n, f, s) for n, s in zip(NAMES[R34], SHAPES[R34], strict=True)
    ]
    graph = h.make_graph(
        [
            h.make_node("Constant", [], [n], value=onnx.numpy_helper.from_array(v))
            for n, v in zip(NAMES[R34], heads, strict=True)
        ],
        "sil",
        [h.make_tensor_value_info("pixels", f, [1, 3, SIDE, SIDE])],
        outputs,
    )
    onnx.save(h.make_model(graph, opset_imports=[h.make_opsetid("", 17)], ir_version=9), path)


class ArrivalLink(Loopback):
    """Check the watchdog at reception, including any stall during encoding."""

    expirations = 0

    def write_buffer(self, buffer: PacketBuffer) -> None:
        self.now = time.perf_counter_ns() // 1000
        if self.peer.receiver.packet is not None and self.peer.receiver.stale(self.now):
            self.expirations += 1
            self.peer.tick(self.now)
        super().write_buffer(buffer)


async def replay(worker: VisionWorker, count: int, realtime: bool) -> dict[str, Any]:
    fusion, frames = scenario()
    sample = frames[0]
    runtime = SafetyRuntime(fusion, worker)
    session = Session(42)
    peer = Companion(session, lambda b: None)
    link = ArrivalLink(peer, 0)
    slot = PacketBuffer()
    service = [0] * count
    scheduled = [0] * count
    ipc = [0] * (count * 2)
    accepted = visible = index = fresh = 0
    last_image = fusion.last_image
    clock = time.perf_counter_ns

    def radar(i: int, at: int) -> Snapshot:
        point = replace(sample.radar.points[0], forward_m=25.0 - (i % 64) * 0.25)
        return replace(
            sample,
            at_us=at,
            fix_us=at,
            radar=replace(sample.radar, frame_id=i + 1, points=(point,)),
            imu=tuple(replace(m, edge_us=at) for m in sample.imu),
        )

    def camera(i: int, due: int) -> None:
        nonlocal last_image, fresh
        if fusion.last_image > last_image:
            ipc[fresh] = worker.ipc_ns
            fresh += 1
            last_image = fusion.last_image
        worker.offer_reference(due, i)

    async def tx(packet: HazardPacket, due: int) -> None:
        nonlocal accepted, visible, index
        now = clock()
        await send(link, session, packet, slot)
        end = clock()
        service[index] = end - now
        scheduled[index] = end - due * 1000
        accepted += int(peer.accepted)
        visible += int(peer.visible)
        index += 1

    before = _cpu_ticks()
    await run_safety(runtime, count, radar, tx, camera, realtime=realtime)
    after = _cpu_ticks()
    latencies = sorted(ipc[:fresh])
    return dict(
        ipc_ms={f"p{p}": latencies[(p * fresh - 1) // 100] / 1e6 for p in (50, 95, 99)}
        if fresh
        else {},
        writer_cpu=runtime.cpu,
        fifo=runtime.fifo,
        guard_us=runtime.guard_us,
        steal_ticks=after[runtime.cpu][1] - before[runtime.cpu][1]
        if runtime.cpu is not None and runtime.cpu in before and runtime.cpu in after
        else None,
        wake=latency_stats(runtime.wake_ns),
        packets=index,
        accepted=accepted,
        visible=visible,
        fresh_vision_frames=fresh,
        invalid=runtime.invalid,
        service=latency_stats(service),
        timer=latency_stats(scheduled),
        watchdog_us=WATCHDOG_US,
        watchdog_expirations=link.expirations,
        passed=(
            index == accepted == count
            and fresh > 0
            and visible > 0
            and not runtime.invalid
            and not link.expirations
            and min(scheduled) >= 0
            and max(scheduled) < 10_000_000
            and max(service) < 10_000_000
        ),
    )


def measure(count: int = 250, *, realtime: bool = False) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "fixture.onnx"
        fixture(path)
        worker = VisionWorker(
            path, hashlib.sha256(path.read_bytes()).hexdigest(), R34, load_frame=source
        )
        try:
            worker.start()
            return asyncio.run(replay(worker, count, realtime))
        finally:
            worker.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--realtime", action="store_true", help="Request minimum Linux FIFO priority"
    )
    args = parser.parse_args()
    result = measure(realtime=args.realtime)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print("Process replay", json.dumps(result))
    raise SystemExit(int(not result["passed"]))
