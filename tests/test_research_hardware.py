"""Boundary and fault campaigns with no devices or recorded road data."""

import struct
from dataclasses import replace

import pytest

from pod.bench.loop import scenario
from pod.bench.sil import radar_bytes
from pod.bench.streams import InterferenceField, RadarStream, radar_frame
from pod.dual_imu_decoupler import fifo20, rtc_interval_us
from pod.power.automotive_transient_guard import LOAD_W, Reserve, Sequencer, crank
from pod.radar_fmcw import CFG_BAUD, ChirpProfile, data_baud
from pod.time_sync import PpsClock
from protocol.hazard_packet import State
from protocol.link_transport import RegulatoryComplianceError, SimulatedLink, guard_vehicle_link


def test_uart_abi() -> None:
    assert CFG_BAUD == 115200 and data_baud(3125000) == 3125000 and data_baud(921600) == 921600
    with pytest.raises(ValueError):
        data_baud(9600)
    frame = radar_frame(radar_bytes())
    assert frame.interference is None
    assert frame.points[0].snr_db == 20 and frame.points[0].noise_db == 10


@pytest.mark.parametrize("flags", [0, 1, 2, 3])
def test_diagnostic_tlv_fragmentation(flags: int) -> None:
    # Fictional tag and mask for the fixture only. Never infer either from silicon.
    abi = InterferenceField(0xA2944, 0x04040000, 90, 2)
    raw = bytearray(radar_bytes())
    struct.pack_into("<I", raw, 32, 3)
    struct.pack_into("<III", raw, 76, 90, 4, flags)
    stream = RadarStream(diagnostic=abi)
    assert not stream.feed(b"noise" + raw[:39])
    (frame,) = stream.feed(bytes(raw[39:]))
    assert frame.interference is bool(flags & 2)
    with pytest.raises(ValueError):
        radar_frame(bytes(raw), replace(abi, version=3))
    with pytest.raises(ValueError):
        radar_frame(radar_bytes(), abi)


@pytest.mark.parametrize("fault", ["status", "noise", "wet"])
def test_maintenance_cannot_delay_veto(fault: str) -> None:
    fusion, frames = scenario()
    for i, s in enumerate(frames[:4]):
        s = replace(
            s,
            reference=(20, 16 if fault == "wet" else 20),
            noise_rise_db=2 if fault == "noise" else 0,
            radar=replace(s.radar, interference=fault == "status"),
        )
        packet, _ = fusion.step(s, s.at_us + 100)
        assert not packet.threats and packet.state == State.RADAR_BLOCKED
        assert fusion.blockage.events == int(fault == "wet" and i >= 2)
    if fault == "wet":
        assert fusion.blockage.status == "RADOME_WET_BLOCKAGE_DEGRADED"
        assert fusion.wet.wet
    else:
        assert fusion.blockage.status == "RADAR_INTERFERENCE_OR_STALE"


@pytest.mark.parametrize(
    "start,width,mean,peak,oob",
    [
        (76.99, 1, 40, 41, -35),
        (77.1, 4, 40, 41, -35),
        (77, 4, 50.01, 54, -32),
        (77, 4, 49, 55.01, -31),
        (77, 4, 49, 55, -29.99),
        (77, 4, float("nan"), 55, -31),
    ],
)
def test_mask(start: float, width: float, mean: float, peak: float, oob: float) -> None:
    ChirpProfile(77, 4, 50, 55, unwanted_dbm_mhz=-30)
    with pytest.raises(RegulatoryComplianceError):
        ChirpProfile(start, width, mean, peak, unwanted_dbm_mhz=oob)


@pytest.mark.parametrize("mhz", [5915, 5925, 6100, 6425, 6435])
def test_no_vlp_exception(mhz: int) -> None:
    with pytest.raises(RegulatoryComplianceError):
        guard_vehicle_link(mhz, outdoor_vlp=True, eirp_dbm=0, psd_dbm_mhz=0)


@pytest.mark.parametrize(
    "eirp,psd", [(14.001, 1), (14, 1.01), (None, 1), (14, None), (float("nan"), 0)]
)
def test_fail_closed_power(eirp: float | None, psd: float | None) -> None:
    net = SimulatedLink(outdoor_vlp=True, eirp_dbm=14, psd_dbm_mhz=1)
    assert net.wifi_authenticated
    with pytest.raises(RegulatoryComplianceError):
        SimulatedLink(outdoor_vlp=True, eirp_dbm=eirp, psd_dbm_mhz=psd)


def test_real_fifo_nibbles() -> None:
    # Little extension halves follow the six signed big-endian words.
    packet = struct.pack(">B7hH3B", 0x78, -1, 0, 2048, 0, -1, 16, -2, 1234, 0xC2, 0x4E, 0x06)
    sample = fifo20(packet)
    assert sample.accel18 == (-1, 1, 8192) and sample.gyro19 == (1, -1, 131)
    assert sample.accel_g[2] == sample.gyro_dps[2] == 1
    assert sample.temperature_raw == -2 and sample.ticks == 1234
    assert rtc_interval_us(63000, 2347, 32) == pytest.approx(5000, abs=1)
    assert rtc_interval_us(0, 4883, 32.768) == pytest.approx(4883)


@pytest.mark.parametrize(
    "offset,bad",
    [(0, 0x70), (0, 0x7C), (0, 0x79), (1, 128), (7, 128), (13, 128), (17, 1), (19, 16)],
)
def test_reject_fifo(offset: int, bad: int) -> None:
    packet = bytearray(20)
    packet[0] = 0x78
    packet[offset] = bad
    with pytest.raises(ValueError):
        fifo20(bytes(packet))
    with pytest.raises(ValueError):
        rtc_interval_us(3, 3, 32)


def test_gnss_tunnel_fallback() -> None:
    clock = PpsClock()
    clock.edge(0, 0)
    clock.edge(1000010, 1000000)
    assert not clock.holdover(1000011)
    assert clock.holdover(3000030)
    assert clock.aligned_us(3000030) == 3000000
    with pytest.raises(ValueError):
        clock.holdover(41000010)
    assert clock.current is None
    clock.edge(42000000, 42000000)
    clock.edge(43000000, 43000000)
    with pytest.raises(ValueError):
        clock.holdover(42999999)


@pytest.mark.parametrize("bus", [12, 24])
@pytest.mark.parametrize("duration", [15, 50])
def test_pmic_failures(bus: int, duration: int) -> None:
    assert crank(bus, cold=True, low_v=2.8, dip_ms=duration) > 40 * LOAD_W
    assert Reserve().usable_j() / LOAD_W == pytest.approx(53.60, abs=0.001)
    events: list[str] = []
    control = Sequencer()

    def update(ok: bool, trip: bool = False, stop: bool = False) -> bool:
        return control.sample(
            rails_good=ok,
            fault=trip,
            stopping=stop,
            inhibit=lambda: events.append("cut"),
            persist_pending=lambda: events.append("flush"),
        )

    assert not update(False) and not events and update(True)
    assert not update(bus == 12, duration == 15, bus == 12 and duration == 50)
    assert not update(True) and events == ["cut", "flush"]


def test_external_clock_spi_and_drift() -> None:
    from pod.bench.sensors import Icm42688
    from pod.bench.sil import SpiFixture

    spi = SpiFixture()
    sensor = Icm42688(spi)
    spi.regs[46:48] = bytes([0, 20])
    spi.regs[48:68] = struct.pack(">B7hH3B", 0x78, 0, 0, 2048, 0, 0, 0, 0, 0, 0, 0, 0)
    assert sensor.fifo_sample(0, measured_khz=32).accel_mps2[2] == pytest.approx(9.80665)
    struct.pack_into(">H", spi.regs, 63, 4883)
    sensor.fifo_sample(5000, measured_khz=32)
    struct.pack_into(">H", spi.regs, 63, 9766)
    with pytest.raises(ValueError, match="drifting"):
        sensor.fifo_sample(12000, measured_khz=32)


@pytest.mark.parametrize("invalid", ["76.9", "80.99", "nan"])
def test_profile_fault_before_first_uart_write(invalid: str) -> None:
    from unittest.mock import Mock

    from pod.bench.radar import write_commands
    from scripts.hardware.validate_radar_profiles import template

    rows = template("urban_dense_2w")
    rows[6] = rows[6].replace("77.1", invalid)
    cli = Mock()
    with pytest.raises(ValueError):
        write_commands(cli, rows)
    cli.write.assert_not_called()
