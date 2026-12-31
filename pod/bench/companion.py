"""RoadVision companion GATT contract. The Android peer owns the Vuzix SDK link."""

import asyncio
import struct
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from protocol.hazard_packet import PACKET_SIZE, HazardPacket, Kind, State, Weather
from protocol.link_transport import PacketBuffer, Receiver, Session

# Private RoadVision bench service, never address these characteristics to the Z100.
SERVICE = "329cec83-4664-4f97-b130-cf008cedce62"
SNAPSHOT = "60c1ecc4-c62b-41ef-8d57-77d044e0caf2"
RECEIPT = "be55946f-bc1c-4098-9618-1665ccd51e84"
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
    directions = 0
    for threat in packet.threats:
        if threat.kind == Kind.FCW and threat.confidence_pct > 90 and threat.closing_cms > 0:
            directions |= 1 if threat.azimuth_cdeg < 0 else 2
    return MASKS[directions]


def _chevrons(directions: int) -> bytes:
    """Cache only the three static icon masks. Eligibility is recomputed per packet."""
    frame = bytearray(BLANK)
    for bit, direction in ((1, -1), (2, 1)):
        if not directions & bit:
            continue
        for dy in range(-14, 15):
            for offset in (0, 1):
                dx = direction * (round(8 * PX_PER_DEG) + 9 - abs(dy) - offset)
                if dx * dx + dy * dy <= (5 * PX_PER_DEG) ** 2:
                    raise ValueError("central exclusion")
                i = (HEIGHT // 2 + dy) * WIDTH + WIDTH // 2 + dx
                frame[i // 8] |= 128 >> (i % 8)
    return bytes(frame)


# Pay even the first render cost during initialization, outside the safety deadline.
MASKS = (BLANK, _chevrons(1), _chevrons(2), _chevrons(3))


class Gatt(Protocol):
    async def write_gatt_char(self, char: str, data: bytes, *, response: bool) -> None: ...


class BufferedGatt:
    """In-process transport with synchronous borrowed-buffer consumption."""

    def write_buffer(self, buffer: PacketBuffer) -> None:
        raise NotImplementedError


async def send(
    client: Gatt, session: Session, packet: HazardPacket, buffer: PacketBuffer | None = None
) -> None:
    if packet.session_id != session.session_id:
        raise ValueError("unpaired session")
    slot = buffer if buffer is not None else PacketBuffer()
    slot.pack(packet, session)
    slot.busy = True
    try:
        if isinstance(client, BufferedGatt):
            client.write_buffer(slot)
        else:
            # External drivers may retain a reference even after cancellation.
            async with asyncio.timeout(0.010):
                await client.write_gatt_char(SNAPSHOT, bytes(slot.data), response=True)
    finally:
        slot.busy = False


@dataclass
class Companion:
    """Reference receiver for a paired bridge. Caller must poll independently of BLE traffic."""

    session: Session
    sink: Callable[[bytes], None]
    receiver: Receiver = field(init=False)
    visible: bool = False
    accepted: bool = False
    disconnected: bool = False
    # Omitted for a generic buffer fixture. A Model 515 sink requires a live day permit.
    z100_daylight: Callable[[], bool] | None = None
    pwm: Callable[[int], None] | None = None
    _level: int = field(default=0, init=False)
    _onset: int = field(default=0, init=False)

    def _sound(self, now: int) -> None:
        if self.pwm is None:
            return
        age = now - self._onset
        urgent = self._level == 2 and age % 250000 < 125000
        caution = self._level == 1 and age % 1000000 < 100000
        self.pwm(2000 if urgent else 1000 if caution else 0)

    def _day_permitted(self) -> bool:
        if self.z100_daylight is None:
            return True  # generic bench buffer
        try:
            return self.z100_daylight() is True
        except Exception:
            # A failed light sensor revokes the visual permit only. The
            # authenticated audio path still expires on the normal watchdog.
            return False

    def __post_init__(self) -> None:
        if self.z100_daylight is not None and not callable(self.pwm):
            raise ValueError("Z100 requires an independent audio sink")
        self.receiver = Receiver(self.session)
        self.blank()

    def blank(self) -> None:
        self.accepted = False
        self.visible = False
        self._level = 0
        try:
            if self.pwm is not None:
                self.pwm(0)
        finally:
            self.sink(BLANK)

    def write(self, payload: bytes, now: int) -> bool:
        return self.consume(payload[:PACKET_SIZE], payload[PACKET_SIZE:], now)

    def consume(self, wire: bytes | memoryview, tag: bytes | memoryview, now: int) -> bool:
        if self.disconnected:
            return False
        if (
            len(wire) != PACKET_SIZE
            or len(tag) != 32
            or not self.receiver.accept_parts(wire, tag, now)
        ):
            self.blank()
            return False
        packet = self.receiver.packet
        assert packet is not None
        frame = peripheral(packet)
        self.accepted = False
        self.visible = False
        try:
            if self.pwm is not None:
                level = max(
                    (
                        2 if t.ttc_ms <= 2000 else 1
                        for t in packet.threats
                        if t.kind == Kind.FCW
                        and t.confidence_pct > 90
                        and t.closing_cms > 0
                        and frame is not BLANK
                    ),
                    default=0,
                )
                if level != self._level:
                    self._onset = now
                self._level = level
                self._sound(now)
            if not self._day_permitted():
                frame = BLANK
            self.sink(frame)
        except Exception:
            self.blank()
            raise
        self.accepted = True
        self.visible = frame is not BLANK
        return True

    def receipt(self) -> bytes:
        """Acknowledge only an accepted withdrawal after the synchronous sink returns."""
        p = self.receiver.packet
        if (
            not self.accepted
            or self.visible
            or p is None
            or p.state != State.CRITICAL_FAULT
            or p.threats
        ):
            raise ValueError("no authenticated blank")
        self.accepted = False
        return self.session.tag(b"blank-buffer" + struct.pack("<IQ", p.seq, p.tx_us))

    async def supervise(self, clock: Callable[[], int], connected: Callable[[], bool]) -> None:
        try:
            while connected():
                self.tick(clock())
                await asyncio.sleep(0.001)
        finally:
            self.tick(clock(), False)

    def reconnect(self, session: Session) -> None:
        self.blank()
        if (
            not self.disconnected
            or session.session_id == self.session.session_id
            or session.key == self.session.key
        ):
            raise ValueError("new provisioned session required")
        self.session = session
        self.receiver = Receiver(session)
        self.disconnected = False

    def tick(self, now: int, connected: bool = True) -> None:
        if not connected:
            self.disconnected = True
        if self.disconnected or self.receiver.stale(now):
            self.blank()
            return
        try:
            if self.visible and not self._day_permitted():
                self.sink(BLANK)
                self.visible = False
            if self.accepted:
                self._sound(now)
        except Exception:
            self.blank()
            raise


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


async def blank_latency(address: str, session: Session, seq: int) -> dict[str, float]:
    """Only for a provisioned, clock-aligned RoadVision peer with a buffer receipt."""
    from importlib import import_module
    from time import monotonic_ns, perf_counter_ns

    receipt = RECEIPT
    async with import_module("bleak").BleakClient(address, timeout=8) as client:
        service = client.services.get_service(SERVICE)
        write = service.get_characteristic(SNAPSHOT) if service else None
        ack = service.get_characteristic(receipt) if service else None
        if (
            not write
            or not ack
            or "write" not in write.properties
            or "notify" not in ack.properties
        ):
            raise ValueError("missing companion receipt service")
        ready = asyncio.Event()
        expected = b""

        def complete(sender: object, data: bytearray) -> None:
            import hmac

            if expected and hmac.compare_digest(data, expected):
                ready.set()

        await client.start_notify(receipt, complete)
        try:
            # Keep the negotiated wire epoch, but measure elapsed time with Windows QPC.
            started = perf_counter_ns()
            tx = monotonic_ns() // 1000
            packet = HazardPacket(
                seq, tx, State.CRITICAL_FAULT, session_id=session.session_id, observed_us=tx
            )
            expected = session.tag(b"blank-buffer" + struct.pack("<IQ", seq, tx))
            await send(client, session, packet)
            written = perf_counter_ns()
            await asyncio.wait_for(ready.wait(), 0.15)
            return dict(
                write_ms=(written - started) / 1e6,
                blank_buffer_roundtrip_ms=(perf_counter_ns() - started) / 1e6,
            )
        finally:
            await client.stop_notify(receipt)
