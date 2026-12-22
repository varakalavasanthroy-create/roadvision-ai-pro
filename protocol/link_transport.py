"""ICD-07 simulated bearers. Session keys come from trusted pairing outside the packet."""
import hmac
import secrets
from dataclasses import dataclass, field
from enum import StrEnum
from math import isfinite

from protocol.hazard_packet import MAX_AGE_MS, HazardPacket, bounded

HEARTBEAT_US = 40_000
WATCHDOG_US = MAX_AGE_MS * 1000
DEFENSIVE_CHANNELS_MHZ = frozenset({5745, 5765, 5785, 5805, 5825})


class RegulatoryComplianceError(ValueError):
    """Requested emissions violate the configured deployment policy."""


def validate_wifi(center_mhz: int, bandwidth_mhz: int = 20) -> None:
    half = bandwidth_mhz / 2
    if center_mhz + half >= 5925 and center_mhz - half <= 6425:
        raise RegulatoryComplianceError("Lower 6 GHz is disabled for Architecture C")
    if bandwidth_mhz != 20 or center_mhz not in DEFENSIVE_CHANNELS_MHZ:
        raise RegulatoryComplianceError("channel is outside the prototype 5 GHz allowlist")


class Bearer(StrEnum):
    WIFI = "wifi-udp"
    BLE = "ble"
    USB = "usb-c"


@dataclass(frozen=True)
class Session:
    session_id: int = field(default_factory=lambda: secrets.randbelow(2**32 - 1) + 1)
    key: bytes = field(default_factory=lambda: secrets.token_bytes(32), repr=False)

    def __post_init__(self) -> None:
        bounded(self.session_id, 1, 2**32 - 1)
        if len(self.key) != 32:
            raise ValueError("expected a provisioned 32-byte session key")

    def tag(self, wire: bytes) -> bytes:
        return hmac.digest(self.key, b"RoadVision/ICD07/v2" + wire, "sha256")


@dataclass(frozen=True)
class Delivery:
    bearer: Bearer
    at_us: int
    wire: bytes
    tag: bytes


@dataclass
class TrafficMeter:
    payload_bytes: int = 0
    overhead_bytes: int = 0

    def rates_bps(self, window_us: int) -> tuple[float, float]:
        if window_us <= 0:
            raise ValueError("positive measurement interval required")
        scale = 8_000_000 / window_us
        return self.payload_bytes * scale, self.overhead_bytes * scale


@dataclass
class SimulatedLink:
    wifi_center_mhz: int = 5745
    wifi_delay_us: int = 4_000
    ble_delay_us: int = 9_000
    usb_delay_us: int = 1_000
    session: Session = field(default_factory=Session)
    meter: TrafficMeter = field(default_factory=TrafficMeter, init=False)
    last: HazardPacket | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        validate_wifi(self.wifi_center_mhz)
        if any(not isfinite(d) or d < 0 for d in (
            self.wifi_delay_us, self.ble_delay_us, self.usb_delay_us
        )):
            raise ValueError("invalid bearer latency")

    def transmit(self, packet: HazardPacket, *, wifi: bool = True, ble: bool = True,
                 ble_only: bool = False, usb: bool = False,
                 framing_bytes: int = 0) -> Delivery | None:
        validate_wifi(self.wifi_center_mhz)
        if packet.session_id != self.session.session_id or framing_bytes < 0:
            raise ValueError("invalid session or framing")
        wire = packet.encode()
        if wifi and not ble_only:
            bearer, delay = Bearer.WIFI, self.wifi_delay_us
        elif ble:
            bearer, delay = Bearer.BLE, self.ble_delay_us
        elif usb and not ble_only:
            bearer, delay = Bearer.USB, self.usb_delay_us
        else:
            return None

        previous = self.last
        if previous is not None:
            if packet.tx_us <= previous.tx_us or packet.seq <= previous.seq:
                raise ValueError("start a fresh session before counter reset")
            # Changes in safety state, hazard membership or direction bypass coalescing.
            if (packet.tx_us - previous.tx_us < HEARTBEAT_US
                    and _events(packet) == _events(previous)):
                return None
        self.last = packet
        tag = self.session.tag(wire)
        self.meter.payload_bytes += len(wire)
        self.meter.overhead_bytes += len(tag) + framing_bytes
        return Delivery(bearer, packet.tx_us + delay, wire, tag)


def _events(p: HazardPacket) -> tuple[object, ...]:
    return (p.state, p.weather, *((t.kind, t.azimuth_cdeg < 0, t.ttc_ms <= 2000)
                                 for t in p.threats))


@dataclass
class Receiver:
    # One receiver per paired session across all bearers. A new pairing starts blank.
    session: Session
    packet: HazardPacket | None = field(default=None, init=False)
    last_rx_us: int | None = field(default=None, init=False)

    def accept(self, delivery: Delivery, now_us: int) -> bool:
        if not hmac.compare_digest(self.session.tag(delivery.wire), delivery.tag):
            return False
        try:
            packet = HazardPacket.decode(delivery.wire)
        except ValueError:
            return False
        if packet.session_id != self.session.session_id or now_us < packet.tx_us:
            return False
        if not 0 <= now_us - packet.observed_us <= WATCHDOG_US:
            return False
        if self.packet is not None:
            if packet.seq <= self.packet.seq or packet.tx_us <= self.packet.tx_us:
                return False
            if packet.observed_us < self.packet.observed_us:
                return False
            if (packet.observed_us == self.packet.observed_us and packet.threats
                    and packet.threats != self.packet.threats):
                return False
        if self.last_rx_us is not None and now_us < self.last_rx_us:
            return False
        self.packet, self.last_rx_us = packet, now_us
        return True

    def stale(self, now_us: int) -> bool:
        return (
            self.packet is None or self.last_rx_us is None
            or not 0 <= now_us - self.last_rx_us <= WATCHDOG_US
            or not 0 <= now_us - self.packet.observed_us <= WATCHDOG_US
        )
