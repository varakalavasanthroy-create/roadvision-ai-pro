"""ICD-07 simulated bearers. Session keys come from trusted pairing outside the packet."""

import hmac
import os
import secrets
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import StrEnum
from math import isfinite

from protocol.hazard_packet import MAX_AGE_MS, PACKET_SIZE, HazardPacket, bounded

HEARTBEAT_US = 40_000
WATCHDOG_US = MAX_AGE_MS * 1000
DEFENSIVE_CHANNELS_MHZ = frozenset({5180, 5200, 5220, 5240, 5745, 5765, 5785, 5805, 5825})


class RegulatoryComplianceError(ValueError):
    """Requested emissions violate the configured deployment policy."""


def validate_wifi(center_mhz: int, bandwidth_mhz: int = 20) -> None:
    half = bandwidth_mhz / 2
    if center_mhz + half >= 5925 and center_mhz - half <= 6425:
        raise RegulatoryComplianceError("Lower 6 GHz is disabled for Architecture C")
    if bandwidth_mhz != 20 or center_mhz not in DEFENSIVE_CHANNELS_MHZ:
        raise RegulatoryComplianceError("channel is outside the prototype 5 GHz allowlist")


def guard_vehicle_link(
    center_mhz: int,
    *,
    outdoor_vlp: bool = False,
    eirp_dbm: float | None = None,
    psd_dbm_mhz: float | None = None,
) -> None:
    """No RF-002 exception for VLP. Additional caps never authorize a channel."""
    validate_wifi(center_mhz)
    if type(outdoor_vlp) is not bool:
        raise RegulatoryComplianceError("explicit VLP mode required")
    if outdoor_vlp and (
        eirp_dbm is None
        or psd_dbm_mhz is None
        or type(eirp_dbm) not in (float, int)
        or type(psd_dbm_mhz) not in (float, int)
        or not isfinite(eirp_dbm)
        or not isfinite(psd_dbm_mhz)
        or eirp_dbm > 14
        or psd_dbm_mhz > 1
    ):
        raise RegulatoryComplianceError("VLP evidence missing or power limit exceeded")


class Bearer(StrEnum):
    WIFI = "wifi-udp"
    BLE = "ble"
    USB = "usb-c"


@dataclass(frozen=True)
class Session:
    session_id: int = field(default_factory=lambda: secrets.randbelow(2**32 - 1) + 1)
    key: bytes = field(default_factory=lambda: secrets.token_bytes(32), repr=False)

    _prefix: hmac.HMAC = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        bounded(self.session_id, 1, 2**32 - 1)
        if len(self.key) != 32:
            raise ValueError("expected a provisioned 32-byte session key")

        object.__setattr__(self, "_prefix", hmac.new(self.key, b"RoadVision/ICD07/v2", "sha256"))

    def tag(self, wire: bytes | memoryview) -> bytes:
        ctx = self._prefix.copy()
        ctx.update(wire)
        return ctx.digest()


class PacketBuffer:
    """Single writer. Borrow only until the acknowledged transport write returns."""

    def __init__(self) -> None:
        self.data = memoryview(bytearray(PACKET_SIZE + 32))
        self.wire = self.data[:PACKET_SIZE]
        self.payload = self.wire[:-4]
        self.tag = self.data[PACKET_SIZE:]
        self.busy = False

    def pack(self, packet: HazardPacket, session: Session) -> None:
        if self.busy or packet.session_id != session.session_id:
            raise ValueError("busy or unpaired slot")
        packet.encode_into(self.wire, self.payload)
        self.tag[:] = session.tag(self.wire)


@contextmanager
def fifo_priority(enabled: bool = False) -> Iterator[bool]:
    """Opt-in for a dedicated Linux link thread only. Restore the caller's scheduler."""
    if sys.platform == "linux" and enabled:
        try:
            policy = os.sched_getscheduler(0)
            previous = os.sched_getparam(0)
            os.sched_setscheduler(0, os.SCHED_FIFO, os.sched_param(1))
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            os.sched_setscheduler(0, policy, previous)
        return
    yield False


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
    auth_bytes: int = 0
    framing_bytes: int = 0
    control_bytes: int = 0
    retry_bytes: int = 0
    retries: int = 0
    delivered: int = 0

    @property
    def retry_rate(self) -> float:
        return self.retries / max(1, self.retries + self.delivered)

    def within_payload_budget(self, window_us: int) -> bool:
        return self.rates_bps(window_us)[0] <= 15_000

    def rates_bps(self, window_us: int) -> tuple[float, float]:
        if window_us <= 0:
            raise ValueError("positive measurement interval required")
        scale = 8_000_000 / window_us
        return self.payload_bytes * scale, self.overhead_bytes * scale


@dataclass
class BleCentral:
    """Pod-side hot standby. Inputs are authenticated, deadline-qualified opportunities.

    A transport adapter must maintain the paired GATT connection and probe
    Wi-Fi while on BLE. One observation per due frame, never per retry.
    """

    losses: int = 0
    recovery: int = 0
    on_ble: bool = False

    def route(
        self, center_mhz: int, *, wifi_ok: bool, ble_ready: bool, ble_only: bool = False
    ) -> Bearer | None:
        validate_wifi(center_mhz)
        if ble_only:
            self.recovery = 0
            return Bearer.BLE if ble_ready else None
        if not ble_ready:
            self.on_ble = False
            self.losses = self.recovery = 0
            return Bearer.WIFI if wifi_ok else None
        if not wifi_ok:
            self.recovery = 0
            self.losses = min(2, self.losses + 1)
            if self.losses == 2:
                self.on_ble = True
            # Rescue even the first loss, before latching the new primary.
            return Bearer.BLE
        self.losses = 0
        if self.on_ble:
            self.recovery += 1
            if self.recovery < 3:
                return Bearer.BLE
            self.on_ble = False
            self.recovery = 0
        return Bearer.WIFI


@dataclass
class SimulatedLink:
    wifi_center_mhz: int = 5745
    wifi_delay_us: int = 4_000
    ble_delay_us: int = 9_000
    usb_delay_us: int = 1_000
    session: Session = field(default_factory=Session)
    meter: TrafficMeter = field(default_factory=TrafficMeter, init=False)
    last: HazardPacket | None = field(default=None, init=False)
    capacity_bps: dict[Bearer, int] = field(
        default_factory=lambda: {
            Bearer.WIFI: 1_000_000,
            Bearer.BLE: 64_000,
            Bearer.USB: 1_000_000,
        }
    )
    outdoor_vlp: bool = False
    eirp_dbm: float | None = None
    psd_dbm_mhz: float | None = None
    central: BleCentral = field(default_factory=BleCentral, init=False)
    wifi_authenticated: bool = field(default=True, init=False)
    inhibited: bool = field(default=True, init=False)
    _blocked_until_us: int = field(default=0, init=False)
    _slot: PacketBuffer = field(default_factory=PacketBuffer, init=False, repr=False, compare=False)
    _approved_config: bool = field(default=True, init=False)

    def configure(
        self, center_mhz: int, *, path: str, country: str = "IN", bandwidth_mhz: int = 20
    ) -> None:
        self.disconnect()
        self._approved_config = False
        if country != "IN" or path not in {"normal", "recovery", "update"}:
            raise RegulatoryComplianceError("invalid regional policy")
        validate_wifi(center_mhz, bandwidth_mhz)
        self.wifi_center_mhz = center_mhz
        self._approved_config = True

    def disconnect(self) -> None:
        self.wifi_authenticated = False
        self.inhibited = True

    def reconnect(self, *, wpa3_sae_verified: bool, control_bytes: int = 0) -> None:
        self.disconnect()
        guard_vehicle_link(
            self.wifi_center_mhz,
            outdoor_vlp=self.outdoor_vlp,
            eirp_dbm=self.eirp_dbm,
            psd_dbm_mhz=self.psd_dbm_mhz,
        )
        if not self._approved_config or wpa3_sae_verified is not True or control_bytes < 0:
            raise RegulatoryComplianceError("approved configuration and WPA3-SAE required")
        self.wifi_authenticated = True
        self.meter.control_bytes += control_bytes
        self.meter.overhead_bytes += control_bytes

    def interfere_until(self, until_us: int) -> None:
        self._blocked_until_us = max(self._blocked_until_us, until_us)

    def __post_init__(self) -> None:
        guard_vehicle_link(
            self.wifi_center_mhz,
            outdoor_vlp=self.outdoor_vlp,
            eirp_dbm=self.eirp_dbm,
            psd_dbm_mhz=self.psd_dbm_mhz,
        )
        if any(
            not isfinite(d) or d < 0
            for d in (self.wifi_delay_us, self.ble_delay_us, self.usb_delay_us)
        ):
            raise ValueError("invalid bearer latency")

    def transmit(
        self,
        packet: HazardPacket,
        *,
        wifi: bool = True,
        ble: bool = True,
        ble_only: bool = False,
        usb: bool = False,
        framing_bytes: int = 0,
        retries: int = 0,
        retry_delay_us: int = 0,
    ) -> Delivery | None:
        guard_vehicle_link(
            self.wifi_center_mhz,
            outdoor_vlp=self.outdoor_vlp,
            eirp_dbm=self.eirp_dbm,
            psd_dbm_mhz=self.psd_dbm_mhz,
        )
        if (
            packet.session_id != self.session.session_id
            or framing_bytes < 0
            or retries < 0
            or retry_delay_us < 0
        ):
            raise ValueError("invalid session or framing")
        packet.encode_into(self._slot.wire, self._slot.payload)
        # SIL profiles. Delay includes the first complete frame. Reserve capacity for
        # 29 full snapshots per second, authentication, framing and declared retries.
        size = PACKET_SIZE + 32 + framing_bytes
        demand = 29 * size * 8 * (1 + retries)
        online = wifi and self.wifi_authenticated and packet.tx_us >= self._blocked_until_us
        profiles = (
            (Bearer.WIFI, online and not ble_only, self.wifi_delay_us, 8_000),
            (Bearer.BLE, ble, self.ble_delay_us, 12_000),
            (Bearer.USB, usb and not ble_only, self.usb_delay_us, 8_000),
        )
        ready: dict[Bearer, int] = {}
        for candidate, available, base, limit in profiles:
            delay = base + retry_delay_us * retries
            if (
                available
                and 0 <= delay < limit
                and self.capacity_bps.get(candidate, 0) >= demand
                and packet.age_ms * 1000 + delay <= WATCHDOG_US
            ):
                ready[candidate] = delay
        previous = self.last
        if previous is not None:
            if packet.tx_us <= previous.tx_us or packet.seq <= previous.seq:
                raise ValueError("start a fresh session before counter reset")
            # Changes in safety state, hazard membership or direction bypass coalescing.
            if ready and not self.inhibited and not heartbeat_due(previous, packet):
                return None
        bearer = self.central.route(
            self.wifi_center_mhz,
            wifi_ok=Bearer.WIFI in ready,
            ble_ready=Bearer.BLE in ready,
            ble_only=ble_only,
        )
        if bearer is None:
            if Bearer.USB not in ready:
                self.inhibited = True
                return None
            bearer = Bearer.USB
        delay = ready[bearer]
        self.inhibited = False
        self.last = packet
        # Deliveries may outlive this tick, so freeze exactly once at the ownership boundary.
        wire = bytes(self._slot.wire)
        tag = self.session.tag(wire)
        self.meter.payload_bytes += len(wire)
        self.meter.auth_bytes += len(tag)
        self.meter.framing_bytes += framing_bytes
        self.meter.retry_bytes += retries * size
        self.meter.retries += retries
        self.meter.delivered += 1
        self.meter.overhead_bytes += len(tag) + framing_bytes + retries * size
        return Delivery(bearer, packet.tx_us + delay, wire, tag)


def heartbeat_due(previous: HazardPacket, packet: HazardPacket) -> bool:
    """ICD-07 coalescing policy shared by SIL and the BLE transport."""
    if (
        packet.tx_us - previous.tx_us >= HEARTBEAT_US
        or packet.state != previous.state
        or packet.weather != previous.weather
        or len(packet.threats) != len(previous.threats)
    ):
        return True
    for a, b in zip(previous.threats, packet.threats, strict=True):
        if (
            a.kind != b.kind
            or (a.azimuth_cdeg < 0) != (b.azimuth_cdeg < 0)
            or (a.ttc_ms <= 2000) != (b.ttc_ms <= 2000)
        ):
            return True
    return False


@dataclass
class Receiver:
    # One receiver per paired session across all bearers. A new pairing starts blank.
    session: Session
    packet: HazardPacket | None = field(default=None, init=False)
    last_rx_us: int | None = field(default=None, init=False)

    def accept(self, delivery: Delivery, now_us: int) -> bool:
        return self.accept_parts(delivery.wire, delivery.tag, now_us)

    def accept_parts(self, wire: bytes | memoryview, tag: bytes | memoryview, now_us: int) -> bool:
        if not hmac.compare_digest(self.session.tag(wire), tag):
            return False
        try:
            packet = HazardPacket.decode(wire)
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
            if (
                packet.observed_us == self.packet.observed_us
                and packet.threats
                and packet.threats != self.packet.threats
            ):
                return False
        if self.last_rx_us is not None and now_us < self.last_rx_us:
            return False
        self.packet, self.last_rx_us = packet, now_us
        return True

    def stale(self, now_us: int) -> bool:
        return (
            self.packet is None
            or self.last_rx_us is None
            or not 0 <= now_us - self.last_rx_us <= WATCHDOG_US
            or not 0 <= now_us - self.packet.observed_us <= WATCHDOG_US
        )
