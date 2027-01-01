"""Safety regressions at the board, firmware, link and offline review boundaries."""

import hashlib
import json
import os
import shutil
import struct
import subprocess
from collections.abc import Generator
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from pod.bench.companion import BLANK, Companion
from pod.bench.day1 import offline_navigation
from pod.bench.loop import scenario
from pod.bench.radar import write_commands
from pod.bench.sensors import Icm42688
from pod.bench.sil import SpiFixture
from pod.radar_fmcw import BlockageMonitor
from pod.telemetry.incident_ring_buffer import Event, IncidentRing
from protocol.hazard_packet import HazardPacket, Kind, State, Threat
from protocol.link_transport import RegulatoryComplianceError, Session, guard_vehicle_link
from scripts.hardware.validate_radar_profiles import template


def test_board_rf_overrides_must_be_complete_and_legal() -> None:
    cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not cc:
        pytest.skip("C11 compiler unavailable")
    profile = [
        "RV_START_MHZ=77000",
        "RV_END_MHZ=81000",
        "RV_MEAN_DBM10=500",
        "RV_PEAK_DBM10=550",
        "RV_OOB_DBM10=-300",
    ]
    for overrides, valid in [
        (profile, True),
        ([profile[2]], False),
        (["RV_START_MHZ=76999", *profile[1:]], False),
        ([*profile[:2], "RV_MEAN_DBM10=501", *profile[3:]], False),
    ]:
        result = subprocess.run(
            [
                cc,
                "-std=c11",
                "-fsyntax-only",
                "-Iprotocol",
                "-x",
                "c",
                *("-D" + arg for arg in overrides),
                "-",
            ],
            input=b'#include "field_guard.h"\n',
            capture_output=True,
            check=False,
        )
        assert (result.returncode == 0) is valid, result.stderr
        if not valid:
            assert b"RF-001" in result.stderr


@pytest.mark.parametrize(
    "extra",
    [
        "sensorStart",
        "otherCfg 1",
        "adcCfg 2 nan",
        "flushCfg\r",
        "chirpCfg 0 0 0 1 0 0 0 1",
        "adcCfg 2 ０",
        "adcCfg 2 0\x00",
    ],
)
def test_preflight_entire_cli_before_io(extra: str) -> None:
    board = Mock()
    with pytest.raises(ValueError):
        write_commands(board, [*template("highway_long_range_150m"), extra])
    board.write.assert_not_called()


def test_host_numeric_extensions_do_not_reach_ti_cli() -> None:
    board = Mock()
    rows = template("monsoon_wet_clutter")
    rows[6] = rows[6].replace("77.1", "7_7.1")
    with pytest.raises(ValueError):
        write_commands(board, rows)
    board.write.assert_not_called()


def test_clocked_spi_arm_after_pairing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pod.bench.sensors.time.sleep", lambda _: None)
    spi = SpiFixture()
    sensor = Icm42688(spi)
    sensor.configure(clkin_khz=32.0)
    assert spi.regs[0x76] == 0 and spi.regs[0x7B] & 6 == 4
    assert spi.regs[0x4D] & 4 and spi.regs[0x4C] == 0x30
    assert spi.regs[0x4F:0x51] == bytes([7, 7]) and spi.regs[0x5F] == 0x17
    assert spi.regs[0x16] == 0
    with pytest.raises(ValueError, match="not armed"):
        sensor.sample(0)
    with pytest.raises(ValueError, match="reconfigure"):
        sensor.configure()
    sensor.start_fifo()
    assert spi.regs[0x16] == 0x40
    spi.regs[46:48] = bytes([0, 20])
    spi.regs[48:68] = struct.pack(">B7hH3B", 0x78, 0, 0, 2048, 0, 0, 0, 0, 63000, 0, 0, 0)
    assert sensor.sample(0).accel_mps2[2] == pytest.approx(9.80665)
    struct.pack_into(">H", spi.regs, 63, (63000 + 4883) % 65536)
    assert sensor.sample(5000).edge_us == 5000
    spi.regs[47] = 40
    with pytest.raises(ValueError):
        sensor.sample(10000)


def test_maintenance_requires_distinct_consecutive_frames_across_wrap() -> None:
    monitor = BlockageMonitor()
    for t, ident in [
        (0, 0xFFFFFFFD),
        (25000, 0xFFFFFFFD),
        (49998, 0xFFFFFFFE),
        (75002, 0xFFFFFFFF),
    ]:
        monitor.observe(t, 4, 0, False, frame_id=ident)
        assert monitor.events == 0
    assert monitor.observe(100000, 4, 0, False, frame_id=0)
    assert monitor.events == 1
    assert monitor.observe(125000, 0, 0, False, frame_id=0)
    assert monitor.active and monitor.untrusted


@pytest.mark.parametrize("fault", ["noise", "interference", "repeat", "no_reference"])
def test_wet_recovery_excludes_untrusted_returns(fault: str) -> None:
    fusion, frames = scenario()
    s = frames[0]
    for i in range(17):
        invalid = 0 < i <= 8
        radar = replace(
            s.radar,
            frame_id=0 if invalid and fault == "repeat" else i,
            interference=invalid and fault == "interference",
        )
        sample = replace(
            s,
            radar=radar,
            at_us=s.at_us + i * 25000,
            reference=None if invalid and fault == "no_reference" else (20, 18 if not i else 20),
            noise_rise_db=2 if invalid and fault == "noise" else 0,
        )
        packet, _ = fusion.step(sample, sample.at_us + 100)
        if i < 16:
            assert fusion.wet.wet and not packet.threats
    assert not fusion.wet.wet


def test_broken_light_probe_locks_visual_only_until_watchdog() -> None:
    session = Session()
    pixels: list[bytes] = []
    sound: list[int] = []
    daylight = Mock(side_effect=[True, OSError(), OSError()])
    with pytest.raises(ValueError, match="audio"):
        Companion(session, pixels.append, z100_daylight=daylight)
    peer = Companion(session, pixels.append, z100_daylight=daylight, pwm=sound.append)
    for seq in (1, 2):
        tx = seq * 40000
        packet = HazardPacket(
            seq,
            tx,
            State.NOMINAL_FUSION,
            threats=(Threat(Kind.FCW, 99, 20, 110, 1000, 1100),),
            session_id=session.session_id,
            observed_us=tx,
        )
        data = packet.encode()
        assert peer.consume(data, session.tag(data), tx + 100)
        assert peer.visible == (seq == 1)
        peer.tick(tx + 200)
        assert pixels[-1] == BLANK and sound[-1] == 2000
    peer.tick(230001)
    assert sound[-1] == 0 and not peer.accepted


def test_reviewed_route_subset_only(tmp_path: Path) -> None:
    assert not offline_navigation({}).landmarks
    path = tmp_path / "test.json"
    path.write_bytes(b"[[0,0]]")
    cfg = {
        "nh_blackspots": str(path),
        "nh_blackspots_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    with pytest.raises(ValueError):
        offline_navigation(cfg)
    reviewed = dict(**cfg, nh_blackspots_reviewed=True)
    assert offline_navigation(reviewed).lookup(0, 0) == ("nh_blackspot",)
    for bad in [b"[[true,0]]", b"[[91,0]]", b"[[0,0,0]]", b"[[NaN,0]]"]:
        path.write_bytes(bad)
        with pytest.raises(ValueError):
            offline_navigation(reviewed)
        with pytest.raises(ValueError):
            offline_navigation(
                {**reviewed, "nh_blackspots_sha256": hashlib.sha256(bad).hexdigest()}
            )


def test_full_60s_ciphertext_fits_both_schema_and_reader() -> None:
    ring = IncidentRing(os.urandom(32), authorised=True)
    v = 1.2345678901234567e-100
    for i in range(3000):
        ring.append(
            Event(i * 20000, v, -v, ((v, -v, v),) * 4, "CAL_DEGRADED", 2 if i == 2999 else 0, False)
        )
    assert ring.snapshot is not None
    wire = ring.envelope(ring.snapshot)
    schema = json.loads(Path("pod/telemetry/incident.schema.json").read_text())
    assert (
        4000000
        < len(json.loads(wire)["snapshot_hex"])
        <= schema["properties"]["snapshot_hex"]["maxLength"]
    )
    assert ring.report(wire)["duration_ms"] == 59980


def test_boolean_is_not_vlp_power_evidence() -> None:
    with pytest.raises(RegulatoryComplianceError):
        guard_vehicle_link(5180, outdoor_vlp=True, eirp_dbm=14, psd_dbm_mhz=True)


def test_fast_uart_reconnect_uses_reviewed_data_rate(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import MagicMock

    from pod.bench.recovery import radar_service
    from pod.bench.sil import radar_bytes

    driver = MagicMock()
    port = driver.Serial.return_value.__enter__.return_value
    port.in_waiting = len(radar_bytes(1))
    port.read.return_value = radar_bytes(1)
    monkeypatch.setattr("pod.bench.platform_io.linux_driver", lambda name: driver)
    stream = radar_service(path="data", withdraw=lambda: None, stopped=lambda: False)
    assert next(stream).frame_id == 1
    assert isinstance(stream, Generator)
    stream.close()
    driver.Serial.assert_called_once_with("data", 3125000, timeout=0.1, exclusive=True)
    with pytest.raises(ValueError):
        next(
            radar_service(
                path="data", radar_baud=9600, withdraw=lambda: None, stopped=lambda: False
            )
        )
