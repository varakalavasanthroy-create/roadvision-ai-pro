"""RoadVision companion GATT contract. The Android peer owns the Vuzix SDK link."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from protocol.hazard_packet import PACKET_SIZE, HazardPacket, Kind, State, Weather
from protocol.link_transport import Bearer, Delivery, Receiver, Session

# Private RoadVision bench service, never address these characteristics to the Z100.
SERVICE = "329cec83-4664-4f97-b130-cf008cedce62"
SNAPSHOT = "60c1ecc4-c62b-41ef-8d57-77d044e0caf2"
WIDTH, HEIGHT = 640, 480
BLANK = bytes(WIDTH * HEIGHT // 8)
# Nominal 30 degree diagonal. Optical mapping must be measured on a headform.
PX_PER_DEG = 800 / 30


def peripheral(packet: HazardPacket) -> bytes:
    if (
        packet.state not in (State.NOMINAL_FUSION, State.VISION_DEGRADED)
        or packet.weather & Weather.WET_RADOME
        or not packet.threats
    ):
        return BLANK
    # The bench tests only an FCW chevron. No text, navigation or model output.
    frame = bytearray(BLANK)
    for threat in packet.threats:
        if threat.kind != Kind.FCW or threat.confidence_pct <= 90 or threat.closing_cms <= 0:
            continue
        direction = -1 if threat.azimuth_cdeg < 0 else 1
        for dy in range(-14, 15):
            for offset in (0, 1):
                dx = direction * (round(8 * PX_PER_DEG) + 9 - abs(dy) - offset)
                if dx * dx + dy * dy <= (5 * PX_PER_DEG) ** 2:
                    raise ValueError("central exclusion")
                i = (HEIGHT // 2 + dy) * WIDTH + WIDTH // 2 + dx
                frame[i // 8] |= 128 >> (i % 8)
    return bytes(frame)


class Gatt(Protocol):
    async def write_gatt_char(self, char: str, data: bytes, *, response: bool) -> None: ...


async def send(client: Gatt, session: Session, packet: HazardPacket) -> None:
    if packet.session_id != session.session_id:
        raise ValueError("unpaired session")
    wire = packet.encode()
    # One acknowledged write. Refuse fragmentation by the application.
    await asyncio.wait_for(
        client.write_gatt_char(SNAPSHOT, wire + session.tag(wire), response=True), 0.15
    )


@dataclass
class Companion:
    """Reference receiver for a paired bridge. Caller must poll independently of BLE traffic."""

    session: Session
    sink: Callable[[bytes], None]
    receiver: Receiver = field(init=False)
    visible: bool = False

    def __post_init__(self) -> None:
        self.receiver = Receiver(self.session)
        self.blank()

    def blank(self) -> None:
        self.visible = False
        self.sink(BLANK)

    def write(self, payload: bytes, now: int) -> bool:
        delivery = Delivery(Bearer.BLE, now, payload[:PACKET_SIZE], payload[PACKET_SIZE:])
        if len(payload) != 96 or not self.receiver.accept(delivery, now):
            self.blank()
            return False
        packet = self.receiver.packet
        assert packet is not None
        frame = peripheral(packet)
        self.visible = False
        try:
            self.sink(frame)
        except Exception:
            self.blank()
            raise
        self.visible = frame != BLANK
        return True

    def tick(self, now: int, connected: bool = True) -> None:
        if not connected or self.receiver.stale(now):
            self.blank()


async def withdraw(address: str, session: Session, packet: HazardPacket) -> None:
    """Send only a blank bench test to a provisioned RoadVision companion over BlueZ."""
    from importlib import import_module

    if packet.state != State.CRITICAL_FAULT or packet.threats:
        raise ValueError("bench radio permits only blank withdrawals")
    async with import_module("bleak").BleakClient(address, timeout=8) as client:
        service = client.services.get_service(SERVICE)
        char = service.get_characteristic(SNAPSHOT) if service else None
        if not char or "write" not in char.properties:
            raise ValueError("RoadVision companion service not present")
        await send(client, session, packet)
