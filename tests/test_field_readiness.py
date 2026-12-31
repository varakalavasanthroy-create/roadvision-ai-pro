"""No RF, GPIO, optical hardware, customer data or production keys."""

import asyncio
import math
import random
from pathlib import Path

import pytest
import yaml

from glasses.optics.rx_insert_clearance_check import clearance
from pod.bench.fusion import Fusion
from pod.bench.loop import scenario
from pod.bench.streams import Point
from pod.calibration.online_mount_calibrator import OnlineMountCalibrator
from pod.calibration.status import CHARACTERISTIC, MaintenanceHud, notify
from pod.mount import Mount
from pod.power.automotive_transient_guard import (
    LOAD_W,
    OFF_SECONDS,
    POLL_S,
    SHUTDOWN_SECONDS,
    Ignition,
    Reserve,
    crank,
    protection,
    shutdown,
)
from protocol.hazard_packet import State
from protocol.link_transport import Session
from tools.verify_india_compliance_gates import ROOT, verify
from virtual_gates.gate1v_optics_heat import transient


def fresh() -> OnlineMountCalibrator:
    m = Mount()
    m.attach("SUV", "aluminum", keyed=True, retained=True)
    return OnlineMountCalibrator(m)


def epoch(
    yaw: float, pitch: float, seed: int
) -> tuple[tuple[float, float, float], tuple[Point, ...]]:
    """Rotate a physical level roadside scene into a mis-mounted sensor frame."""
    rng = random.Random(seed)
    a, b = math.radians(pitch), math.radians(3)

    def sensor(x: float, y: float, z: float) -> tuple[float, float, float]:
        y, z = y * math.cos(a) + z * math.sin(a), z * math.cos(a) - y * math.sin(a)
        return x * math.cos(b) + z * math.sin(b), y, z * math.cos(b) - x * math.sin(b)

    ax, ay, az = sensor(0, 0, 9.80665)
    g = (ax + rng.gauss(0, 0.006), ay + rng.gauss(0, 0.006), az + rng.gauss(0, 0.006))
    points = []
    for sign in (-1, 1):
        for i in range(20):
            angle = math.radians(sign * rng.uniform(25, 65))
            closing = 20 * math.cos(angle + math.radians(yaw)) + rng.gauss(0, 0.04)
            if i < 6:  # 30% moving vehicles
                closing = rng.uniform(1, 19)
            points.append(
                Point(*sensor(40 * math.sin(angle), 40 * math.cos(angle), 0), closing, 17, 1)
            )
    return g, tuple(points)


@pytest.mark.parametrize("deg", [-8, -6, -3, 3, 6, 8])
def test_relock(deg: int) -> None:
    c = fresh()
    assert c.lateral_bound(150) > 25
    for i in range(31):
        g, points = epoch(deg, -deg, i)
        if c.update(i * 1_000_000, g, 20, points, steady=True):
            break
        assert not c.mount.enabled and c.status == "CAL_DEGRADED"
    assert c.mount.enabled and i <= 30
    assert abs(c.yaw - deg) < 0.5 and abs(c.pitch + deg) < 0.5 and abs(c.roll - 3) < 0.5
    assert c.lateral_bound(150) < 1.31
    x, y, _ = c.correct(points[7])
    assert math.degrees(math.atan2(x, y)) == pytest.approx(
        math.degrees(math.acos(points[7].closing_mps / 20)) * -1, abs=0.75
    )
    before = c.yaw
    g, points = epoch(deg + 0.15, -deg, 45)
    assert c.update((i + 1) * 1_000_000, g, 20, points, steady=True)
    assert abs(before - c.yaw) < 0.05
    assert not c.ready((i + 4) * 1_000_000)
    with pytest.raises(ValueError):
        c.correct(points[0])


def test_interlocks() -> None:
    for yaw, pitch in ((11, 0), (0, -11)):
        c = fresh()
        for i in range(18):
            g, points = epoch(yaw if i == 0 else 0, pitch if i == 0 else 0, i)
            assert not c.update(i * 1_000_000, g, 20, points, steady=True)
    c = fresh()
    for i in range(31):
        g, points = epoch(4, 0, i)
        assert not c.update(i * 1_000_000, g, 20, points[:20], steady=True)
    assert not c.mount.enabled
    baseline, rows = scenario()
    c = OnlineMountCalibrator(baseline.tracker.mount)
    fusion = Fusion(baseline.calibration, c.mount, 42, alignment=c)
    for row in rows:
        pkt, hazards = fusion.step(row, row.at_us)
        assert pkt.state == State.RADAR_BLOCKED and not hazards and not pkt.threats


@pytest.mark.parametrize("switch", [False, True])
def test_detach_and_ble(switch: bool) -> None:
    c = fresh()
    c.monitor(100, 13, retained=True)
    assert c.status != "POD_DETACHED"
    session = Session()
    hud = MaintenanceHud(session)

    class Radio:
        packet = b""

        async def write_gatt_char(self, char: str, data: bytes, *, response: bool) -> None:
            assert char == CHARACTERISTIC and response
            self.packet = data

    radio = Radio()
    asyncio.run(notify(radio, session, 500, c.status))
    assert hud.receive(radio.packet, 1500) and hud.label == "CAL_DEGRADED"
    c.monitor(2000, 0.05, retained=not switch)
    if not switch:
        c.monitor(40_000, 6, retained=True)
    assert c.status == "POD_DETACHED" and not c.mount.enabled
    asyncio.run(notify(radio, session, 41_000, c.status))
    assert hud.receive(radio.packet, 41_500)
    assert hud.render(42_000, connected=True, thermal_ok=True) == "POD_DETACHED"
    assert not hud.render(191_000, connected=True, thermal_ok=True)
    assert not hud.receive(radio.packet, 50_000)
    assert not hud.receive(radio.packet[:-1] + bytes([radio.packet[-1] ^ 1]), 50_001)


@pytest.mark.parametrize("bus", [12, 24])
@pytest.mark.parametrize(
    ("cold", "width", "v"), [(True, 15, 2.8), (True, 50, 2.8), (False, 5, 5), (False, 5, 6)]
)
def test_transients(bus: int, cold: bool, width: int, v: float) -> None:
    remaining = crank(bus, cold=cold, dip_ms=width, low_v=v)
    assert remaining / LOAD_W > OFF_SECONDS + SHUTDOWN_SECONDS + POLL_S
    for suppressed in (True, False):
        assert 0 < protection(bus, suppressed=suppressed) < 60
        assert protection(bus, suppressed=suppressed, reverse=True) == 0


def test_off() -> None:
    for width in (5, 11.999):
        guard = Ignition()
        for t, high in ((0, False), (width, True), (width + 0.25, True), (18, True)):
            assert not guard.sample(t, high)
    guard = Ignition()
    for i in range(301):
        assert not guard.sample(i / 20, 295 <= i < 297)
    assert guard.sample(15.05, False) and not guard.sample(16, False)
    assert Reserve().usable_j() / LOAD_W > 15.05 + SHUTDOWN_SECONDS
    with pytest.raises(ValueError):
        crank(24, cold=True, dip_ms=50, low_v=2.8, bank=Reserve(farads=1))
    calls = []
    shutdown(lambda: calls.append(1), lambda: calls.append(2), lambda: calls.append(3))
    assert calls == [1, 2, 3]


def test_rx_and_retention() -> None:
    for thick, width, ok in ((3, 12, True), (6, 12, False), (2, 7, False)):
        for phase in ("Z100", "PHASE2"):
            try:
                margin = clearance(
                    "Z100" if phase == "Z100" else "PHASE2",
                    pd_mm=63,
                    center_pd_mm=64,
                    relief_mm=15,
                    thickness_mm=thick,
                    clip_gap_mm=5,
                    box_width_mm=width,
                    box_height_mm=10,
                    pupil_mm=6.5,
                    vertical_error_mm=0.2,
                    left_g=12,
                    right_g=13,
                )
            except ValueError:
                assert not ok
            else:
                assert ok and margin >= 1
    tether = yaml.safe_load(
        (ROOT / "hardware/mechanical/pod_tether_retention_spec.yaml").read_bytes()
    )
    assert tether["minimum_assembly_rating_N"] >= tether["mass_limit_kg"] * 9.80665 * 15 * 5
    assert tether["status"] == "PHYSICAL_GATE_OPEN"


def test_wpc(tmp_path: Path) -> None:
    report = verify()
    assert [p["end_ghz"] for p in report["profiles"]] == pytest.approx([77.364, 77.364, 77.936])
    assert not report["release_allowed"]
    for p in (ROOT / "config/radar_profiles").glob("*.cfg"):
        (tmp_path / p.name).write_bytes(p.read_bytes().replace(b"77.1", b"76.9"))
    with pytest.raises(ValueError):
        verify(tmp_path)


def test_chime_heat_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    load = yaml.safe_load

    def budget(raw: bytes) -> dict[str, object]:
        cfg: dict[str, object] = load(raw)
        # Board supervisor reserves 16 mW for a current-limited 15 mW driver.
        cfg["power_w"] = [0.634 + 0.015]
        return cfg

    monkeypatch.setattr(yaml, "safe_load", budget)
    assert transient(38, 1000, regulated=False)["upper_c"] <= 40.081


def test_stationary_gravity_only() -> None:
    c = fresh()
    for i in range(20):
        g, _ = epoch(3, 6, i)
        assert not c.update(i * 25000, g, 0, (), steady=True)
    assert abs(c.pitch - 6) < 0.2 and abs(c.roll - 3) < 0.2 and not c.mount.enabled
    assert not c.update(600000, (math.nan, 0, 9.8), 0, (), steady=True)


def test_degraded_transport() -> None:
    from pod.bench.edge import R34
    from pod.bench.runtime import PodRuntime
    from pod.time_sync import TimeSync

    baseline, rows = scenario()
    cal = OnlineMountCalibrator(baseline.tracker.mount)
    session = Session(42)
    fusion = Fusion(baseline.calibration, cal.mount, 42, alignment=cal)
    runtime = PodRuntime(TimeSync(), fusion, R34, lambda _: (), session)
    hud = MaintenanceHud(session)
    writes = []

    class Client:
        async def write_gatt_char(self, char: str, data: bytes, *, response: bool) -> None:
            writes.append(char)
            if char == CHARACTERISTIC:
                assert hud.receive(data, rows[0].at_us + 500)

    cal.monitor(0, 1, retained=False)
    packet, hazards = fusion.step(rows[0], rows[0].at_us)
    asyncio.run(runtime._publish(packet, Client()))
    assert len(writes) == 2 and hud.label == "POD_DETACHED" and not hazards
