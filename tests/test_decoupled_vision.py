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


def test_process_mailbox_busy_overwrite_and_consume_once() -> None:
    from pod.bench.mailbox import Mailbox

    slot = Mailbox()
    pod, raw, _ = fixture()
    for t in [raw.radar_us - 6000, raw.radar_us - 1000]:
        publish(pod, LatestFrames(), t)
        slot.offer(pod.vision[-1])
    with slot.lock:
        assert slot.take() is None
    assert slot.take() == pod.vision.pop()
    assert slot.take() is None


def test_after_watchdog_no_cached_replay() -> None:
    pod, raw, peer = fixture()
    for i in range(3):
        t = raw.radar_us + i * 25000
        publish(pod, LatestFrames(), t - 500)
        assert raw.imu[0] and raw.imu[1]
        tick = replace(
            raw,
            radar=replace(raw.radar, frame_id=i),
            radar_us=t,
            fix_us=t,
            imu=(replace(raw.imu[0], edge_us=t), replace(raw.imu[1], edge_us=t)),
        )
        asyncio.run(pod.cycle(tick, partial(int, t), Loopback(peer, t)))
    assert bool(peer.visible)
    peer.tick(t + 150001)
    assert not peer.visible
    asyncio.run(pod.heartbeat(partial(int, t + 150001), Loopback(peer, t + 150001)))
    assert not pod.fusion.tracker.tracks and pod.current is None
    assert peer.receiver.packet and peer.receiver.packet.state == State.CRITICAL_FAULT


def test_stalled_external_write_expires_and_invalidates() -> None:
    class Hung:
        async def write_gatt_char(self, char: str, data: bytes, *, response: bool) -> None:
            await asyncio.sleep(1)

    pod, raw, _ = fixture()
    publish(pod, LatestFrames(), raw.radar_us - 500)
    with pytest.raises(TimeoutError):
        asyncio.run(pod.cycle(raw, partial(int, raw.radar_us), Hung()))
    assert not pod.current and not pod.fusion.tracker.tracks and not pod.slot.busy


@pytest.mark.parametrize("lateness", [10000, 15000, 150001])
def test_writer_never_refreshes_after_overrun(lateness: int) -> None:
    pod, raw, peer = fixture()
    at = raw.radar_us
    publish(pod, LatestFrames(), at - 500)
    asyncio.run(pod.cycle(raw, partial(int, at), Loopback(peer, at)))
    assert pod.last and pod.last.state == State.NOMINAL_FUSION
    now = at + lateness
    asyncio.run(pod.heartbeat(partial(int, now), Loopback(peer, now), due_us=at))
    assert not peer.visible and pod.current is None
    assert peer.receiver.packet and peer.receiver.packet.state == State.CRITICAL_FAULT


def test_late_completion_spends_remaining_timer_budget() -> None:
    pod, raw, peer = fixture()
    at = raw.radar_us
    publish(pod, LatestFrames(), at - 500)
    asyncio.run(pod.cycle(raw, partial(int, at), Loopback(peer, at)))
    original = pod.current
    assert original is not None
    ticks = iter((at + 9500, at + 10000))
    asyncio.run(pod.heartbeat(lambda: next(ticks), Loopback(peer, at + 10000), due_us=at))
    assert pod.current is None and not pod.fusion.tracker.tracks


def test_writer_prefers_idle_core_and_respects_parent_affinity() -> None:
    from pod.bench.loaded import _cpu_ticks, _writer_cpu

    assert _cpu_ticks("win32") == {}
    before = {i: (0, 0) for i in range(6)}
    after = {0: (0, 0), 1: (99, 80), 2: (7, 2), 3: (7, 4), 4: (1, 1)}
    assert _writer_cpu({0, 1, 2, 3}, before, after) == 2
    assert _writer_cpu({1, 5}, before, {}) == 5


def test_wake_guard_is_bounded_and_robust_to_a_single_stall() -> None:
    from pod.bench.loaded import _wake_guard_ns

    assert _wake_guard_ns([40_000] * 32) == 100_000
    assert _wake_guard_ns([100_000] * 31 + [150_000_000]) == 200_000
    assert _wake_guard_ns([15_000_000] * 32) == 500_000


def test_wall_link_charges_stall_and_requires_new_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    from pod.bench import loaded
    from protocol.link_transport import WATCHDOG_US

    pod, raw, peer = fixture()
    elapsed = 0
    monkeypatch.setattr(loaded, "perf_counter_ns", lambda: elapsed * 1000)
    link = loaded.WallLink(peer, 0, pod.clock)
    for i in range(3):
        elapsed = 25000 * i
        now = link.clock()
        publish(pod, LatestFrames(), now - 500)
        assert raw.imu[0] and raw.imu[1]
        current = replace(
            raw,
            radar=replace(raw.radar, frame_id=i),
            radar_us=now,
            fix_us=now,
            imu=(replace(raw.imu[0], edge_us=now), replace(raw.imu[1], edge_us=now)),
        )
        asyncio.run(pod.cycle(current, link.clock, link))
    assert bool(peer.visible)
    elapsed += WATCHDOG_US + 1
    asyncio.run(pod.heartbeat(link.clock, link, due_us=now + 40000))
    assert link.expirations == 1 and link.max_gap_us > WATCHDOG_US
    assert not peer.visible and not pod.fusion.tracker.tracks and pod.current is None
    assert peer.receiver.packet and peer.receiver.packet.state == State.CRITICAL_FAULT
