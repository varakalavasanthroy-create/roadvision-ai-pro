"""Offline Phase 1 HAL, C replay, licensing, connectivity and ML edge contracts."""

import argparse
import ast
import asyncio
import csv
import hashlib
import json
import socket
import struct
import sys
from contextlib import nullcontext
from dataclasses import replace
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from hardware.pcb.generate_pod_carrier_netlist import LABEL, erc, generate, parts
from ml.training import glare
from ml.training.synthetic import CLASSES
from pod.bench import companion, edge, gpio, linux, loop, radar, sensors, sil, streams
from pod.dpdp_anonymizer import Image, LoggingConsent, RedactionResult, Region
from protocol.hazard_packet import State, Weather
from protocol.link_transport import Session
from scripts import build_glare_notebook, build_road_notebook
from scripts.check_license_firewall import TRAINING_DENY, guard_training_source
from scripts.hardware import bench_selftest as bench
from scripts.hardware import ml_pipeline as ml
from scripts.hardware.validate_pinmux import load, validate

TDM = b"""sensorStop
flushCfg
dfeDataOutputMode 1
profileCfg 0 77 10 6 60 0 0 40 0 256 6000 0 0 30
chirpCfg 0 0 0 0 0 0 0 1
frameCfg 0 0 64 0 256 50 1 0
guiMonitor -1 1 0 0 0 0 0
clutterRemoval -1 0
enetStreamCfg 1 192 168 1 10
sensorStart
"""
PIN = hashlib.sha256(TDM).hexdigest()


@pytest.mark.parametrize("name", radar.MODES)
def test_configurator(name: str) -> None:
    written: list[bytes] = []

    def write(wire: bytes) -> int:
        written.append(wire)
        return len(wire)

    port = SimpleNamespace(write=write, readline=lambda: b"Done\n")
    radar.configure(port, name, TDM, PIN)
    data = b"".join(written)
    assert b"sensorStart" not in data and b"256 25 1 0" in data and b"77.1" in data
    assert (b"clutterRemoval -1 1" in data) == (name == "monsoon")
    port.readline = lambda: b"Error"
    with pytest.raises(OSError):
        radar.configure(port, name, TDM, PIN)
    with pytest.raises(ValueError):
        radar.configure(port, name, TDM + b"cmd", PIN)


@pytest.mark.parametrize(
    "old,new",
    [
        (b"64 0", b"240 0"),
        (b"frameCfg 0 0", b"frameCfg 0 1"),
        (b"dfeDataOutputMode 1", b"dfeDataOutputMode 4"),
        (b"6000", b"0"),
        (b"6000", b"1000"),
        (b"guiMonitor -1 1", b"guiMonitor -1 2"),
        (b"chirpCfg", b"flash"),
        (b"77 10", b"77 nan"),
        (b"0 0 0 0 0 0 0 1", b"0 0 0 0 0 1 0 1"),
    ],
)
def test_profile_rejection(old: bytes, new: bytes) -> None:
    body = TDM.replace(old, new)
    with pytest.raises(ValueError):
        radar.commands("highway", body, hashlib.sha256(body).hexdigest())


def test_ethernet_loopback() -> None:
    host = "127.0.0.1"
    with socket.socket() as listener:
        listener.bind((host, 0))
        listener.listen(1)
        with socket.create_connection(listener.getsockname(), timeout=1) as tx:
            tx.sendall(sil.radar_bytes() + sil.radar_bytes(2))
            tx.shutdown(socket.SHUT_WR)
            frame, second = radar.ethernet_frames(listener, host, 1)
            assert second.frame_id == frame.frame_id + 1
            assert frame.points[0].noise_db == 10
    with socket.socket(type=socket.SOCK_DGRAM) as udp:
        udp.settimeout(1)
        udp.bind((host, 0))
        udp.sendto(sil.radar_bytes(), udp.getsockname())
        assert radar.receive_udp(udp, host, streams.RadarStream()) == [frame]
        udp.sendto(sil.radar_bytes(), udp.getsockname())
        with pytest.raises(ValueError):
            radar.receive_udp(udp, "127.0.0.2", streams.RadarStream())


def test_mixed_gnss_nearby_no_position_logged() -> None:
    body = b"GNRMC,080000.00,A,1258.000,N,07735.000,E,10.0,0,010126,,,A"
    checksum = 0
    for octet in body:
        checksum ^= octet
    raw = b"$" + body + f"*{checksum:02X}\r\n".encode()
    nav = streams.Navigation(
        (
            streams.Landmark(12 + 58 / 60, 77 + 35 / 60, "speed_breaker"),
            streams.Landmark(0.0, 0.0, "pothole"),
        )
    )
    msgs = [
        fix
        for b in raw + raw.replace(b"1258", b"1259") + sil.nav_bytes()
        for fix in nav.feed(bytes([b]))
    ]
    a, b = msgs
    assert nav.rejected == 1 and a.near == ("speed_breaker",) and b.near == ("pothole",)
    assert a.source == "RMC" and a.speed_mps == pytest.approx(18520 / 3600) and b.tow_ms == 0
    assert "1258" not in repr(nav.buffer) and "longitude" not in repr(a)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux kernel ioctl ABI")
def test_kernel_edges(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import fcntl

    def ioctl(dev: Any, op: int, buf: Any, *args: Any) -> bytes:
        if op == 0xC250B407:
            assert len(buf) == 592 and struct.unpack_from("<5I", buf) == (22, 23, 18, 24, 25)
            assert struct.unpack_from("<QQ", buf, 328) == (36, 24)
            struct.pack_into("<i", buf, 588, 99)
            return b""
        assert op == 0xC010B40E
        return struct.pack("<QQ", 8, 8)

    monkeypatch.setattr(fcntl, "ioctl", ioctl)
    path = tmp_path / "chip"
    path.touch()
    request = gpio.Lines(str(path), (22, 23, 18), (24, 25))
    assert request.get_value(24) == 1
    monkeypatch.setattr(
        "pod.bench.gpio.os.read", lambda fd, n: struct.pack("<QIIII24x", 123, 1, 18, 8, 4)
    )
    assert request.read_edge_events() == [gpio.Edge(123, 18, 8)]


def test_sensor_modes() -> None:
    assert [sensors.lighting(v) for v in (1, 90, 220)] == ["night", "dusk", "day"]
    assert sensors.lighting(250, 9) == "glare"
    a = sensors.Motion(0, (0, 1, 9.8), (0, 0, 0))
    b = sensors.Motion(0, (4, 1, 9.8), (0, 0, 0))
    with pytest.raises(ValueError):
        sensors.attitude(a, b)
    pose = sensors.attitude(a, a)
    assert pose.level(0, 1, 9.8)[1] == pytest.approx(0)


def test_closed_loop() -> None:
    result = asyncio.run(loop.closed_loop())
    assert result["weather"] == "fog" and result["light"] == "glare"
    assert result["confirmed_after_us"] == 50000 and result["modeled_link_us"] < 10000
    assert result["lit_pixels"] and result["foveal_pixels"] == 0
    assert result["modeled_watchdog_cutoff_us"] == 8000
    assert result["thermal_shutdown_latched"] and result["wet_withdrawal"]
    hazards = {r["class"]: r for r in result["hazards"]}
    assert set(hazards) == {"pothole", "pedestrian"}
    assert hazards["pedestrian"]["ttc_s"] == pytest.approx(1.95)
    assert {"imu", "shock", "map"} <= set(hazards["pothole"]["source_flags"])


@pytest.mark.parametrize(
    "fault",
    ["wet", "time", "gap", "replay", "mount", "missing", "shock", "ambiguous", "badfix", "stale"],
)
def test_withdrawals(fault: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pod.bench.sensors.time.sleep", lambda s: None)
    fusion, frames = loop.scenario()
    for frame in frames[:2]:
        assert not fusion.step(frame, frame.at_us)[1]
    s = frames[2]
    if fault == "wet":
        s = replace(s, reference=(20, 18))
    if fault == "time":
        s = replace(s, image_us=0)
    if fault == "gap":
        s = replace(s, radar=replace(s.radar, frame_id=4))
    if fault == "replay":
        s = replace(s, radar=frames[1].radar)
    if fault == "mount":
        fusion.tracker.mount.remove()
    if fault == "missing":
        s = replace(s, reference=None)
    if fault == "shock":
        s = replace(s, imu=(replace(s.imu[0], accel_mps2=(1, 1, 5)), s.imu[1]))
    if fault == "ambiguous":
        s = replace(s, objects=s.objects * 2)
    if fault == "badfix":
        s = replace(s, fix=replace(s.fix, valid=False))
    if fault == "stale":
        s = replace(s, fix_us=5)
    pkt, verified = fusion.step(s, s.at_us)
    assert not verified and not pkt.threats
    if fault == "wet":
        assert pkt.weather & Weather.WET_RADOME and pkt.state == State.RADAR_BLOCKED


def test_static_rgb_and_nms() -> None:
    rgb = np.full((640, 640, 3), 255, np.uint8)
    raw = loop.mock_head(rgb.astype(np.float32).transpose(2, 0, 1)[None] / np.float32(255))[0]
    raw[0, 4] = raw[0, 0]
    assert len(edge.detect(rgb, edge.YOLO, lambda x: [raw])) == 3
    assert tuple(edge.ontology()) == CLASSES
    logits = np.full((1, 300, 6), -20, np.float32)
    logits[0, 0, 2] = 6
    boxes = np.zeros((1, 300, 4), np.float32)
    boxes[0, 0] = [0.5, 0.5, 0.25, 0.5]
    (obj,) = edge.decode(edge.RT, [logits, boxes])
    assert obj.label == "pedestrian" and obj.xyxy == (240.0, 160.0, 400.0, 480.0)
    logits[0, 0, 2] = np.nan
    with pytest.raises(ValueError):
        edge.decode(edge.RT, [logits, boxes])
    with pytest.raises(ValueError):
        edge.decode(edge.YOLO, [raw[:, :50]])
    with pytest.raises(ValueError):
        edge.detect(rgb[:400], edge.YOLO, loop.mock_head)


@pytest.mark.parametrize("model", [edge.RT, edge.YOLO])
def test_hailo_and_cpu_contracts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, model: str
) -> None:
    path = tmp_path / "fixture"
    path.write_bytes(b"unit")
    digest = hashlib.sha256(b"unit").hexdigest()
    names = edge.NAMES[model]
    infos = [
        SimpleNamespace(name=n, shape=s[1:]) for n, s in zip(names, edge.SHAPES[model], strict=True)
    ]
    tensors = [np.zeros(shape, np.float32) for shape in edge.SHAPES[model]]
    artifact = SimpleNamespace(
        get_input_vstream_infos=lambda: [SimpleNamespace(name="rgb", shape=(640, 640, 3))],
        get_output_vstream_infos=lambda: infos,
    )
    group = SimpleNamespace(activate=lambda _: nullcontext(), create_params=lambda: None)
    dev = SimpleNamespace(configure=lambda a, b: [group])
    factory = SimpleNamespace(make_from_network_group=lambda *a, **kw: None)

    def infer(x: dict[str, edge.Tensor]) -> dict[str, edge.Tensor]:
        assert x["rgb"].shape == (1, 640, 640, 3) and x["rgb"].flags.c_contiguous
        return dict(zip(names, tensors, strict=True))

    ort = SimpleNamespace(
        get_inputs=lambda: [
            SimpleNamespace(name="pixels", shape=[1, 3, 640, 640], type="tensor(float)")
        ],
        get_outputs=lambda: infos,
        run=lambda n, x: tensors,
    )
    h = SimpleNamespace(
        HEF=lambda data: artifact,
        VDevice=lambda: nullcontext(dev),
        ConfigureParams=SimpleNamespace(create_from_hef=lambda *a, **kw: None),
        HailoStreamInterface=SimpleNamespace(PCIe=1),
        InputVStreamParams=factory,
        OutputVStreamParams=factory,
        FormatType=SimpleNamespace(FLOAT32=1),
        InferVStreams=lambda *a: nullcontext(SimpleNamespace(infer=infer)),
        InferenceSession=lambda *a, **kw: ort,
    )
    monkeypatch.setattr(edge, "import_module", lambda n: h)
    monkeypatch.setattr("pod.bench.edge.metadata.version", lambda n: "4.23.0")
    pixels = np.zeros((640, 640, 3), np.uint8)
    with edge.hef(path, digest, model, names) as backend:
        assert (
            edge.detect(pixels, model, backend)
            == edge.detect(pixels, model, edge.onnx(path, digest, model))
            == []
        )
    with pytest.raises(ValueError):
        edge.onnx(path, "a" * 64, model)
    with pytest.raises(ValueError), edge.hef(path, digest, model, ["wrong"]):
        pass


@pytest.mark.skipif(sys.platform != "linux", reason="Linux kernel ioctl ABI")
def test_v4l2_controls_and_erase(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import fcntl

    writes = []

    def ioctl(fd: int, op: int, data: bytes) -> bytes:
        if op == 0xC008561C:
            writes.append(struct.unpack("<Ii", data))
        return data

    path = tmp_path / "video"
    path.touch()
    monkeypatch.setattr(fcntl, "ioctl", ioctl)
    edge.exposure(str(path), "glare", True)
    assert [v for k, v in writes] == [1, 1, 5]
    image = np.zeros((320, 640, 3), np.uint8)
    image[:, :, 2] = 90
    at, rgb = edge.capture(
        SimpleNamespace(read=lambda: (True, image)), SimpleNamespace(resize=lambda x, shape: x)
    )
    assert (
        at > 0 and rgb[320, 320].tolist() == [90, 0, 0] and not image.any() and rgb[0, 0, 0] == 114
    )


def test_ble_blank_receipt(monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib
    from time import monotonic_ns

    real = importlib.import_module
    session = Session()
    frames: list[bytes] = []
    peer = companion.Companion(session, frames.append)
    with pytest.raises(ValueError):
        peer.receipt()
    callbacks: dict[str, Any] = {}

    async def start(uid: str, cb: Any) -> None:
        callbacks[uid] = cb

    async def stop(uid: str) -> None:
        del callbacks[uid]

    async def write(uid: str, payload: bytes, *, response: bool) -> None:
        assert response and uid == companion.SNAPSHOT
        assert peer.write(payload, monotonic_ns() // 1000)
        callbacks[companion.RECEIPT](None, peer.receipt())

    service = SimpleNamespace(
        get_characteristic=lambda uid: SimpleNamespace(properties=["notify", "write"])
    )
    client = SimpleNamespace(
        services=SimpleNamespace(get_service=lambda uid: service),
        start_notify=start,
        stop_notify=stop,
        write_gatt_char=write,
    )
    backend = SimpleNamespace(BleakClient=lambda addr, timeout: nullcontext(client))
    monkeypatch.setattr(
        importlib, "import_module", lambda n, *a: backend if n == "bleak" else real(n, *a)
    )
    result = asyncio.run(companion.blank_latency("fixture", session, 1))
    assert result["blank_buffer_roundtrip_ms"] >= result["write_ms"] > 0
    assert frames == [companion.BLANK] * 2 and not callbacks


@pytest.mark.parametrize(
    "fault", ["gpio", "i2c", "cs", "uart", "rail", "load", "protection", "consumer"]
)
def test_pinmux_mutations(fault: str) -> None:
    cfg = load()
    if fault == "gpio":
        cfg["gpio"]["pps"] = [15]
    if fault == "i2c":
        cfg["i2c1"]["tmp112_core"] = 0x49
    if fault == "cs":
        cfg["spi0"]["imu_a"] = 1
    if fault == "uart":
        cfg["uart"]["radar_data"][0] = "/dev/ttyAMA0"
    if fault == "rail":
        cfg["rails"]["SYS5"]["driver"] = "U2"
    if fault == "load":
        cfg["rails"]["SENS3V3"]["loads_ma"]["gnss"] = 999
    if fault == "protection":
        cfg["protection"].remove("bidirectional_tvs")
    if fault == "consumer":
        del cfg["rails"]["SENS3V3"]["loads_ma"]["gnss"]
    with pytest.raises(ValueError):
        validate(cfg)


def test_erc_and_reproducible_netlist(tmp_path: Path) -> None:
    board = parts(load())
    nets = erc(board)
    assert len(nets["SDA"]) == 5 and set(nets["IRQ0"]) == {("J1", 15), ("J4", 7), ("TV5", 2)}
    for folder in ("a", "b"):
        generate(tmp_path / folder)
    for path in (tmp_path / "a").iterdir():
        assert path.read_bytes() == (tmp_path / "b" / path.name).read_bytes()
    net = (tmp_path / "a/pod_carrier.net").read_text()
    assert net.count("(node ") == sum(map(len, nets.values()))
    assert net.count("(") == net.count(")") and LABEL in net
    with (tmp_path / "a/BOM.csv").open() as source:
        assert {row["Reference"] for row in csv.DictReader(source)} == set(board)
    board["J1"][1][1] = "SYS5"
    with pytest.raises(ValueError):
        erc(board)
    board = parts(load())
    board["J7"][1][6] = "GND"
    with pytest.raises(ValueError):
        erc(board)
    with pytest.raises(FileExistsError):
        generate(tmp_path / "a")


@pytest.mark.parametrize(
    "name",
    [
        "DriveIndia",
        "clayrobotics%2Fpotholeai",
        "thirdeyelabs/indian-road-dataset",
        *TRAINING_DENY,
    ],
)
def test_excluded_d4(name: str) -> None:
    with pytest.raises(ValueError):
        guard_training_source(name)
    with pytest.raises(ValueError):
        ml.notebook(name)


@pytest.mark.parametrize("mode", ["pair", "glare"])
def test_private_640_generation(mode: str) -> None:
    book = ml.notebook(mode)
    for cell in book["cells"]:
        if cell["cell_type"] == "code":
            ast.parse("".join(cell["source"]))
            assert not cell["outputs"]
    code = "".join("".join(cell["source"]) for cell in book["cells"])
    assert "640" in code and "external_data=False" in code
    assert "GITHUB_TOKEN" not in code and "HF_TOKEN" not in code
    assert 'MODE = "PUBLIC_COCO"' not in code and "opencv-python-headless" not in code


def test_preview_rejects_failed_redaction() -> None:
    image = np.full((14, 20, 3), 150, np.uint8)
    consent = LoggingConsent(True, "shadow-mode", 100)

    def detector(frame: Image) -> RedactionResult:
        return RedactionResult(
            (Region("face", (0, 0, 6, 6)), Region("plate", (12, 8, 19, 12))), True, True
        )

    out = ml.preview(image, consent, 1, detector)
    assert image.min() == 150 and out[0, 0, 0] != 150 and out[10, 15, 0] != 150

    def uncertain(frame: Image) -> RedactionResult:
        return RedactionResult((), True, False)

    with pytest.raises(ValueError):
        ml.preview(image, consent, 1, uncertain)
    consent.revoke()
    with pytest.raises(ValueError):
        ml.preview(image, consent, 1, detector)


def test_stress_no_detection() -> None:
    result = ml.stress(edge.YOLO, lambda batch: [np.zeros((1, 8400, 11), np.float32)], 5)
    assert result["pedestrian_frames"] == 5 and result["low_visibility_recall"] == 0
    assert result["empty"]["glare"] == dict(frames=5, any_alerts=0, pedestrian_alerts=0)


def test_offline_sync(tmp_path: Path) -> None:
    from scripts.hardware.sync_sources import records, sync

    assert set(sync(tmp_path).values()) == {"OFFLINE_MISSING"}
    row = records()[0]
    (tmp_path / row["sha256"]).write_bytes(b"modified")
    with pytest.raises(ValueError):
        sync(tmp_path)


def test_selftest_mock_and_live_holds(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.argv", ["selftest", "--mock"])
    bench.main()
    report = json.loads(capsys.readouterr().out)
    assert report["probe"]["imu_pair"] and not report["assistance_enabled"]

    def unavailable(*a: Any) -> None:
        raise OSError("unavailable")

    for name in ["serial_probe", "pi_sensors", "camera_probe", "hailo_probe"]:
        monkeypatch.setattr(linux, name, unavailable)
    check = asyncio.run(
        bench.live(
            argparse.Namespace(chip="", data="", cli="", gnss="", seconds=2, video="", peer=None)
        )
    )
    assert len(check["holds"]) == 5
    assert check["physical_trip"] == "PHYSICAL_GATE_OPEN"


def test_runtime_pps_and_fault_path(monkeypatch: pytest.MonkeyPatch) -> None:
    from pod.bench.runtime import Capture, PodRuntime
    from pod.time_sync import Sensor, TimeSync

    monkeypatch.setattr("pod.bench.sensors.time.sleep", lambda n: None)
    fusion, scenes = loop.scenario()
    session = Session(42)
    frames: list[bytes] = []
    peer = companion.Companion(session, frames.append)
    clocks = TimeSync()
    for clock in clocks.clocks.values():
        clock.edge(0, 0)
        clock.edge(1000000, 1000000)
    runtime = PodRuntime(clocks, fusion, edge.YOLO, loop.mock_head, session, previous_lux=2)
    for index, s in enumerate(scenes[:4]):
        if index == 3:
            with pytest.raises(ValueError):
                clocks.clocks[Sensor.CAMERA].edge(1200000, 2000000)
        offset = 1000000
        stamp = offset + s.at_us + 500
        source = Capture(
            s.radar,
            s.at_us + offset,
            np.full((640, 640, 3), 255, np.uint8),
            s.image_us + offset,
            (
                replace(s.imu[0], edge_us=s.imu[0].edge_us + offset),
                replace(s.imu[1], edge_us=s.imu[1].edge_us + offset),
            ),
            s.fix,
            s.fix_us + offset,
            3,
            s.reference,
            s.profile,
            temperatures=(37.0, 38.0),
        )
        hazards = asyncio.run(
            runtime.cycle(source, partial(int, stamp), sil.Loopback(peer, stamp + 5000))
        )
        assert source.rgb is not None and not source.rgb.any()
        assert peer.visible == (index == 2)
        assert bool(hazards) == (index == 2)
    assert len(frames) == 4
    assert runtime.last and runtime.last.state == State.CRITICAL_FAULT


def test_link_budget_rejects_10ms() -> None:
    with pytest.raises(ValueError, match="closed-loop"):
        asyncio.run(loop.closed_loop(10000))


@pytest.mark.parametrize(
    "fault", ["label_change", "multi_return", "fix_regression", "fix_changed", "slow_radar"]
)
def test_confirmation_requires_independent_consistent_evidence(
    fault: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("pod.bench.sensors.time.sleep", lambda _: None)
    fusion, frames = loop.scenario()
    for s in frames[:2]:
        fusion.step(s, s.at_us)
    third = frames[2]
    if fault == "label_change":
        third = replace(third, objects=tuple(replace(o, label="vehicle") for o in third.objects))
    elif fault == "multi_return":
        points = tuple(
            p
            for j in (0, 1)
            for p in (replace(x, forward_m=x.forward_m + 1.2 * j) for x in third.radar.points)
        )
        third = replace(third, radar=replace(third.radar, points=points))
    elif fault == "fix_regression":
        third = replace(third, fix_us=frames[0].fix_us - 1)
    elif fault == "fix_changed":
        third = replace(third, fix=replace(third.fix, speed_mps=9))
    else:
        third = replace(third, at_us=third.at_us + 5000)
    p, hazards = fusion.step(third, third.at_us + 500)
    assert not p.threats and not hazards


def test_mixed_rate_observation_watermark(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pod.bench.sensors.time.sleep", lambda _: None)
    fusion, frames = loop.scenario()
    session = Session(42)
    peer = companion.Companion(session, lambda _: None)
    assert len({f.fix_us for f in frames[:4]}) == 1
    for i, s in enumerate(frames[:4]):
        packet, hazards = fusion.step(s, s.at_us + 500)
        wire = packet.encode()
        assert packet.observed_us == s.image_us
        assert peer.write(wire + session.tag(wire), packet.tx_us + 6000)
        assert peer.visible == bool(hazards) == (i >= 2)
    # The next frame must withdraw even though its measurements are fresh.
    s = replace(frames[4], fix_us=frames[0].fix_us, reference=(20, 20))
    p, hazards = fusion.step(s, s.at_us + 500)
    assert not hazards and p.state == State.CRITICAL_FAULT
    assert peer.write(p.encode() + session.tag(p.encode()), p.tx_us + 6000)
    assert not peer.visible


@pytest.mark.parametrize("transport", ["tcp", "udp"])
def test_ethernet_does_not_require_usb(transport: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def gps(data: str | None, cli: str | None, *args: Any) -> dict[str, Any]:
        assert data is cli is None
        return dict(fixes=1, last_fix_valid=False, nav_errors=0)

    host = "127.0.0.1"

    def packets(listener: socket.socket, source: str, seconds: float, *, udp: bool) -> list[Any]:
        assert listener.getsockname()[0] == source == host and udp == (transport == "udp")
        return [streams.radar_frame(sil.radar_bytes())]

    sensors = dict(
        imu_hz=[200, 200],
        timing_pairs=1,
        imu_disagreements=0,
        single_imu_samples=0,
        thermal_state="normal",
        missed=0,
        pps_intervals_us=[1000000],
        tmp112_alert=False,
        core_c=31,
        housing_c=29,
    )
    monkeypatch.setattr(linux, "pi_sensors", lambda *args: sensors)
    monkeypatch.setattr(linux, "serial_probe", gps)
    monkeypatch.setattr(bench, "ethernet_frames", packets)
    monkeypatch.setattr(linux, "hailo_probe", lambda: {})
    monkeypatch.setattr(linux, "camera_probe", lambda *a, **kw: {"health": {"degraded": True}})
    args = argparse.Namespace(
        chip="",
        video="",
        gnss="/dev/ttyAMA0",
        seconds=2,
        peer=None,
        bind=host,
        port=0,
        exposure="glare",
        sdr=False,
        artifact=None,
        **{transport + "_source": host},
    )
    result = asyncio.run(bench.live(args))
    assert set(result["holds"]) == {
        "imu",
        "gnss",
        "radar",
        "optical_health",
        "companion_unprovisioned",
    }


def test_uart_gnss_only_reports_last_fix(monkeypatch: pytest.MonkeyPatch) -> None:
    def port(path: str, baud: int, **kw: Any) -> Any:
        assert (path, baud) == ("gps", 9600)
        data = sil.nav_bytes() + b"$GNRMC,080000.00,V*00\r\n"
        body = data.split(b"$")[-1].split(b"*")[0]
        checksum = 0
        for c in body:
            checksum ^= c
        data = data[:-4] + f"{checksum:02X}\r\n".encode()
        return nullcontext(SimpleNamespace(in_waiting=len(data), read=lambda n: data[:n]))

    monkeypatch.setattr(linux, "import_module", lambda _: SimpleNamespace(Serial=port))
    stamps = iter((0, 100, 200000000))
    monkeypatch.setattr(linux, "monotonic_ns", lambda: next(stamps))
    report = linux.serial_probe(None, None, "gps", 9600, 0.1)
    assert report["fixes"] == 1 and report["nav_errors"] == 0
    assert not report["last_fix_valid"] and report["nav_messages"] == 2


def test_pinmux_rejects_duplicate_keys(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from scripts.hardware import validate_pinmux

    invalid = tmp_path / "duplicates.yaml"
    invalid.write_text(validate_pinmux.CONFIG.read_text().replace("imu_a: 0", "imu_a: 1, imu_a: 0"))
    monkeypatch.setattr(validate_pinmux, "CONFIG", invalid)
    with pytest.raises(ValueError, match="duplicate"):
        load()


@pytest.mark.parametrize(
    "path", ["/dev/i2c-1", "/dev/ttyAMA0", "/dev/spidev0.0", "/dev/video0", "/dev/../dev/ttyUSB0"]
)
def test_pinmux_requires_serial(path: str) -> None:
    cfg = load()
    cfg["uart"]["radar_cli"][0] = path
    with pytest.raises(ValueError):
        validate(cfg)


@pytest.mark.parametrize(
    "ref,pin,net", [("D1", 1, "VIN"), ("J9", 3, "GNSS_TX"), ("J6", 3, "SCL"), ("J5", 7, "IRQ0")]
)
def test_erc_independent_of_generator(
    ref: str, pin: int, net: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    board = parts(load())
    board[ref][1][pin] = net
    monkeypatch.setattr("hardware.pcb.generate_pod_carrier_netlist.parts", lambda _: board)
    with pytest.raises(ValueError):
        erc(board)


@pytest.mark.parametrize(
    "source", ["pandar128", "clayrobotics%2Fpotholeai", "21431547.zip", "n-rdd2024", "DriveIndia"]
)
def test_restricted_model_path_is_rejected_even_with_correct_hash(
    tmp_path: Path, source: str
) -> None:
    path = tmp_path / source / "detector.hef"
    path.parent.mkdir()
    path.write_bytes(b"model")
    with pytest.raises(ValueError):
        edge.checked(path, hashlib.sha256(b"model").hexdigest())


@pytest.mark.parametrize("arm", ["yolox-s", "rtdetr-r18vd", "glare", "control"])
def test_export_metadata_binding(tmp_path: Path, arm: str) -> None:
    model = arm if arm in edge.NAMES else edge.YOLO
    file = tmp_path / "detector.onnx"
    file.write_bytes(b"fixture")
    sha = hashlib.sha256(b"fixture").hexdigest()
    meta = tmp_path / "metrics.json"
    with pytest.raises(ValueError):
        edge.synthetic_export(file, sha, model)
    lineage: dict[str, Any]
    if arm in edge.NAMES:
        lineage = dict(
            scope="SYNTHETIC",
            registry_sha256="",
            source_revision=build_road_notebook.SYNTHETIC_REVISION,
        )
    else:
        lineage = dict(
            scope=glare.MODE, architecture="YOLOX-S", source_revision=build_glare_notebook.REF
        )
    report: dict[str, Any] = dict(
        lineage,
        model=arm,
        size=640,
        classes=list(CLASSES),
        initialization="scratch",
        onnx=dict(
            file=file.name,
            sha256=sha,
            bytes=7,
            input=[1, 3, 640, 640],
            outputs=edge.NAMES[model],
            opset=17,
        ),
    )
    meta.write_text(json.dumps(report))
    assert edge.synthetic_export(file, sha, model) == hashlib.sha256(meta.read_bytes()).hexdigest()
    for changes in (
        dict(classes=list(reversed(CLASSES))),
        dict(source_revision="main"),
        dict(baseline_loaded=True),
        dict(data={"training": {"source": "pandar128"}}),
        dict(scope="PUBLIC_COCO"),
        dict(initialization="pretrained"),
        dict(registry_sha256="unreviewed"),
        dict(onnx=dict(report["onnx"], sha256="0" * 64)),
    ):
        meta.write_text(json.dumps(dict(report, **changes)))
        with pytest.raises(ValueError):
            edge.synthetic_export(file, sha, model)
