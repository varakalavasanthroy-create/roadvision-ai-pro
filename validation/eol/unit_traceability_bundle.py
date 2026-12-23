"""Sign canonical station records and require complete coverage of the expected batch."""
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from validation.hil.evidence_schema import (
    MOCK,
    ROOT,
    EvidenceRecord,
    canonical,
    digest,
    record,
    source_revision,
)

Signer = Callable[[bytes], str]
Verifier = Callable[[bytes, str], bool]
STATIONS = ("EOL-1", "EOL-2", "EOL-3", "EOL-4")


@dataclass(frozen=True)
class Unit:
    serial: str
    hardware_revision: str
    calibration_digest: str
    firmware_version: str
    component_lots: tuple[tuple[str, str], ...]

    def __post_init__(self) -> None:
        if not re.fullmatch("[a-f0-9]{64}", self.calibration_digest):
            raise ValueError("invalid calibration digest")
        labels = [self.serial, self.hardware_revision, self.firmware_version]
        if not self.component_lots or len(dict(self.component_lots)) != len(self.component_lots):
            raise ValueError("missing or duplicate component lots")
        labels.extend(v for pair in self.component_lots for v in pair)
        if not all(isinstance(v, str) and v.strip() == v and v for v in labels):
            raise ValueError("missing identity")


@dataclass(frozen=True)
class StationResult:
    unit: Unit
    station: str
    artifact: str
    evidence: EvidenceRecord
    signature: str

    def signed_bytes(self) -> bytes:
        return canonical(["RoadVision/EOL/v1", self.station, asdict(self.unit),
                          self.artifact, asdict(self.evidence)])


def finish(unit: Unit, station: str, source: str, req: str, hazard: str,
           readings: dict[str, object], checks: Mapping[str, bool], sign: Signer) -> StationResult:
    if station not in STATIONS or not checks:
        raise ValueError("missing station or checks")
    passed = sum(v is True for v in checks.values())
    artifact = canonical({"readings": readings, "checks": checks}).decode()
    revision = source_revision(Path(source).resolve().relative_to(ROOT).as_posix(),
                               "validation/eol/unit_traceability_bundle.py")
    ev = record(req, hazard, station, revision, passed, f"= {len(checks)} checks passed",
                len(checks), "PASS" if passed == len(checks) else "FAIL", artifact,
                evidence_type=MOCK, hardware=unit.hardware_revision, reviewer="mock station oracle")
    unsigned = StationResult(unit, station, artifact, ev, "")
    signature = sign(unsigned.signed_bytes())
    if not signature:
        raise ValueError("missing station signature")
    return StationResult(unit, station, artifact, ev, signature)


@dataclass(frozen=True)
class Bundle:
    unit: Unit
    records: tuple[StationResult, ...]
    bundle_digest: str


def assemble(expected: Sequence[Unit], results: Sequence[StationResult],
             trust: Mapping[str, Verifier]) -> dict[str, Bundle]:
    units = {u.serial: u for u in expected}
    if not units or len(units) != len(expected) or set(trust) != set(STATIONS):
        raise ValueError("missing or duplicate identity or trust anchor")
    groups: dict[str, dict[str, StationResult]] = {s: {} for s in units}
    for r in results:
        serial, station, ev = r.unit.serial, r.station, r.evidence
        if (units.get(serial) != r.unit or station not in trust or station in groups[serial]
                or ev.test_case_id != station or ev.hardware_revision != r.unit.hardware_revision
                or ev.evidence_type != MOCK or ev.disposition != "PASS"
                or ev.measured_value != ev.sample_count or not ev.verify(r.artifact)
                or not r.signature or trust[station](r.signed_bytes(), r.signature) is not True):
            raise ValueError("untrusted, failed, duplicate or mismatched station record")
        groups[serial][station] = r
    if any(set(group) != set(STATIONS) for group in groups.values()):
        raise ValueError("incomplete station coverage")
    bundles = {}
    for serial, group in groups.items():
        ordered = tuple(group[k] for k in STATIONS)
        bundles[serial] = Bundle(units[serial], ordered, digest([asdict(r) for r in ordered]))
    return bundles
