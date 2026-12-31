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
from pod.bench.vision_worker import Mailbox, Prediction, VisionWorker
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
    slot = Mailbox(get_context("spawn"), 64)
    assert slot.offer(1, memoryview(b"discard"))
    assert slot.offer(2, memoryview(b"fresh"))
    assert slot.overwrites == 1 and slot.take() == (2, bytearray(b"fresh"))
    assert slot.take() is None
    slot.wipe()

    # Exercise the actual NumPy handoff without starting inference or loading a model.
    worker = VisionWorker(Path("unused"), "0" * 64, R34)
    rgb = np.zeros((SIDE, SIDE, 3), dtype=np.uint8)
    rgb[0, 0] = (7, 13, 29)
    rgb[-1, -1] = (17, 23, 31)
    expected = bytearray(rgb.tobytes())
    assert worker.offer(3, rgb)
    assert not rgb.any()
    assert worker.frames.take() == (3, expected)
    assert worker.frames.take() is None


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
