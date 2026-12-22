"""Simulation of 5 GHz UDP and local BLE fallback, with a common freshness base."""
from dataclasses import dataclass
from enum import StrEnum
from math import isfinite

from protocol.hazard_packet import HazardPacket

HEARTBEAT_US = 20_000
WATCHDOG_US = 150_000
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


@dataclass(frozen=True)
class Delivery:
    bearer: Bearer
    at_us: int
    wire: bytes


@dataclass
class SimulatedLink:
    wifi_center_mhz: int = 5745
    wifi_delay_us: int = 4_000
    ble_delay_us: int = 9_000
    last_tx_us: int | None = None

    def __post_init__(self) -> None:
        validate_wifi(self.wifi_center_mhz)
        if any(not isfinite(d) or d < 0 for d in (self.wifi_delay_us, self.ble_delay_us)):
            raise ValueError("invalid bearer latency")

    def transmit(self, packet: HazardPacket, *, wifi: bool = True, ble: bool = True,
                 prefer_ble: bool = False) -> Delivery | None:
        validate_wifi(self.wifi_center_mhz)
        if self.last_tx_us is not None and packet.tx_us - self.last_tx_us < HEARTBEAT_US:
            raise ValueError("heartbeat may send at most 50 times per second")
        wire = packet.encode()
        self.last_tx_us = packet.tx_us
        if wifi and not prefer_ble:
            return Delivery(Bearer.WIFI, packet.tx_us + self.wifi_delay_us, wire)
        if ble:
            return Delivery(Bearer.BLE, packet.tx_us + self.ble_delay_us, wire)
        return None


@dataclass
class Receiver:
    packet: HazardPacket | None = None
    last_rx_us: int | None = None

    def accept(self, wire: bytes, now_us: int) -> bool:
        try:
            packet = HazardPacket.decode(wire)
        except ValueError:
            return False
        if not 0 <= now_us - packet.tx_us <= WATCHDOG_US:
            return False
        if self.packet is not None:
            delta = (packet.seq - self.packet.seq) & 0xFFFFFFFF
            if not 0 < delta < 2**31 or packet.tx_us <= self.packet.tx_us:
                return False
        if self.last_rx_us is not None and now_us < self.last_rx_us:
            return False
        self.packet, self.last_rx_us = packet, now_us
        return True

    def stale(self, now_us: int) -> bool:
        return (
            self.packet is None or self.last_rx_us is None
            or not 0 <= now_us - self.last_rx_us <= WATCHDOG_US
            or not 0 <= now_us - self.packet.tx_us <= WATCHDOG_US
        )
