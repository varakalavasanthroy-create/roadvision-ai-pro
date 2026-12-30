"""Physical interfaces exercised without boards, vendor software, RF or model files."""

import asyncio
import json
import math
import struct
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from pod.bench import companion as ble
from pod.bench import linux, sensors, sil
from pod.bench.streams import Navigation, RadarStream, radar_frame
from protocol.hazard_packet import HazardPacket, Kind, State, Threat, Weather
from protocol.link_transport import Session
from scripts.run10g_kaggle import compare, stage


def test_rehearsal() -> None:
    report = asyncio.run(sil.exercise())
    assert report["radar_frames"] == 4 and report["gnss_speed"] == 10
    assert (
        report["radar_wet_degraded"]
        and report["peripheral_test"]
        and report["blank_after_withdrawal"]
    )
    assert report["tmp_c"] == [38, 39] and report["imu_pair"] and not report["clock_locked"]
    assert "glare" in report["optical_faults"]


def test_serial_sync_and_counters() -> None:
    data = b"junk" + sil.radar_bytes() + sil.radar_bytes() + sil.radar_bytes(3)
    parser = RadarStream()
    out = [f for v in data for f in parser.feed(bytes([v]))]
    assert [f.frame_id for f in out] == [1, 3] and (parser.gaps, parser.rejected) == (1, 1)
    p = out[0].points[0]
    assert (p.range_m, p.azimuth_deg, p.closing_mps, p.noise_db, p.snr_db) == (20, 0, 10, 10, 20)
    assert not parser.feed(bytes(65536)) and len(parser.buffer) < 8
    with pytest.raises(ValueError):
        parser.feed(bytes(65537))


@pytest.mark.parametrize(
    "pos,value",
    [(0, 2), (12, 2), (28, 4000), (32, 90), (36, 1), (44, 99), (48, 0x7F800000), (64, 1), (68, 8)],
)
def test_bad_tlv_resync(pos: int, value: int) -> None:
    bad = bytearray(sil.radar_bytes())
    struct.pack_into("<I", bad, pos, value)
    with pytest.raises(ValueError):
        radar_frame(bytes(bad))
    assert [f.frame_id for f in RadarStream().feed(bytes(bad) + sil.radar_bytes(2))] == [2]


def test_ubx_fragment_invalid_checksum_then_valid() -> None:
    nav = Navigation()
    damaged = bytearray(sil.nav_bytes())
    damaged[-1] ^= 1
    wire = bytes(damaged) + sil.nav_bytes()
    fixes = [v for i in range(0, len(wire), 3) for v in nav.feed(wire[i : i + 3])]
    assert nav.rejected == 1 and len(fixes) == 1 and fixes[0].valid and fixes[0].speed_mps == 10
    assert not hasattr(fixes[0], "latitude")


def test_i2c_endian_and_faults() -> None:
    bus = sil.I2cFixture()
    bus.words[0x48, 0] = [0xFF, 0x80]
    assert sensors.contact_c(bus, 0x48) == -0.5
    bus.words[0x48, 1] = [0x61, 0xA0]
    with pytest.raises(ValueError):
        sensors.contact_c(bus, 0x48)
    bus.words[0x49, 0] = [1]
    with pytest.raises(OSError):
        sensors.contact_c(bus, 0x49)
    sensors.start_light(bus)
    assert sensors.light_lux(bus) == pytest.approx(57.6)
    bus.words[0x10, 4] = [255, 255]
    with pytest.raises(ValueError):
        sensors.light_lux(bus)


def test_dual_spi_alignment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pod.bench.sensors.time.sleep", lambda t: None)
    dev = sil.SpiFixture()
    imu = sensors.Icm42688(dev)
    imu.configure()
    assert dev.regs[0x4F] == dev.regs[0x50] == 0x47 and dev.regs[0x65] == 8
    first = imu.sample(10000)
    assert first.accel_mps2 == pytest.approx((0.0, 0.0, 9.80665))
    assert first.gyro_rads[2] == pytest.approx(math.radians(500 * 100 / 32768))
    with pytest.raises(ValueError):
        imu.sample(9999)
    other = sensors.Icm42688(sil.SpiFixture())
    b = other.sample(10999)
    assert sensors.pair_ok(first, b, 20000)
    assert not sensors.pair_ok(first, b, 20001)
    assert not sensors.pair_ok(first, other.sample(11000), 15000)
    dev.regs[0x2D] = 0
    with pytest.raises(ValueError):
        imu.sample(15000)
    dev.regs[0x75] = 0
    with pytest.raises(OSError):
        imu.configure()


def snapshot(session: Session, seq: int, wet: bool = False) -> HazardPacket:
    return HazardPacket(
        seq,
        seq * 40000,
        State.NOMINAL_FUSION,
        Weather.WET_RADOME if wet else Weather.CLEAR,
        (Threat(Kind.FCW, 99, -600, 120, 400, 1000),),
        session_id=session.session_id,
        observed_us=seq * 40000,
    )


def test_companion_misses_replays_and_timeout() -> None:
    session = Session()
    frames: list[bytes] = []
    peer = ble.Companion(session, frames.append)

    def message(i: int, wet: bool = False) -> bytes:
        wire = snapshot(session, i, wet).encode()
        return wire + session.tag(wire)

    assert peer.write(message(1), 40500) and bool(peer.visible)
    image = np.unpackbits(np.frombuffer(frames[-1], np.uint8)).reshape(480, 640)
    y, x = np.nonzero(image)
    assert len(x) == 58 and np.all((y - 240) ** 2 + (x - 320) ** 2 > (5 * ble.PX_PER_DEG) ** 2)
    peer.tick(190000)
    assert bool(peer.visible)
    peer.tick(190001)
    assert not bool(peer.visible) and frames[-1] == ble.BLANK
    assert peer.write(message(5), 200010)
    assert not peer.write(message(5), 200011) and frames[-1] == ble.BLANK
    assert not peer.write(message(6)[:-1], 240001)
    assert not peer.write(message(6)[:64] + bytes(32), 240002)
    assert peer.write(message(6, True), 240003) and not bool(peer.visible)
    assert peer.write(message(7), 280000) and bool(peer.visible)
    peer.tick(280001, connected=False)
    assert not bool(peer.visible)
    with pytest.raises(ValueError, match="blank"):
        asyncio.run(ble.withdraw("fixture", session, snapshot(session, 8)))


def test_camera_and_accelerator(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = np.full((24, 32, 3), 255, dtype=np.uint8)
    release = []
    camera = SimpleNamespace(
        isOpened=lambda: True, read=lambda: (True, raw), release=lambda: release.append(True)
    )
    cv = SimpleNamespace(
        VideoCapture=lambda p, v: camera,
        CAP_V4L2=1,
        COLOR_BGR2GRAY=2,
        cvtColor=lambda frame, f: frame[:, :, 0].copy(),
    )
    monkeypatch.setattr(linux, "import_module", lambda mod: cv)
    result = linux.camera_probe("/dev/video0", 1)
    assert release and not raw.any() and not result["exposure_midpoint_valid"]
    assert "glare" in result["health"]["reasons"]
    monkeypatch.setattr(
        linux, "run", lambda *a, **kw: SimpleNamespace(stdout="Device Architecture: HAILO8L")
    )
    assert linux.hailo_probe()["model_loaded"] is False
    monkeypatch.setattr(linux, "run", lambda *a, **kw: SimpleNamespace(stdout="HAILO10H"))
    with pytest.raises(ValueError):
        linux.hailo_probe()


def test_kaggle_private_staging(tmp_path: Path) -> None:
    folder = tmp_path / "job"
    stage(folder, "fixture")
    meta = json.loads((folder / "kernel-metadata.json").read_bytes())
    assert meta["is_private"] and meta["enable_gpu"] and meta["enable_internet"]
    assert all(not v for k, v in meta.items() if k.endswith("_sources"))
    assert {p.name for p in folder.iterdir()} == {meta["code_file"], "kernel-metadata.json"}
    with pytest.raises(FileExistsError):
        stage(folder, "fixture")


def test_kaggle_compare_rejects_partial_runs() -> None:
    mode = "SYNTHETIC_GLARE_ONLY"
    splits = {
        k: dict(per_class=v)
        for k, v in zip(("train", "calibration", "evaluation"), (180, 30, 120), strict=True)
    }
    audit: dict[str, Any] = dict(
        mode=mode, public_images=0, baseline_loaded=False, splits=splits, training={}
    )
    report: dict[str, Any] = dict(
        models={},
        scope=mode,
        release="EXPERIMENTAL_ONLY",
        run_sha256="fixture",
        baseline_loaded=False,
    )
    for i, name in enumerate(("control", "glare")):
        train = dict(
            positives_sha256="shared",
            sha256=name,
            empty_condition=("clear", "glare")[i],
            unique_frames=1260,
            empty_frames=180,
        )
        audit["training"][name] = train
        people = {
            k: dict(frames=24, hits=10 + i) for k in ("clear", "fog", "rain", "night", "glare")
        }
        diag = dict(
            confidence=0.25,
            iou=0.5,
            pedestrian=people,
            pedestrian_hits=50 + i * 5,
            pedestrian_frames=120,
            empty=dict(glare=dict(frames=120, any_alerts=7 - i, pedestrian_alerts=4 - i)),
        )
        report["models"][name] = dict(
            model=name,
            device="cuda",
            gpu="Tesla T4",
            gpu_index=str(i),
            architecture="YOLOX-S",
            epochs=24,
            initialization="scratch",
            initial_sha256="same",
            scope=mode,
            test=dict(diagnostics=diag),
            data=dict(splits, train=train),
            run_sha256="fixture",
            onnx={},
        )
    delta = compare(report, audit)["glare_minus_control"]
    assert delta["hits"] == 5 and delta["empty_glare_alerts"] == -1
    diag["pedestrian_frames"] = 5
    with pytest.raises(ValueError):
        compare(report, audit)
    diag["pedestrian_frames"] = 120
    report["models"]["control"]["device"] = "cpu"
    with pytest.raises(ValueError):
        compare(report, audit)


def test_real_probe_contracts_with_mock_transports(monkeypatch: pytest.MonkeyPatch) -> None:
    from contextlib import nullcontext

    rates: dict[str, int] = {}

    def port(path: str, rate: int, **kwargs: Any) -> Any:
        rates[path] = rate
        data = {"cli": b"banner", "gps": sil.nav_bytes(), "points": sil.radar_bytes()}[path]
        return nullcontext(SimpleNamespace(in_waiting=len(data), read=lambda n: data[:n]))

    def set_clock(*times: int) -> None:
        stamps = iter(times)
        monkeypatch.setattr(linux, "monotonic_ns", lambda: next(stamps))

    set_clock(0, 10, 200000000)
    monkeypatch.setattr(linux, "import_module", lambda mod: SimpleNamespace(Serial=port))
    result = linux.serial_probe("points", "cli", "gps", 9600, 0.1)
    assert rates == dict(points=921600, cli=115200, gps=9600)
    assert result["radar_frames"] == result["fixes"] == 1
    assert not result["clock_locked"] and not result["chirp_timing_qualified"]
    with pytest.raises(ValueError):
        linux.serial_probe("same", "same", "gps", 9600, 0.1)

    opened: list[tuple[int, int]] = []
    closed = []

    class Device(sil.SpiFixture):
        def open(self, bus: int, ce: int) -> None:
            opened.append((bus, ce))

        def close(self) -> None:
            closed.append(1)

    def request(chip: str, consumer: str, config: dict[tuple[int, ...], Any]) -> Any:
        assert chip == "/dev/gpiochip0" and set(config) == {(22, 23, 18), (24, 25)}
        events = [
            SimpleNamespace(line_offset=p, global_seqno=i, timestamp_ns=t * 1000)
            for i, p, t in ((1, 18, 5000), (2, 22, 5110), (3, 23, 5120), (5, 24, 5130))
        ]
        return nullcontext(
            SimpleNamespace(
                get_value=lambda p: 1,
                wait_edge_events=lambda timeout: True,
                read_edge_events=lambda: events,
            )
        )

    modules = {
        "gpiod": SimpleNamespace(request_lines=request, LineSettings=lambda **kw: kw),
        "gpiod.line": SimpleNamespace(
            Edge=SimpleNamespace(RISING=1, FALLING=2),
            Direction=SimpleNamespace(INPUT=1),
            Clock=SimpleNamespace(MONOTONIC=1),
            Value=SimpleNamespace(INACTIVE=0),
        ),
        "smbus2": SimpleNamespace(SMBus=lambda n: nullcontext(sil.I2cFixture())),
        "spidev": SimpleNamespace(SpiDev=Device),
    }
    monkeypatch.setattr(linux, "import_module", modules.__getitem__)
    monkeypatch.setattr(linux, "sleep", lambda t: None)
    monkeypatch.setattr("pod.bench.sensors.time.sleep", lambda t: None)
    set_clock(0, 5000000, 5200000, 5300000, 5400000, 5500000, 5600000, 200000000, 200000000)
    aux = linux.pi_sensors("/dev/gpiochip0", 0.1)
    assert aux["missed"] == 1 and aux["tmp112_alert"] and aux["timing_pairs"] == 1
    assert aux["pps_edges"] == 1 and aux["imu_samples"] == [1, 1]
    assert opened == [(0, 0), (0, 1)] and len(closed) == 2


def test_bench_bleak_writes_only_to_companion(monkeypatch: pytest.MonkeyPatch) -> None:
    from contextlib import nullcontext
    from importlib import import_module

    session = Session()
    frames: list[bytes] = []
    peer = ble.Companion(session, frames.append)
    gatt = sil.Loopback(peer, 45000)
    service = SimpleNamespace(
        get_characteristic=lambda uid: (
            SimpleNamespace(properties=["write"]) if uid == ble.SNAPSHOT else None
        )
    )
    client = SimpleNamespace(
        services=SimpleNamespace(get_service=lambda uid: service if uid == ble.SERVICE else None),
        write_gatt_char=gatt.write_gatt_char,
    )
    backend = SimpleNamespace(BleakClient=lambda addr, timeout: nullcontext(client))
    monkeypatch.setattr(
        "importlib.import_module",
        lambda name, *a: backend if name == "bleak" else import_module(name, *a),
    )
    packet = HazardPacket(
        1, 40000, State.CRITICAL_FAULT, session_id=session.session_id, observed_us=40000
    )
    asyncio.run(ble.withdraw("paired fixture", session, packet))
    assert frames == [ble.BLANK, ble.BLANK]
    client.services = SimpleNamespace(get_service=lambda uid: None)
    with pytest.raises(ValueError, match="service"):
        asyncio.run(ble.withdraw("wrong device", session, packet))


def test_kaggle_submit_and_watch_mock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import hashlib
    import re

    from scripts import run10g_kaggle as launcher

    class Missing(Exception):
        response = SimpleNamespace(status_code=404)

    def missing(ref: str) -> None:
        raise Missing

    def push(path: str, acc: str) -> Any:
        assert acc == "NvidiaTeslaT4"
        assert json.loads((Path(path) / "kernel-metadata.json").read_bytes())["is_private"]
        return SimpleNamespace(error=None, versionNumber=1)

    api = SimpleNamespace(
        CONFIG_NAME_USER="user",
        config_values={"user": "fixture"},
        kernels_status=missing,
        kernels_push=push,
        kernels_list=lambda **kwargs: [],
    )
    ref = launcher.submit(api, tmp_path / "stage", "fixture")
    assert ref.endswith("/1")
    with pytest.raises(FileExistsError):
        launcher.submit(api, tmp_path / "stage", "fixture")
    api.kernels_list = lambda **kwargs: [SimpleNamespace(ref=ref)]
    with pytest.raises(ValueError, match="existing"):
        launcher.submit(api, tmp_path / "other", "fixture")
    assert not (tmp_path / "other").exists()

    def output(version: str, path: str, file_pattern: str, quiet: bool) -> None:
        assert (
            version == ref
            and quiet
            and not re.match(file_pattern, "roadvision_run10g/glare/best.safetensors")
        )
        base = Path(path) / "roadvision_run10g"
        base.mkdir()
        (Path(path) / "raw.log").write_text("do not retain")
        hashes = {}
        for name in ("comparison.json", "data_audit.json"):
            assert re.match(file_pattern, "roadvision_run10g/" + name)
            (base / name).write_bytes(b"{}")
            hashes[name] = hashlib.sha256(b"{}").hexdigest()
        (base / "sha256.json").write_text(json.dumps(hashes))

    states = iter(("QUEUED", "RUNNING", "COMPLETE"))
    api.kernels_status = lambda version: SimpleNamespace(status=SimpleNamespace(name=next(states)))
    api.kernels_logs = lambda version: (
        "sensitive other output control 4 loss 12.1 glare 3 loss 12.2"
    )
    api.kernels_output = output
    monkeypatch.setattr("time.sleep", lambda t: None)
    monkeypatch.setattr(launcher, "compare", lambda report, audit: {"mock": True})
    assert launcher.watch(api, ref, tmp_path / "report") == {"mock": True}
    console = capsys.readouterr().out
    assert '"control": 4' in console and '"glare": 3' in console and "sensitive" not in console
    assert len(list((tmp_path / "report").iterdir())) == 3 and not list(tmp_path.rglob("*.log"))
