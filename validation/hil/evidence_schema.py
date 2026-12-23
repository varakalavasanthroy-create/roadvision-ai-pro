"""Master Plan 5.5. Canonical records bind the complete input and result artifact."""
import hashlib
import json
import math
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Literal

Disposition = Literal["PASS", "FAIL", "BLOCKED", "INCONCLUSIVE"]
SIL = "SIL_HARNESS_PASS"
MOCK = "MOCKED_STATION_PASS"
ROOT = Path(__file__).resolve().parents[2]


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def source_revision(*files: str) -> str:
    return digest({p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in files})


@dataclass(frozen=True)
class EvidenceRecord:
    requirement_id: str
    hazard_id: str
    test_case_id: str
    hardware_revision: str
    software_revision: str
    evidence_type: str
    measured_value: float | None
    acceptance_limit: str
    measurement_uncertainty: float | None
    sample_count: int
    evidence_digest: str
    reviewer: str
    disposition: Disposition

    def __post_init__(self) -> None:
        for f in fields(self):
            if f.name not in {"measured_value", "measurement_uncertainty", "sample_count"}:
                value = getattr(self, f.name)
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"missing {f.name}")
        if self.disposition not in ("PASS", "FAIL", "BLOCKED", "INCONCLUSIVE"):
            raise ValueError("unknown disposition")
        if type(self.sample_count) is not int or self.sample_count < 0:
            raise ValueError("invalid denominator")
        if not re.fullmatch("[0-9a-f]{64}", self.evidence_digest):
            raise ValueError("expected evidence SHA-256")
        for x in (self.measured_value, self.measurement_uncertainty):
            if x is not None and (type(x) not in (int, float) or not math.isfinite(x)):
                raise ValueError("non-finite observation")
        if self.measurement_uncertainty is not None and self.measurement_uncertainty < 0:
            raise ValueError("negative uncertainty")
        if self.disposition == "PASS" and (not self.sample_count or self.measured_value is None
                                           or self.measurement_uncertainty is None):
            raise ValueError("missing evidence cannot pass")

    def verify(self, artifact: object) -> bool:
        values = asdict(self)
        original: str = values.pop("evidence_digest")
        return original == digest([values, artifact])


def record(req: str, hazard: str, case: str, revision: str, value: float | None,
           limit: str, n: int, result: Disposition, artifact: object, *,
           uncertainty: float | None = 0.0, evidence_type: str = SIL,
           hardware: str = "HOST-SIM", reviewer: str = "automated local oracle") -> EvidenceRecord:
    if evidence_type not in (SIL, MOCK):
        raise ValueError("local runners cannot issue physical evidence")
    values = dict(requirement_id=req, hazard_id=hazard, test_case_id=case,
                  software_revision=revision, hardware_revision=hardware,
                  measured_value=value, acceptance_limit=limit, sample_count=n,
                  measurement_uncertainty=uncertainty, evidence_type=evidence_type,
                  reviewer=reviewer, disposition=result)
    return EvidenceRecord(req, hazard, case, hardware, revision, evidence_type, value,
                          limit, uncertainty, n, digest([values, artifact]), reviewer, result)
