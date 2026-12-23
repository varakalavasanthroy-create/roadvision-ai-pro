"""Verify signed image identities before accepting host update recovery and integration."""
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256

from protocol.hazard_packet import Kind
from validation.eol.unit_traceability_bundle import Signer, StationResult, Unit, Verifier, finish
from validation.hil.evidence_schema import canonical
from validation.hil.hil_replay_harness import Trace, replay


@dataclass(frozen=True)
class Firmware:
    role: str
    revision: str
    version: str
    abi: int
    image: bytes
    signature: str

    def identity(self) -> bytes:
        return canonical(["RoadVision/firmware/v1", self.role, self.revision, self.version,
                          self.abi, sha256(self.image).hexdigest()])


@dataclass(frozen=True)
class Reading:
    pod: Firmware
    glasses: Firmware
    capture_to_light_ms: float
    station_loopback_ok: bool


def run(unit: Unit, read: Callable[[], Reading], verify_firmware: Verifier,
        sign: Signer) -> StationResult:
    r = read()
    checks = {"loopback": r.station_loopback_ok is True and 0 < r.capture_to_light_ms <= 120}
    observations: dict[str, object] = {"loopback_ms": r.capture_to_light_ms}
    for role, firmware in (("pod", r.pod), ("glasses", r.glasses)):
        identity = firmware.identity()
        observations[role] = [identity.decode(), firmware.signature]
        checks[role] = (firmware.role == role and firmware.revision == unit.hardware_revision
                        and firmware.version == unit.firmware_version and firmware.abi == 2
                        and bool(firmware.image) and bool(firmware.signature)
                        and verify_firmware(identity, firmware.signature) is True)
    if all(checks.values()):
        enabled, withdrawn = replay([Trace(1_000_000, 1, ota="interrupted"),
                                     Trace(1_001_000, 2, hazard=None)])
        checks["rollback"] = enabled.output.compatible
        checks["functional"] = (enabled.enabled and enabled.output.hazards == (Kind.FCW,)
                                and enabled.output.chime == "right" and not withdrawn.enabled
                                and withdrawn.output.chime == "silent" and withdrawn.output.accepted)
    return finish(unit, "EOL-4", __file__, "C-08", "H-01", observations, checks, sign)
