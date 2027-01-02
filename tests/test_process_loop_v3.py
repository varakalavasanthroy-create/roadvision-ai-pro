"""Deadline and stale-image controls are independent of model runtime."""

import gc
from dataclasses import replace
from multiprocessing import get_context
from pathlib import Path
from typing import cast

import numpy as np
import pytest

from pod.bench.edge import R34, SIDE
from pod.bench.loop import scenario
from pod.bench.process_loop import SafetyRuntime, bench_window, deadlines
from pod.bench.shm_ring import Mailbox
from pod.bench.vision_worker import Prediction, VisionWorker
from protocol.hazard_packet import HazardPacket, State


def test_rounding_never_regresses_observation_after_sender_stall() -> None:
    fusion, _ = scenario()
    sender = SafetyRuntime(fusion, cast(VisionWorker, None))
    sender.last_observed = 100_250
    sender.latest = HazardPacket(
        1, 100_400, State.NOMINAL_FUSION, session_id=42, observed_us=100_300
    )
    p = sender.packet_tick(101_100)
    assert p.state == State.CRITICAL_FAULT and not p.threats
    assert p.observed_us == p.tx_us == 101_100


def test_bench_window_restores_collector_even_on_failure() -> None:
    before = gc.isenabled()
    with pytest.raises(RuntimeError, match="simulated abort"), bench_window():
        assert not gc.isenabled()
        with bench_window():
            assert not gc.isenabled()
        assert not gc.isenabled()
        raise RuntimeError("simulated abort")
    assert gc.isenabled() == before


def test_cadence_and_latest() -> None:
    times = list(deadlines(250))
    assert [n for n, r, _ in times if r] == list(range(0, 10_000_000, 25000))
    assert [n for n, _, p in times if p] == list(range(0, 10_000_000, 40000))
    with Mailbox(64) as slot:
        assert slot.offer(1, memoryview(b"discard"))
        assert slot.offer(2, memoryview(b"fresh"))
        i = slot.borrow()
        assert slot.overwrites == 1 and i >= 0
        assert slot.slots[i].header[2] == 2
        assert bytes(slot.slots[i].payload[:5]) == b"fresh"
        assert slot.borrow() == -1

    # Exercise the actual NumPy handoff without starting inference or loading a model.
    worker = VisionWorker(Path("unused"), "0" * 64, R34)
    try:
        rgb = np.zeros((SIDE, SIDE, 3), dtype=np.uint8)
        rgb[0, 0] = (7, 13, 29)
        rgb[-1, -1] = (17, 23, 31)
        expected = bytearray(rgb.tobytes())
        assert worker.offer(3, rgb)
        assert not rgb.any()
        index = worker.frames.borrow()
        assert index >= 0
        assert worker.frames.slots[index].header[2] == 3
        assert worker.frames.slots[index].payload == expected
        assert worker.frames.borrow() == -1
    finally:
        worker.close()


def test_stale_and_wet() -> None:
    fusion, frames = scenario()
    s = frames[0]

    class Stub:
        def poll(self) -> Prediction:
            return Prediction(s.at_us - 36000, s.at_us, s.objects)

    safe = SafetyRuntime(fusion, cast(VisionWorker, Stub()))
    assert safe.packet_tick(s.at_us - 1).state == State.CRITICAL_FAULT
    packet = safe.radar_tick(s, s.at_us)
    assert packet.state == State.VISION_DEGRADED and not packet.threats
    assert safe.stale == 1 and safe.fresh == 0
    assert safe.packet_tick(s.at_us + 36000).state == State.CRITICAL_FAULT
    other = replace(frames[1], reference=(20.0, 17.0))
    assert safe.radar_tick(other, other.at_us).state == State.CRITICAL_FAULT


def test_out_of_order_never_revalidates() -> None:
    p = Prediction(100000, 105000, ())
    assert p.fresh(125000, 135000, 99999)
    assert not p.fresh(125000, 135001, 99999)
    assert not p.fresh(125001, 130000, 99999)
    assert not p.fresh(120000, 120000, 100000)
    assert not p.fresh(101000, 104000, 0)


@pytest.mark.parametrize("bad_field", ["timestamp", "detections"])
def test_unavailable_camera_must_have_no_image_or_detections(bad_field: str) -> None:
    fusion, frames = scenario()
    sample = frames[0]
    empty = replace(sample, objects=(), image_us=0, vision_available=False)
    bad = (
        replace(empty, image_us=sample.image_us)
        if bad_field == "timestamp"
        else replace(empty, objects=sample.objects)
    )
    packet, alerts = fusion.step(bad, sample.at_us)
    assert packet.state == State.CRITICAL_FAULT and not packet.threats and not alerts
    assert fusion.last_image == -1


def test_malformed_mailbox_cannot_replay_previous_threat() -> None:
    fusion, frames = scenario()
    worker = VisionWorker(Path("unused"), "0" * 64, R34)
    try:
        sender = SafetyRuntime(fusion, worker)
        frame = frames[0]
        assert worker.results.offer(frame.at_us, memoryview(b"short"))
        sender.radar_tick(frame, frame.at_us)
        packet = sender.packet_tick(frame.at_us)
        assert sender.invalid == 1 and not packet.threats and packet.state == State.CRITICAL_FAULT
    finally:
        worker.close()


def test_pinned_r34_worker_matches_direct_decode(tmp_path: Path) -> None:
    """Exercise real IPC and #52's runtime with a generated, weight-free head."""
    import hashlib
    import time

    from pod.bench.edge import NAMES, SHAPES, decode

    onnx = pytest.importorskip("onnx")
    pytest.importorskip("onnxruntime")
    h = onnx.helper
    f = onnx.TensorProto.FLOAT
    heads = [np.full(shape, -12.0, np.float32) for shape in SHAPES[R34]]
    heads[0][0, 0, 2] = 0.25
    heads[1][0, 0] = (0.5, 0.5, 0.1, 0.3)
    outputs = [
        h.make_tensor_value_info(name, f, shape)
        for name, shape in zip(NAMES[R34], SHAPES[R34], strict=True)
    ]
    graph = h.make_graph(
        [
            h.make_node("Constant", [], [name], value=onnx.numpy_helper.from_array(value))
            for name, value in zip(NAMES[R34], heads, strict=True)
        ],
        "worker_test",
        [h.make_tensor_value_info("pixels", f, [1, 3, SIDE, SIDE])],
        outputs,
    )
    path = tmp_path / "worker.onnx"
    onnx.save(h.make_model(graph, opset_imports=[h.make_opsetid("", 17)], ir_version=9), path)
    worker = VisionWorker(path, hashlib.sha256(path.read_bytes()).hexdigest(), R34)
    worker.start(timeout=30)
    try:
        stamp = time.perf_counter_ns() // 1000
        image = np.full((SIDE, SIDE, 3), 123, dtype=np.uint8)
        deadline = time.monotonic() + 10
        while not worker.offer(stamp, image):
            assert time.monotonic() < deadline
            image.fill(123)
        assert not image.any()
        while (prediction := worker.poll()) is None:
            assert worker.process.is_alive() and time.monotonic() < deadline
            time.sleep(0.001)
        assert prediction.exposure_us == stamp <= prediction.completed_us
        assert len(prediction.objects) == 1
        assert prediction.objects == tuple(decode(R34, heads))
    finally:
        worker.close()
    assert worker.process.exitcode == 0


def test_private_mix_denied_before_cuda_or_inputs() -> None:
    import subprocess
    import sys

    script = Path(__file__).resolve().parents[1] / "experiments/laptop_v3/fit.py"
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(script), "--cpu"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode and "D4 blocked" in result.stderr


@pytest.mark.parametrize("hz", [25, 40])
def test_distinct_exposures_independent_of_tx(hz: int, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify schedule and D1 with a controlled clock, never used as a latency result."""
    import asyncio

    from pod.bench import process_loop
    from pod.bench.fusion import Snapshot

    fusion, samples = scenario()
    s = samples[0]
    clock_us = 1_000_000
    offers: list[tuple[int, int]] = []
    writes: list[tuple[int, HazardPacket]] = []

    def now() -> int:
        nonlocal clock_us
        clock_us += 10
        return clock_us * 1000

    def advance(seconds: float) -> None:
        nonlocal clock_us
        clock_us += int(1e6 * seconds)

    class Latest:
        pending: Prediction | None = None

        def capture(self, index: int, at: int) -> None:
            offers.append((index, at))
            self.pending = Prediction(at, at + 1000, s.objects[:1])

        def poll(self) -> Prediction | None:
            value, self.pending = self.pending, None
            return value

    def acquire(index: int, at: int) -> Snapshot:
        point = replace(s.radar.points[0], forward_m=20 - 0.25 * index)
        imu = (replace(s.imu[0], edge_us=at), replace(s.imu[1], edge_us=at))
        return replace(
            s, at_us=at, radar=replace(s.radar, frame_id=index, points=(point,)), imu=imu, fix_us=at
        )

    async def send(packet: HazardPacket, due: int) -> None:
        writes.append((due, packet))

    monkeypatch.setattr(process_loop, "perf_counter_ns", now)
    monkeypatch.setattr(process_loop, "sleep", advance)
    source = Latest()
    runtime = SafetyRuntime(fusion, cast(VisionWorker, source))
    asyncio.run(process_loop.run_safety(runtime, 10, acquire, send, source.capture, camera_hz=hz))
    start = writes[0][0]
    assert [due - start for due, _ in writes] == list(range(0, 400_000, 40_000))
    assert offers == list(enumerate(range(start, start + 400_000, 1_000_000 // hz)))
    assert not runtime.invalid
    assert all(not p.threats for due, p in writes if due - start < 75_000)
    if hz == 40:
        assert runtime.fresh == 15
        assert any(p.threats for _, p in writes)


def _publish_sentinels(ring: Mailbox) -> None:
    import time

    try:
        for index in range(1, 3001):
            target = ring.begin()
            half = bytes([index % 251]) * 512
            target[:512] = half
            if index % 7 == 0:
                time.sleep(0.0001)
            target[512:] = half
            ring.commit(index, 1024)
    finally:
        ring.close()


def test_slot_pin_and_torn_write_across_processes() -> None:
    import time
    from multiprocessing.shared_memory import SharedMemory

    with Mailbox(1024) as ring:
        reader = get_context("spawn")
        writer = reader.Process(target=_publish_sentinels, args=(ring,))
        writer.start()
        count = last = 0
        deadline = time.monotonic() + 15
        try:
            while last < 3000 and time.monotonic() < deadline:
                i = ring.borrow()
                if i < 0:
                    time.sleep(0.0001)
                    continue
                slot = ring.slots[i]
                stamp = slot.header[2]
                assert stamp > last
                assert slot.header[0] == slot.header[1] and slot.header[0] % 2 == 0
                time.sleep(0.0003)  # producer can lap a paused reader
                assert slot.payload == bytes([stamp % 251]) * 1024
                last = stamp
                count += 1
            assert last == 3000 and count >= 2
            writer.join(5)
            assert writer.exitcode == 0
        finally:
            if writer.is_alive():
                writer.terminate()
                writer.join()
    with pytest.raises(FileNotFoundError):
        SharedMemory(name=ring.name)


@pytest.mark.parametrize("field", [0, 1])
def test_torn_generation_is_never_consumed(field: int) -> None:
    with Mailbox(8) as ring:
        ring.offer(8, memoryview(b"data"))
        slot = next(s for s in ring.slots if s.header[4])
        slot.header[field] -= 1
        assert ring.borrow() == -2
        assert ring.offer(10, memoryview(b"next"))
        i = ring.borrow()
        assert i >= 0 and ring.slots[i].header[2] == 10


def test_worker_cleanup_before_spawn_and_on_start_failure(tmp_path: Path) -> None:
    from multiprocessing.shared_memory import SharedMemory

    for start in (False, True):
        worker = VisionWorker(tmp_path / "missing.onnx", "0" * 64, R34)
        if start:
            with pytest.raises(RuntimeError, match="startup"):
                worker.start(timeout=10)
        worker.close()
        worker.close()
        for ring in (worker.frames, worker.results):
            with pytest.raises(FileNotFoundError):
                SharedMemory(name=ring.name)


@pytest.mark.parametrize(
    ("label", "score", "x"), [(6, 0.4, 3), (2, float("nan"), 3), (1, 0.5, 640)]
)
def test_native_view_rejects_corrupt_boxes(label: int, score: float, x: int) -> None:
    import struct

    worker = VisionWorker(Path("unused"), "0" * 64, R34)
    try:
        raw = struct.pack("=4Q5d", 1, 2, 1, label, score, x, 3, 18, 19)
        worker.results.offer(1, memoryview(raw))
        with pytest.raises(ValueError, match="prediction"):
            worker.borrow_prediction()
    finally:
        worker.close()


def test_spawned_predictions_reach_fusion() -> None:
    pytest.importorskip("onnx")
    pytest.importorskip("onnxruntime")
    from pod.bench.process_replay import measure

    stats = measure(32)
    assert stats["fresh_vision_frames"] > 0 and stats["invalid"] == 0
    ipc = stats["ipc_ms"]
    assert 0 <= ipc["p50"] <= ipc["p95"] <= ipc["p99"] <= 35


def test_fifo_fallback_and_restore(monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    import sys
    from unittest.mock import Mock

    from protocol.link_transport import fifo_priority

    if sys.platform == "linux":
        policy, params = os.sched_getscheduler(0), os.sched_getparam(0)
        change = Mock(side_effect=PermissionError)
        monkeypatch.setattr(os, "sched_setscheduler", change)
        with fifo_priority() as enabled:
            assert not enabled
        assert not change.called
        with fifo_priority(True) as enabled:
            assert not enabled
        change.side_effect = None
        with pytest.raises(RuntimeError), fifo_priority(True) as enabled:
            assert enabled
            raise RuntimeError("abort")
        change.assert_called_with(0, policy, params)
    else:
        with fifo_priority(True) as enabled:
            assert not enabled


@pytest.mark.parametrize("delta,expected", [(150_000, 0), (150_001, 1)])
def test_watchdog_charges_actual_arrival(
    monkeypatch: pytest.MonkeyPatch, delta: int, expected: int
) -> None:
    import time

    from pod.bench import process_replay
    from pod.bench.companion import Companion
    from protocol.link_transport import PacketBuffer, Session

    session = Session(42)
    peer = Companion(session, lambda _: None)
    link = process_replay.ArrivalLink(peer, 0)
    packet = PacketBuffer()
    now = 1_000_000
    monkeypatch.setattr(time, "perf_counter_ns", lambda: now * 1000)
    packet.pack(
        HazardPacket(1, now, State.NOMINAL_FUSION, session_id=42, observed_us=now), session
    )
    link.write_buffer(packet)
    now += delta
    packet.pack(
        HazardPacket(2, now, State.CRITICAL_FAULT, session_id=42, observed_us=now), session
    )
    link.write_buffer(packet)
    assert link.expirations == expected and not peer.visible
