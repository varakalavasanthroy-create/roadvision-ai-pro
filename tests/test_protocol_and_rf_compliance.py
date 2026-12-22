import os
import subprocess
from pathlib import Path
from struct import pack_into
from zlib import crc32

import pytest

from pod.radar_fmcw import ChirpProfile, radar_health, reject_near_field_clutter
from protocol.hazard_packet import HazardPacket, Kind, State, Threat, Weather
from protocol.link_transport import Bearer, Receiver, RegulatoryComplianceError, SimulatedLink

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def executable() -> Path:
    configured = os.environ.get("ROADVISION_C_TEST_EXE")
    if configured:
        path = Path(configured).resolve()
    else:
        file = "test_glasses_safety.exe" if os.name == "nt" else "test_glasses_safety"
        path = ROOT / "build" / "glasses" / file
    assert path.is_file(), f"compile the C suite before pytest: {path}"
    return path


def test_c_python_wire_roundtrip(executable: Path) -> None:
    packet = HazardPacket(
        2**32 - 1, 1_000_000, State.VISION_DEGRADED, Weather.FOG | Weather.OPTICAL_OBSCURATION,
        tuple(Threat(kind, 98, -800, 800, 2222, 3600) for kind in Kind),
    )
    c_wire = bytes.fromhex(subprocess.check_output([executable, "--emit"], text=True))
    assert HazardPacket.decode(c_wire) == packet
    assert packet.encode() == c_wire
    second = HazardPacket(2, 2**52, State.RADAR_BLOCKED, Weather.WET_RADOME,
                          (Threat(Kind.SIGN, 100, 18000, 65535, -32768, 65535),))
    second_wire = second.encode()
    assert subprocess.check_output(
        [executable, second_wire.hex()], text=True
    ).strip() == second_wire.hex()


@pytest.mark.parametrize("mode", ["crc", "reserved", "confidence", "azimuth", "weather", "size"])
def test_both_decoders_reject_noncanonical_packet(executable: Path, mode: str) -> None:
    wire = bytearray(HazardPacket(1, 10, State.VISION_DEGRADED, threats=(
        Threat(Kind.FCW, 99, 2, 92, 80, 500),
    )).encode())
    if mode == "size":
        wire.pop()
    elif mode == "crc":
        wire[10] ^= 16
    else:
        if mode == "reserved":
            wire[45] = 1
        elif mode == "confidence":
            wire[21] = 101
        elif mode == "azimuth":
            pack_into("<h", wire, 22, 18001)
        else:
            wire[6] = 0x80
        pack_into("<I", wire, 60, crc32(wire[:60]))
    with pytest.raises(ValueError):
        HazardPacket.decode(bytes(wire))
    assert subprocess.run([executable, wire.hex()], check=False).returncode == 2


@pytest.mark.parametrize("freq", [5915, 5925, 5945, 6185, 6425, 6435])
def test_lower_6ghz_occupied_band_block(freq: int) -> None:
    with pytest.raises(RegulatoryComplianceError, match="Lower 6 GHz"):
        SimulatedLink(wifi_center_mhz=freq)


@pytest.mark.parametrize("override", [
    {"start_ghz": 76.99}, {"start_ghz": 79.0}, {"bandwidth_ghz": 4.01},
    {"average_eirp_dbm": 50.1, "peak_eirp_dbm": 53}, {"peak_eirp_dbm": 55.1},
    {"peak_eirp_dbm": float("nan")}, {"unwanted_dbm_mhz": -29.9},
])
def test_regulatory_chirp_mask(override: dict[str, float]) -> None:
    with pytest.raises(RegulatoryComplianceError):
        ChirpProfile(**override)


def test_chirp_nominal_and_rain_diagnostics() -> None:
    assert ChirpProfile(77, 4, 50, 55, 80, -30).resolution_m == pytest.approx(0.0375, abs=5e-5)
    assert reject_near_field_clutter(2.5, 50, False)
    assert not reject_near_field_clutter(2.5, 50, True)
    assert radar_health(0, -2, True).wet_radome
    assert not radar_health(0, -7.9, True).blocked
    assert radar_health(0, -8, True).blocked


def test_heartbeat_watchdog_fallback_and_sequence_wrap() -> None:
    link, rx = SimulatedLink(), Receiver()
    first = HazardPacket(2**32 - 1, 100_000, State.NOMINAL_FUSION)
    delivery = link.transmit(first)
    assert delivery and delivery.bearer == Bearer.WIFI and rx.accept(delivery.wire, delivery.at_us)
    assert not rx.accept(delivery.wire, delivery.at_us)
    with pytest.raises(ValueError, match="heartbeat"):
        link.transmit(HazardPacket(0, 119_999, State.NOMINAL_FUSION))
    second = HazardPacket(0, 120_000, State.NOMINAL_FUSION)
    delivered = link.transmit(second, wifi=False)
    assert delivered and delivered.bearer == Bearer.BLE
    assert not rx.accept(delivered.wire, 119_999)
    assert rx.accept(delivered.wire, delivered.at_us)
    assert not rx.stale(second.tx_us + 150_000)
    assert rx.stale(second.tx_us + 150_001)
    third = HazardPacket(1, 140_000, State.NOMINAL_FUSION)
    assert link.transmit(third, ble=False, prefer_ble=True) is None
