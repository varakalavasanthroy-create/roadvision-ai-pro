import os
import subprocess
from dataclasses import replace
from pathlib import Path
from struct import pack_into
from zlib import crc32

import pytest

from pod.radar_fmcw import ChirpProfile, radar_health, reject_near_field_clutter
from protocol.hazard_packet import HazardPacket, Kind, State, Threat, Weather
from protocol.link_transport import (
    Bearer,
    Receiver,
    RegulatoryComplianceError,
    Session,
    SimulatedLink,
)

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
        2**32 - 1,
        1_000_000,
        State.VISION_DEGRADED,
        Weather.FOG | Weather.OPTICAL_OBSCURATION,
        tuple(
            Threat(kind, 98, -800, 800, 2222, 3600)
            for kind in (Kind.FCW, Kind.LANE, Kind.POTHOLE, Kind.SIGN)
        ),
        session_id=0x01020304,
        observed_us=1_000_000,
    )
    c_wire = bytes.fromhex(subprocess.check_output([executable, "--emit"], text=True))
    assert HazardPacket.decode(c_wire) == packet
    assert packet.encode() == c_wire
    assert c_wire.hex() == "0403020102110500ffffffff40420f00000000000162e0fc2003ae08100e0262e0fc2003ae08100e0362e0fc2003ae08100e0462e0fc2003ae08100e6fc29e3c"
    second = HazardPacket(2, 2**52, State.RADAR_BLOCKED, Weather.WET_RADOME,
                          (Threat(Kind.SIGN, 100, 18000, 65535, -32768, 65535),),
                          session_id=42, observed_us=2**52 - 9000)
    second_wire = second.encode()
    assert subprocess.check_output(
        [executable, second_wire.hex()], text=True
    ).strip() == second_wire.hex()


@pytest.mark.parametrize(
    "mode",
    [
        "crc",
        "reserved",
        "local_only",
        "confidence",
        "azimuth",
        "weather",
        "size",
        "session",
        "age",
        "version",
        "count",
    ],
)
def test_both_decoders_reject_noncanonical_packet(executable: Path, mode: str) -> None:
    wire = bytearray(HazardPacket(1, 10, State.VISION_DEGRADED, threats=(
        Threat(Kind.FCW, 99, 2, 92, 80, 500),
    ), session_id=42, observed_us=10).encode())
    if mode == "size":
        wire.pop()
    elif mode == "crc":
        wire[10] ^= 16
    else:
        if mode == "session":
            wire[:4] = bytes(4)
        elif mode == "age":
            wire[7] = 151
        elif mode == "version":
            wire[4] = 1
        elif mode == "count":
            wire[5] = 20
        elif mode == "reserved":
            wire[45] = 1
        elif mode == "local_only":
            wire[20] = 5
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


SESSION = 0x01020304
ALERT = (Threat(Kind.FCW, 100, 0, 100, 200, 500),)


def snapshot(seq: int, tx: int, *, observed: int | None = None,
             active: bool = False) -> HazardPacket:
    return HazardPacket(seq, tx, State.NOMINAL_FUSION, threats=ALERT if active else (),
                        session_id=SESSION, observed_us=tx if observed is None else observed)


def test_fixed_wire_vectors(executable: Path) -> None:
    vectors = [
        (snapshot(1, 1_000_000), "04030201020000000100000040420f0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000003102ed2b"),
        (snapshot(2, 2_000_000, observed=1_990_000, active=True),
         "040302010204000a0200000080841e0000000000016400006400c800f401000000000000000000000000000000000000000000000000000000000000f2252fa8"),
    ]
    for packet, expected in vectors:
        assert packet.encode().hex() == expected
        assert HazardPacket.decode(bytes.fromhex(expected)) == packet
        assert subprocess.check_output([executable, expected], text=True).strip() == expected


def test_authenticated_session_and_counter_exhaustion() -> None:
    link = SimulatedLink(session=Session(SESSION))
    rx = Receiver(link.session)
    frame = link.transmit(snapshot(2**32 - 1, 100_000))
    assert frame and not Receiver(Session(SESSION)).accept(frame, frame.at_us)
    assert not rx.accept(replace(frame, tag=b""), frame.at_us)
    assert not rx.accept(frame, 99_999)
    assert rx.accept(frame, frame.at_us)
    assert not rx.accept(frame, frame.at_us)
    with pytest.raises(ValueError, match="session"):
        link.transmit(snapshot(0, 140_000))
    reset = snapshot(0, 140_000).encode()
    assert not rx.accept(replace(frame, wire=reset, tag=link.session.tag(reset)), 141_000)
    other = replace(snapshot(3, 140_000), session_id=SESSION + 1).encode()
    assert not rx.accept(replace(frame, wire=other, tag=link.session.tag(other)), 141_000)
    assert not rx.stale(250_000)
    assert rx.stale(250_001)


def test_observation_expiry_across_retransmission() -> None:
    link = SimulatedLink(session=Session(SESSION))
    rx = Receiver(link.session)
    first = snapshot(1, 100_000, active=True)
    repeat = replace(first, seq=2, tx_us=240_000)
    assert repeat.age_ms == 140
    a, b = link.transmit(first), link.transmit(repeat)
    assert a and b and rx.accept(a, a.at_us) and rx.accept(b, b.at_us)
    assert not rx.stale(250_000) and rx.stale(250_001)
    assert not Receiver(link.session).accept(b, 250_001)
    assert replace(first, tx_us=100_001).age_ms == 1
    for invalid in (replace(first, tx_us=250_001), replace(first, observed_us=100_001),
                    replace(first, session_id=0)):
        with pytest.raises(ValueError):
            invalid.encode()


def test_cross_bearer_withdrawal_and_fallback() -> None:
    link = SimulatedLink(session=Session(SESSION))
    rx = Receiver(link.session)
    first = link.transmit(snapshot(1, 100_000, active=True), ble_only=True)
    assert first and first.bearer == Bearer.BLE and rx.accept(first, first.at_us)
    clear = link.transmit(snapshot(2, 110_000))
    assert clear and clear.bearer == Bearer.WIFI and rx.accept(clear, clear.at_us)
    assert not rx.accept(replace(first, bearer=Bearer.BLE), 115_000)
    old = link.transmit(snapshot(3, 120_000, observed=100_000, active=True),
                        wifi=False, ble=False, usb=True)
    assert old and old.bearer == Bearer.USB and not rx.accept(old, old.at_us)
    assert rx.packet and rx.packet.threats == () and rx.last_rx_us == clear.at_us
    assert link.transmit(snapshot(4, 130_000), ble=False, usb=True, ble_only=True) is None
    new = link.transmit(snapshot(5, 170_000, active=True), wifi=False)
    assert new and rx.accept(new, new.at_us)


def test_payload_cadence_and_overhead() -> None:
    link = SimulatedLink(session=Session(SESSION))
    sent = [link.transmit(snapshot(i, i * 20_000), framing_bytes=28) for i in range(50)]
    assert sum(d is not None for d in sent) == 25
    assert link.meter.rates_bps(1_000_000) == (12_800, 25 * (32 + 28) * 8)
    for n in range(4):
        assert link.transmit(snapshot(50 + n, 981_000 + n * 1000, active=n % 2 == 0))
    assert link.meter.rates_bps(1_000_000)[0] == 14_848


@pytest.mark.parametrize("channel", [52, 56, 100, 144])
def test_non_dfs_pinning(channel: int) -> None:
    with pytest.raises(RegulatoryComplianceError):
        SimulatedLink(wifi_center_mhz=5000 + channel * 5)
    for legal in (5745, 5765, 5785, 5805, 5825):
        SimulatedLink(wifi_center_mhz=legal)


@pytest.mark.parametrize("path", ["normal", "recovery", "update"])
def test_regional_pin_survives_all_configuration_paths(path: str) -> None:
    link = SimulatedLink()
    for center in (5180, 5200, 5220, 5240, 5745, 5765, 5785, 5805, 5825):
        link.configure(center, path=path)
        assert not link.wifi_authenticated
        link.reconnect(wpa3_sae_verified=True)
    for center in (5260, 5500, 5720, 5915, 5925, 6050, 6425, 6435):
        with pytest.raises(RegulatoryComplianceError):
            link.configure(center, path=path)
        with pytest.raises(RegulatoryComplianceError):
            link.reconnect(wpa3_sae_verified=True)
    with pytest.raises(RegulatoryComplianceError):
        link.configure(5180, path=path, country="other")


def test_sil_disconnect_interference_and_recovery() -> None:
    link = SimulatedLink(session=Session(SESSION))
    rx = Receiver(link.session)
    first = link.transmit(snapshot(1, 100_000, active=True))
    assert first and first.bearer == Bearer.WIFI and rx.accept(first, first.at_us)
    link.disconnect()
    with pytest.raises(RegulatoryComplianceError):
        link.reconnect(wpa3_sae_verified=False)
    second = link.transmit(snapshot(2, 140_000, active=True), usb=True)
    assert second and second.bearer == Bearer.BLE and rx.accept(second, second.at_us)
    third = link.transmit(snapshot(3, 180_000), ble=False, usb=True)
    assert third and third.bearer == Bearer.USB and rx.accept(third, third.at_us)
    assert not rx.accept(replace(first, bearer=Bearer.BLE), 182_000)
    assert not rx.accept(replace(second, bearer=Bearer.WIFI), 183_000)
    link.reconnect(wpa3_sae_verified=True, control_bytes=180)
    link.interfere_until(260_000)
    backup = link.transmit(snapshot(4, 220_000))
    assert backup and backup.bearer == Bearer.BLE and rx.accept(backup, backup.at_us)
    recovered = link.transmit(snapshot(5, 260_000))
    assert recovered and recovered.bearer == Bearer.WIFI and rx.accept(recovered, recovered.at_us)
    assert link.meter.control_bytes == 180
    assert not rx.accept(replace(first, bearer=Bearer.BLE), 310_000)


def test_qualification_inhibit_and_metering() -> None:
    link = SimulatedLink(session=Session(SESSION), wifi_delay_us=8000, ble_delay_us=12000)
    assert link.transmit(snapshot(1, 100_000, active=True)) is None and bool(link.inhibited)
    link.capacity_bps[Bearer.USB] = 1000
    assert link.transmit(snapshot(2, 140_000), usb=True) is None and bool(link.inhibited)
    link.wifi_delay_us = 4000
    for n in range(25):
        packet = snapshot(n + 3, 200_000 + n * 40_000)
        d = link.transmit(packet, framing_bytes=28, retries=int(n < 2), retry_delay_us=3000)
        assert d and d.bearer == Bearer.WIFI and d.at_us - packet.tx_us < 8000
    assert not bool(link.inhibited) and link.meter.within_payload_budget(1_000_000)
    assert link.meter.retry_rate == pytest.approx(2/27)
    assert link.meter.framing_bytes == 25 * 28
    assert link.meter.auth_bytes == 25 * 32
    assert link.meter.retry_bytes == 2 * 124
    assert link.meter.rates_bps(1_000_000) == (12_800, (25 * 60 + 248) * 8)
    link.capacity_bps[Bearer.WIFI] = 15_000
    assert link.transmit(snapshot(29, 1_200_000), ble=False) is None and bool(link.inhibited)


def test_surface_roundtrip(executable: Path) -> None:
    kinds = (Kind.GLYPH_SPEED_BREAKER, Kind.GLYPH_POTHOLE_D40, Kind.GLYPH_SURFACE_CRACK_D20)
    packet = HazardPacket(
        1,
        300,
        State.NOMINAL_FUSION,
        threats=tuple(Threat(k, 95, 0, 20, 0, 0) for k in kinds),
        session_id=42,
        observed_us=300,
    )
    wire = packet.encode()
    assert len(wire) == 64 and wire[20:50:10] == bytes([6, 3, 7])
    result = subprocess.check_output([executable, wire.hex()], text=True)
    assert HazardPacket.decode(bytes.fromhex(result)) == packet
