"""Gate 2V software checks. Synthetic packets and nominal profiles only."""

from dataclasses import replace
from struct import pack
from typing import Any

from pod.bench.streams import HEADER, Point, RadarStream
from pod.radar_fmcw import BRIDGE_BAUD, CFG_BAUD, DATA_BAUD, ChirpProfile, data_baud
from protocol.hazard_packet import HazardPacket, Kind, State, Threat
from protocol.link_transport import (
    DEFENSIVE_CHANNELS_MHZ,
    WATCHDOG_US,
    Bearer,
    Receiver,
    RegulatoryComplianceError,
    SimulatedLink,
)
from scripts.hardware import validate_radar_profiles as profiles


def chirp_screen() -> dict[str, Any]:
    """S11. The negative controls each violate only one edge of the band."""
    nominal = ChirpProfile(77, 4, 50, 55, unwanted_dbm_mhz=-30)
    # Keep the full-band boundary case separate from the sampled bench profiles.
    candidates = [profiles.validate(profiles.DIR / f"{name}.cfg") for name in profiles.SETTINGS]
    rejected = []
    for start, width in ((76.5, 1.0), (80.5, 1.0)):
        try:
            ChirpProfile(start, width)
        except RegulatoryComplianceError:
            rejected.append([start, start + width])
    return dict(
        programmed_ghz=[nominal.start_ghz, nominal.stop_ghz],
        bench_profiles=candidates,
        rejected_ghz=rejected,
        passed=nominal.start_ghz == 77
        and nominal.stop_ghz == 81
        and len(rejected) == 2
        and len(candidates) == 3,
    )


def vehicle_radio() -> dict[str, Any]:
    """S10. RF-002 excludes all lower-6-GHz overlap, including exterior use.

    G.S.R. 47(E) Rule 5(2) specifically excludes indoor operation on land vehicles.
    https://www.dot.gov.in/static/uploads/2026/02/88f0ac8c74eb6f6907934d17d0015ab5.pdf#page=7
    """
    net = SimulatedLink()
    paths = ("normal", "recovery", "update")
    # All integer-MHz centres whose 20 MHz channel touches the restricted band.
    centres = range(5925 - 10, 6425 + 10 + 1)
    denied = 0
    for path in paths:
        for center in sorted(DEFENSIVE_CHANNELS_MHZ):
            net.configure(center, path=path)
            net.reconnect(wpa3_sae_verified=True)
        for center in centres:
            try:
                net.configure(center, path=path)
            except RegulatoryComplianceError:
                if net.wifi_authenticated or not net.inhibited:
                    continue
                try:
                    net.reconnect(wpa3_sae_verified=True)
                except RegulatoryComplianceError:
                    denied += 1

    net.configure(5745, path="normal")
    net.reconnect(wpa3_sae_verified=True)
    rx = Receiver(net.session)
    alert = HazardPacket(
        1,
        100000,
        State.NOMINAL_FUSION,
        threats=(Threat(Kind.FCW, 99, -500, 500, 1200, 3200),),
        session_id=net.session.session_id,
        observed_us=100000,
    )
    primary = net.transmit(alert)
    net.interfere_until(180000)
    clear = replace(alert, seq=2, tx_us=140000, observed_us=140000, threats=())
    backup = net.transmit(clear)
    recovered = net.transmit(replace(clear, seq=3, tx_us=180000, observed_us=180000))
    fallback = (
        primary is not None
        and primary.bearer == Bearer.WIFI
        and backup is not None
        and backup.bearer == Bearer.BLE
        and max(primary.at_us - alert.tx_us, backup.at_us - clear.tx_us) < 10000
        and rx.accept(primary, primary.at_us)
        and rx.accept(backup, backup.at_us)
        and not rx.accept(primary, backup.at_us + 1)
        and rx.packet == clear
        and recovered is not None
        and recovered.bearer == Bearer.WIFI
        and rx.accept(recovered, recovered.at_us)
    )
    # Neither an expired observation nor insufficient BLE capacity may revive the alert.
    late = replace(alert, seq=4, tx_us=alert.observed_us + WATCHDOG_US)
    expired = net.transmit(late, wifi=False) is None and net.inhibited
    net.capacity_bps[Bearer.BLE] = 0
    limited = (
        net.transmit(replace(late, observed_us=late.tx_us), wifi=False) is None and net.inhibited
    )
    return dict(
        wifi_center_mhz=net.wifi_center_mhz,
        paths=paths,
        overlap_rejections=denied,
        no_6ghz=denied == len(paths) * len(centres),
        fallback=fallback and expired and limited,
        stale_inhibited=expired,
        capacity_inhibited=limited,
    )


def uart_screen() -> dict[str, Any]:
    """Synthetic two-point TI floating-point OOB fixture. No serial hardware.

    Header and signed point fields follow TI's mmWave driver and TLV guide.
    https://git.ti.com/cgit/mmwave_radar/mmwave_ti_ros/tree/ros2_driver/src/ti_mmwave_rospkg/include/mmWave.h?id=eef00321ef297e52443eb6370202fd70e96eb4dd
    https://software-dl.ti.com/ra-processors/esd/MMWAVE-L-SDK/05_05_00_02/exports/api_guide_xwrL64xx/MMWAVE_DEMO.html
    """
    # Independent wire layout avoids reusing the parser's header as the oracle.
    header = pack("<4H8I", 0x0102, 0x0304, 0x0506, 0x0708, 0x04040000, 96, 0xA2944, 1, 0, 2, 2, 0)
    xyzv = pack("<II8f", 1, 32, 1, 20, 0, -5, -2, 30, 1, 3)
    side = pack("<4h", 185, 103, 90, -15)
    packet = header + xyzv + pack("<II", 7, len(side)) + side
    # A frame with no side-info tag must be rejected before resynchronization.
    invalid = header + xyzv + pack("<II", 6, len(side)) + side
    stream = RadarStream()
    frames = (
        stream.feed(invalid + packet[:39]) + stream.feed(packet[39:89]) + stream.feed(packet[89:])
    )
    expected = (Point(1, 20, 0, 5, 18.5, 10.3), Point(-2, 30, 1, -3, 9, -1.5))
    rates = [data_baud(DATA_BAUD), data_baud(BRIDGE_BAUD)]
    return dict(
        header_bytes=HEADER.size,
        side_info_bytes=len(side),
        packet_bytes=len(packet),
        cfg_baud=CFG_BAUD,
        data_baud=rates,
        malformed_rejections=stream.rejected,
        passed=HEADER.size == len(header) == 40
        and len(packet) == 96
        and CFG_BAUD == 115200
        and rates == [3125000, 921600]
        and stream.rejected == 1
        and len(frames) == 1
        and frames[0].points == expected,
    )
