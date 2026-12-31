import itertools
import struct
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest

from hardware.pcb import generate_pod_carrier_netlist as pcb
from ml.training.synthetic import ROOT
from pod.bench import companion, recovery, sensors, sil
from pod.bench.sensors import Motion
from pod.bench.streams import RadarFrame, RadarStream, radar_frame
from protocol.hazard_packet import HazardPacket, Kind, State, Threat
from protocol.link_transport import Session
from scripts.hardware import validate_pinmux as mux


def test_extrinsic_binding(tmp_path: Path) -> None:
    path = ROOT / "config/extrinsics_arch_c.yaml"
    pin = sha256(path.read_bytes()).hexdigest()
    c = recovery.extrinsics(path, "SIL", pin, simulation=True)
    assert c.project(np.array([1.0, 0.0, 10.0])) == pytest.approx((368.0, 320.0))
    with pytest.raises(ValueError):
        recovery.extrinsics(path, "SIL", pin)
    with pytest.raises(ValueError):
        recovery.extrinsics(path, "SIL", "0" * 64, simulation=True)
    other = tmp_path / "cal.yaml"
    other.write_text(path.read_text().replace("[1, 0, 0]", "[-1, 0, 0]"))
    with pytest.raises(ValueError):
        recovery.extrinsics(other, "SIL", sha256(other.read_bytes()).hexdigest(), simulation=True)


def test_rgb_lease_drops_stale_and_scrubs_on_exception() -> None:
    q = recovery.LatestFrames(2)
    a, b, c, d = (np.ones((640, 640, 3), np.uint8) for _ in range(4))
    for idx, im in enumerate((a, b, c)):
        q.offer(idx, im)
    assert not a.any() and b.any()
    with pytest.raises(OSError):
        with q.latest(3) as (stamp, rgb):
            assert stamp == 2 and rgb is c and not b.any()
            with pytest.raises(ValueError):
                q.offer(4, c)
            q.offer(5, d)
            assert c.all()
            raise OSError("camera stopped")
    assert not c.any()
    with pytest.raises(TimeoutError):
        with q.latest(10005):
            pytest.fail("expired")
    assert not d.any() and q.dropped == 3


def test_wet_releases_only_after_continuous_dry_window() -> None:
    wet = recovery.WetLatch()
    assert not wet.update(0, 1.99) and wet.update(25000, 2)
    assert all(wet.update(i * 25000, 1) for i in range(2, 9))
    assert wet.update(225000, 1.1)
    assert all(wet.update(i * 25000, 1) for i in range(10, 17))
    assert not wet.update(425000, 1)


def test_recovery_backoff_reset() -> None:
    wait: list[float] = []
    calls: list[int] = []

    def connect() -> list[RadarFrame]:
        if len(calls) == 7:
            return [radar_frame(sil.radar_bytes(5))]
        raise TimeoutError

    received = list(
        recovery.reconnect(connect, lambda: calls.append(1), lambda: len(calls) == 9, wait.append)
    )
    assert [f.frame_id for f in received] == [5]
    assert wait == [0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 2, 0.05]


def motion(t: int, z: float = 1, x: float = 0) -> Motion:
    return Motion(t, (x, 0, 9.80665 * z), (0, 0, 0))


def test_isolate_frozen_imu_and_requalify() -> None:
    state = sensors.ImuMonitor()
    for i in range(9):
        samples = state.update((motion(i), motion(i, x=i * 0.01)), i)
    assert (state.failed, samples) == (1, (motion(8, x=0.08),))
    with pytest.raises(ValueError):
        state.update((motion(9), None), 9)
    for i in range(10, 18):
        state.update((motion(i, x=i * 0.01),) * 2, i)
    assert state.failed is None
    with pytest.raises(ValueError):
        state.update((motion(20, x=4), motion(20)), 20)
    assert state.update((motion(21, x=4), motion(21)), 21, 1) == (motion(21),)
    with pytest.raises(ValueError):
        state.update((None, None), 22)


@pytest.mark.parametrize("g,hit", [(4.99, False), (5, True), (9, True), (15, True), (16, False)])
def test_impulse(g: float, hit: bool) -> None:
    monitor = sensors.ImuMonitor()
    if g > 15:
        with pytest.raises(ValueError):
            monitor.update((motion(1, g),) * 2, 1)
    else:
        monitor.update((motion(1, g),) * 2, 1)
        assert monitor.impulse is hit


def test_live_sensor_scales_and_light_debounce() -> None:
    spi = sil.SpiFixture()
    imu = sensors.Icm42688(spi, shock_range=True)
    imu.configure()
    struct.pack_into(">h", spi.regs, 0x23, 20480)
    assert spi.regs[0x50] == 7 and imu.sample(1).accel_mps2[2] == pytest.approx(98.0665)
    bus = sil.I2cFixture()
    sensors.start_light(bus, high_range=True)
    bus.words[0x10, 4] = [0, 100]
    high = sensors.light_lux(bus)
    assert high == pytest.approx(55050.24)
    control = sensors.LightControl()
    assert [control.update(v) for v in (high, 50000, high, high, 41000, 0, 0, 0, 0)] == [
        "day",
        "day",
        "day",
        "glare",
        "glare",
        "glare",
        "glare",
        "glare",
        "night",
    ]


def test_thermal_alarm_latched() -> None:
    state = sensors.ThermalGuard()
    assert [state.update(i, (c, 30)) for i, c in enumerate((40, 41.5, 42.3, 43, 20))] == [
        "normal",
        "dim",
        "audio",
        "off",
        "off",
    ]
    state = sensors.ThermalGuard()
    assert state.update(0, (20, 21)) == "normal"
    assert state.update(5000000, (20, 22)) == "dim"
    assert state.update(10000000, (20, 23)) == "off"
    bus = sil.I2cFixture()
    bus.words[0x49, 0] = []
    assert sensors.ThermalGuard().read(bus, 1) == "off"


def test_companion_disconnect_timeout_loss_reorder_and_rekey() -> None:
    session = Session(13)
    buffers: list[bytes] = []
    peer = companion.Companion(session, buffers.append)

    def send(s: Session, i: int) -> bool:
        tx = i * 25000
        wire = HazardPacket(
            i,
            tx,
            State.NOMINAL_FUSION,
            threats=(Threat(Kind.FCW, 99, -10, 100, 1000, 1000),),
            session_id=s.session_id,
            observed_us=tx,
        ).encode()
        return peer.write(wire + s.tag(wire), max(80000, tx + 5000))

    assert send(session, 1) and send(session, 3) and peer.visible
    assert not send(session, 2) and buffers[-1] == companion.BLANK
    assert send(session, 4)
    peer.tick(250001)
    assert buffers[-1] == companion.BLANK
    assert send(session, 12)
    peer.tick(306000, False)
    assert not send(session, 13) and buffers[-1] == companion.BLANK
    for s in (session, Session(14, session.key)):
        with pytest.raises(ValueError):
            peer.reconnect(s)
    fresh = Session(14)
    peer.reconnect(fresh)
    assert not send(session, 14)
    assert send(fresh, 15) and peer.visible


def test_four_slot_layout_all_permutations() -> None:
    fcw = Threat(Kind.FCW, 99, 0, 100, 1000, 1000)
    slots = (
        fcw,
        replace(fcw, azimuth_cdeg=340),
        replace(fcw, azimuth_cdeg=-250),
        replace(fcw, kind=Kind.POTHOLE),
    )
    for hazards in itertools.permutations(slots):
        packet = HazardPacket(
            1, 1000, State.VISION_DEGRADED, threats=hazards, session_id=15, observed_us=1000
        )
        frame = companion.peripheral(HazardPacket.decode(packet.encode()))
        y, x = np.nonzero(np.unpackbits(np.frombuffer(frame, dtype=np.uint8)).reshape(480, 640))
        assert x.min() < 320 < x.max()
        assert np.all((x - 320) ** 2 + (y - 240) ** 2 > (5 * companion.PX_PER_DEG) ** 2)


@pytest.mark.parametrize(
    "component", ["D1", "D2", "TV1", "TV2", "TV3", "TV6", "TV7", "TV8", "Q1", "FL1"]
)
def test_no_bypass(component: str) -> None:
    board = pcb.parts(mux.load())
    del board[component]
    with pytest.raises(ValueError):
        pcb.erc(board)


@pytest.mark.parametrize("rail", ["SYS5", "SENS3V3"])
def test_hot_rail_margin(rail: str) -> None:
    cfg = mux.load()
    assert all(v[0] and v[1] for v in pcb.order_codes(cfg).values())
    loads = sum(cfg["rails"][rail]["loads_ma"].values())
    cfg["rails"][rail]["hot_ma"] = loads * 4 // 3
    with pytest.raises(ValueError):
        mux.validate(cfg)


def test_uart_damage_closes_session_before_reopening(monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib
    from collections.abc import Iterator
    from contextlib import contextmanager
    from types import SimpleNamespace
    from typing import Any

    from pod.bench.streams import HEADER, MAGIC

    valid = sil.radar_bytes(10)
    damaged = HEADER.pack(MAGIC, 1, 65400, 1, 1, 0, 0, 0, 0) + valid
    attempts = iter([damaged, valid])
    closed = []

    @contextmanager
    def port(path: str, baud: int, *, timeout: float, exclusive: bool) -> Iterator[Any]:
        assert baud == 921600 and exclusive and timeout == 0.1
        payload = next(attempts)
        try:
            yield SimpleNamespace(in_waiting=len(payload), read=lambda size: payload[:size])
        finally:
            closed.append(path)

    monkeypatch.setattr("pod.bench.platform_io.linux_host", lambda: True)
    original = importlib.import_module
    monkeypatch.setattr(
        importlib,
        "import_module",
        lambda name: SimpleNamespace(Serial=port) if name == "serial" else original(name),
    )
    withdrawn = []
    stream = recovery.reconnect(
        lambda: recovery.uart_frames("fixture"),
        lambda: withdrawn.append(1),
        lambda: False,
        lambda s: None,
    )
    assert next(stream).frame_id == 10 and withdrawn == [1]
    stream.close()
    assert closed == ["fixture", "fixture"]


@pytest.mark.parametrize("cut", [8, 27, 43, 60, 76, 82, 95])
def test_partial_tlv_and_padded_header(cut: int) -> None:
    stream = RadarStream()
    broken = bytearray(sil.radar_bytes()[:cut])
    if 16 <= cut < 76:
        struct.pack_into("<I", broken, 12, 65535)
    assert not stream.feed(bytes(broken))
    good = sil.radar_bytes(2)
    frames = stream.feed(good[:5]) + stream.feed(good[5:])
    assert [f.frame_id for f in frames] == [2] and not stream.buffer


@pytest.mark.parametrize("bad", [1, 2])
def test_confirmed_stationary_bias(bad: int) -> None:
    monitor = sensors.ImuMonitor()
    for i in range(3):
        biased = replace(motion(i), gyro_rads=(0.06 + i * 0.01, 0, 0))
        pair = (biased, motion(i)) if bad == 1 else (motion(i), biased)
        if i < 2:
            with pytest.raises(ValueError, match="unresolved"):
                monitor.update(pair, i, stationary_verified=True)
        else:
            assert monitor.update(pair, i, stationary_verified=True) == (motion(i),)
    assert monitor.failed == bad
    for i in range(3, 11):
        monitor.update((motion(i), motion(i)), i, stationary_verified=True)
    assert monitor.failed is None


def test_impact_is_one_impulse_and_cannot_survive_an_outage() -> None:
    monitor = sensors.ImuMonitor()
    events = []
    for i, g in enumerate([1, 5, 10, 4.5, 6, 1, 8]):
        monitor.update((None, motion(i, g)), i)
        events.append(monitor.impulse)
    assert events == [False, True, False, False, False, False, True]
    with pytest.raises(ValueError):
        monitor.update((None, None), 7)
    assert not monitor.impulse and monitor.peak_g == 0


@pytest.mark.parametrize("filename,token", [("BOM.csv", "LDP01-35AY"), ("pod_carrier.net", "SCL")])
def test_carrier_export_rejects_tamper(tmp_path: Path, filename: str, token: str) -> None:
    pcb.verify_export(ROOT / "hardware/pcb/carrier")
    out = tmp_path / "fresh"
    pcb.generate(out)
    target = out / filename
    target.write_text(target.read_text().replace(token, "unreviewed", 1))
    with pytest.raises(ValueError, match="carrier export"):
        pcb.verify_export(out)


def test_unexplained_divergence_cannot_isolate_the_constant_healthy_unit() -> None:
    monitor = sensors.ImuMonitor()
    for i in range(8):
        monitor.update((motion(i), motion(i)), i)
    with pytest.raises(ValueError, match="discrepancy"):
        monitor.update((motion(8), motion(8, x=3)), 8)
    assert monitor.failed is None
    assert monitor.update((motion(9), motion(9, x=3)), 9, fault=2) == (motion(9),)
