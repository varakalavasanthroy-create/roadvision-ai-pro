"""Deterministic physical-interface fixtures, including byte order and split serial reads."""

import struct
from typing import Any

import numpy as np

from pod.bench.companion import BLANK, SNAPSHOT, BufferedGatt, Companion, send
from pod.bench.sensors import Icm42688, contact_c, light_lux, pair_ok, start_light
from pod.bench.streams import HEADER, MAGIC, Navigation, RadarStream, ubx_checksum
from pod.perception.optical_health import OpticalMonitor
from pod.radar_fmcw import radar_health
from protocol.hazard_packet import HazardPacket, Kind, State, Threat, Weather
from protocol.link_transport import PacketBuffer, Session


class SpiFixture:
    def __init__(self) -> None:
        self.regs = bytearray(128)
        self.regs[0x75] = 0x47
        self.regs[0x2D] = 8
        self.regs[0x1F:0x2B] = struct.pack(">6h", 0, 0, 8192, 0, 0, 100)

    def xfer2(self, data: list[int]) -> list[int]:
        reg = data[0] & 127
        if data[0] & 128:
            return [0, *self.regs[reg : reg + len(data) - 1]]
        self.regs[reg] = data[1]
        return [0, 0]


class I2cFixture:
    def __init__(self) -> None:
        self.words = {
            (0x48, 0): [0x26, 0],
            (0x49, 0): [0x27, 0],
            (0x48, 1): [0x60, 0xA0],
            (0x49, 1): [0x60, 0xA0],
            (0x10, 4): [0xE8, 3],
        }

    def read_i2c_block_data(self, addr: int, reg: int, n: int) -> list[int]:
        return self.words[addr, reg][:n]

    def write_i2c_block_data(self, addr: int, reg: int, values: list[int]) -> None:
        self.words[addr, reg] = values


def radar_bytes(frame: int = 1, snr_tenths: int = 200) -> bytes:
    payload = struct.pack("<IIffff", 1, 16, 0, 20, 0, -10) + struct.pack(
        "<IIhh", 7, 4, snr_tenths, 100
    )
    return (
        HEADER.pack(MAGIC, 0x04040000, 96, 0xA2944, frame, frame * 1000, 1, 2, 0)
        + payload
        + bytes(20)
    )


def nav_bytes() -> bytes:
    payload = bytearray(92)
    payload[11] = 7
    payload[20:22] = bytes((3, 1))
    struct.pack_into("<i", payload, 60, 10000)
    body = b"\x01\x07\x5c\x00" + payload
    return b"$GNTXT,fixture\r\n\xb5\x62" + body + ubx_checksum(body)


class Loopback(BufferedGatt):
    def write_buffer(self, buffer: PacketBuffer) -> None:
        if not self.peer.consume(buffer.wire, buffer.tag, self.now):
            raise ValueError("rejected GATT write")

    def __init__(self, peer: Companion, now: int):
        self.peer, self.now = peer, now

    async def write_gatt_char(self, char: str, data: bytes, *, response: bool) -> None:
        if char != SNAPSHOT or not response or not self.peer.write(data, self.now):
            raise ValueError("rejected GATT write")


async def exercise() -> dict[str, Any]:
    radar = RadarStream()
    wire = b"".join(radar_bytes(i) for i in range(1, 4)) + radar_bytes(4, 180)
    detections = [f for j in range(0, len(wire), 13) for f in radar.feed(wire[j : j + 13])]
    wet = radar_health(20, detections[-1].points[0].snr_db, True)
    imu = [Icm42688(SpiFixture()) for _ in range(2)]
    for unit in imu:
        unit.configure()
    bus = I2cFixture()
    start_light(bus)
    nav = Navigation().feed(nav_bytes())
    optical = OpticalMonitor().update(np.full((16, 16), 255, dtype=np.uint8), reference_entropy=6)
    # Inject an explicit SIL hazard. No live detection is eligible for display here.
    session = Session()
    images: list[bytes] = []
    peer = Companion(session, images.append)
    gatt = Loopback(peer, 101000)
    frame = HazardPacket(
        1,
        100000,
        State.NOMINAL_FUSION,
        threats=(Threat(Kind.FCW, 99, 600, 200, 1000, 2000),),
        session_id=session.session_id,
        observed_us=50000,
    )
    await send(gatt, session, frame)
    lit = images[-1] != BLANK
    gatt.now += 25000
    withdrawal = HazardPacket(
        2,
        125000,
        State.CRITICAL_FAULT,
        Weather.WET_RADOME,
        session_id=session.session_id,
        observed_us=125000,
    )
    await send(gatt, session, withdrawal)
    return dict(
        radar_frames=len(detections),
        gnss_speed=nav[0].speed_mps,
        clock_locked=False,
        imu_pair=pair_ok(imu[0].sample(5000), imu[1].sample(5500), 6000),
        tmp_c=[contact_c(bus, a) for a in (0x48, 0x49)],
        lux=light_lux(bus),
        optical_faults=optical.reasons,
        radar_wet_degraded=wet.wet_radome,
        peripheral_test=lit,
        blank_after_withdrawal=images[-1] == BLANK,
        hailo="MOCK_NO_HEF",
        yaw_calibrated=False,
    )
