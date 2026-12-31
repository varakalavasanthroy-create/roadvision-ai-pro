"""Non-blocking producer, observation ages and independent safety withdrawal."""

import asyncio
from dataclasses import replace
from functools import partial

import numpy as np
import pytest

from pod.bench.companion import Companion
from pod.bench.edge import YOLO
from pod.bench.loop import mock_head, scenario
from pod.bench.recovery import LatestFrames
from pod.bench.runtime import Capture, PodRuntime
from pod.bench.sil import Loopback
from pod.time_sync import Sensor, TimeSync
from protocol.hazard_packet import State
from protocol.link_transport import Session


def fixture() -> tuple[PodRuntime, Capture, Companion]:
    fusion, snapshots = scenario()
    base = snapshots[0]
    clock = TimeSync()
    for source in clock.clocks.values():
        source.edge(0, 0)
        source.edge(1_000_000, 1_000_000)
    pod = PodRuntime(clock, fusion, YOLO, mock_head, Session(42))
    at = 1100000
    raw = Capture(
        base.radar,
        at,
        None,
        0,
        (replace(base.imu[0], edge_us=at), replace(base.imu[1], edge_us=at)),
        base.fix,
        at,
        250,
        base.reference,
        base.profile,
        temperatures=(37, 36),
    )
    return pod, raw, Companion(pod.session, lambda frame: None)


def publish(pod: PodRuntime, frames: LatestFrames, at: int) -> None:
    rgb = np.full((640, 640, 3), 255, np.uint8)
    frames.offer(at, rgb)
    pod.infer_latest(frames, partial(int, at + 500))
    assert not rgb.any()


def test_newest_completed_result_is_consumed_once() -> None:
    pod, raw, _ = fixture()
    frames = LatestFrames(1)
    publish(pod, frames, raw.radar_us - 5000)
    publish(pod, frames, raw.radar_us - 1000)
    assert len(pod.vision) == 1
    result = pod.sample(raw, raw.radar_us + 500)
    assert result.image_us == raw.radar_us - 1000 and result.objects and not pod.vision


@pytest.mark.parametrize(
    "fault", ["stalled", "wet", "hot", "old", "epoch", "future", "late_completion"]
)
def test_async_fault_cannot_refresh_output(fault: str) -> None:
    pod, raw, peer = fixture()
    at = raw.radar_us
    frames = LatestFrames(1)
    if fault == "hot":
        raw = replace(raw, temperatures=(43, 38))
    elif fault == "wet":
        raw = replace(raw, reference=(20, 18))
    elif fault == "epoch":
        publish(pod, frames, at)
        pod.clock.clocks[Sensor.CAMERA].epoch += 1
    elif fault == "old":
        publish(pod, frames, at - 36000)
    elif fault == "future":
        publish(pod, frames, at + 5000)
    elif fault == "late_completion":
        asyncio.run(pod.heartbeat(partial(int, at - 5000), Loopback(peer, at - 5000)))
        publish(pod, frames, at - 10000)
    asyncio.run(pod.cycle(raw, partial(int, at + 500), Loopback(peer, at + 500)))
    assert pod.current and pod.current.state == State.CRITICAL_FAULT
    assert not peer.visible and not pod.fusion.tracker.tracks
    if fault == "hot":
        assert pod.thermal.state == "off"
    if fault == "wet":
        assert pod.fusion.wet.wet


def test_heartbeat_does_not_redate_stale_snapshots() -> None:
    pod, raw, peer = fixture()
    at = raw.radar_us
    publish(pod, LatestFrames(), at - 1000)
    asyncio.run(pod.cycle(raw, partial(int, at), Loopback(peer, at)))
    asyncio.run(pod.heartbeat(partial(int, at + 5000), Loopback(peer, at + 5000)))
    assert pod.last and pod.last.observed_us == at - 1000
    asyncio.run(pod.heartbeat(partial(int, at + 40000), Loopback(peer, at + 40000)))
    assert pod.current is None and pod.last.state == State.CRITICAL_FAULT
    assert not peer.visible


def test_heartbeat_checks_fix_age_at_send_time() -> None:
    pod, raw, peer = fixture()
    at = raw.radar_us
    publish(pod, LatestFrames(), at)
    raw = replace(raw, fix_us=at - 95000)
    asyncio.run(pod.cycle(raw, partial(int, at), Loopback(peer, at)))
    assert pod.current and pod.current.state == State.NOMINAL_FUSION
    asyncio.run(pod.heartbeat(partial(int, at + 5001), Loopback(peer, at + 5001)))
    assert pod.last and pod.last.state == State.CRITICAL_FAULT and not peer.visible
