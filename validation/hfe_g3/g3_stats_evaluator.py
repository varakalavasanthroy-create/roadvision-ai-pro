"""Stage 10B paired analysis. The host runner issues simulation records only."""
from collections import Counter
from dataclasses import asdict, dataclass
from importlib import import_module
from math import isclose, isfinite, sqrt
from statistics import fmean, stdev

from validation.hil.evidence_schema import (
    Disposition,
    EvidenceRecord,
    record,
    source_revision,
)

CONDITIONS = ("clear", "glare", "night", "fog")
ALPHA = 0.05


@dataclass(frozen=True)
class Design:
    required_n: int
    sdlp_margin_m: float
    tlx_margin: float
    power_approved: bool
    ethics_approved: bool
    margins_approved: bool

    def __post_init__(self) -> None:
        if (type(self.required_n) is not int or self.required_n < 40
                or not all(isfinite(x) and x > 0 for x in (self.sdlp_margin_m, self.tlx_margin))):
            raise ValueError("invalid enrollment floor or non-inferiority margin")


@dataclass(frozen=True)
class Pair:
    condition: str
    reference_ms: float
    aided_ms: float
    reference_sdlp_m: float
    aided_sdlp_m: float
    reference_tlx: float
    aided_tlx: float
    glances_s: tuple[float, ...]
    critical_faults: int
    visible_frames: int

    def complete(self) -> bool:
        continuous = (self.reference_ms, self.aided_ms, self.reference_sdlp_m,
                      self.aided_sdlp_m, self.reference_tlx, self.aided_tlx, *self.glances_s)
        return (bool(self.glances_s) and all(isfinite(v) and v >= 0 for v in continuous)
                and min(self.reference_ms, self.aided_ms, *self.glances_s) > 0
                and max(self.reference_tlx, self.aided_tlx) <= 100
                and type(self.critical_faults) is int and self.critical_faults > 0
                and type(self.visible_frames) is int and self.visible_frames >= 0)


@dataclass(frozen=True)
class Driver:
    study_id: str
    age: int
    licensed_in_india: bool
    magnetic_rx_d: float | None
    consent: bool
    pairs: tuple[Pair, ...]
    withdrawn: bool = False
    withdrawal_logged: bool = False

    def complete(self) -> bool:
        return (20 <= self.age <= 65 and self.licensed_in_india is True
                and (self.magnetic_rx_d is None or -12 <= self.magnetic_rx_d <= 6)
                and self.consent is True and len(self.pairs) == len(CONDITIONS)
                and {p.condition for p in self.pairs} == set(CONDITIONS)
                and all(p.complete() for p in self.pairs))


@dataclass(frozen=True)
class Analysis:
    disposition: Disposition
    paired_n: int
    withdrawals: int
    records: tuple[EvidenceRecord, ...]
    response_lower_ms: float | None = None


def paired_bounds(differences: list[float]) -> tuple[float, float, float]:
    """Mean and two one-sided 95% Student bounds, one difference per driver."""
    n = len(differences)
    if n < 2 or not all(isfinite(v) for v in differences):
        raise ValueError("need independent finite driver differences")
    critical = float(import_module("scipy.stats").t.ppf(1 - ALPHA, df=n-1))
    delta = critical * stdev(differences) / sqrt(n)
    mean = fmean(differences)
    return mean, mean - delta, mean + delta


def evaluate(drivers: list[Driver], design: Design) -> Analysis:
    revision = source_revision("validation/hfe_g3/g3_stats_evaluator.py",
                               "docs/G3_HFE_PREREGISTERED_PROTOCOL.md")
    ids = Counter(d.study_id.strip() for d in drivers)
    withdrawn = sum(d.withdrawn for d in drivers)
    complete = [d for d in drivers if not d.withdrawn and d.complete()
                and d.study_id.strip() and ids[d.study_id.strip()] == 1]
    n = len(complete)
    strata = {d.magnetic_rx_d is not None for d in complete}
    ready = (design.ethics_approved is True and design.power_approved is True
             and design.margins_approved is True and n >= design.required_n
             and len(strata) == 2 and n + withdrawn == len(drivers)
             and all(d.withdrawal_logged and not d.pairs for d in drivers if d.withdrawn)
             and all(key and count == 1 for key, count in ids.items()))
    # A safety stop from a retained observation survives an incomplete cohort.
    visible = sum(p.visible_frames for d in drivers if not d.withdrawn and d.consent
                  for p in d.pairs if p.visible_frames > 0)
    artifact = {"design": asdict(design), "withdrawals": withdrawn,
                "complete": [asdict(d) for d in complete], "visible": visible,
                "enrolled": len(drivers), "ready": ready}
    result: Disposition = "PASS" if ready else "INCONCLUSIVE"
    records = [record("G3", "H-04", "cohort", revision, n,
                      f">= {design.required_n} complete drivers, both strata and approvals",
                      len(drivers), result, artifact)]
    if not ready:
        if visible:
            records.append(record("C-08", "H-01", "visible", revision, visible,
                                  "0 visible frames", len(drivers), "FAIL", artifact))
        return Analysis("FAIL" if visible else "INCONCLUSIVE", n, withdrawn, tuple(records))

    mean_glance = fmean(fmean(fmean(p.glances_s) for p in d.pairs) for d in complete)
    longest = max(g for d in complete for p in d.pairs for g in p.glances_s)
    response = paired_bounds([fmean(p.reference_ms - p.aided_ms for p in d.pairs)
                              for d in complete])
    sdlp = paired_bounds([fmean(p.aided_sdlp_m - p.reference_sdlp_m for p in d.pairs)
                         for d in complete])
    tlx = paired_bounds([fmean(p.aided_tlx - p.reference_tlx for p in d.pairs)
                        for d in complete])
    for name, value, limit, unit, relation, spread in (
        ("mean_glance", mean_glance, 1.0, "s", "<", 0.0),
        ("max_glance", longest, 1.5, "s", "<", 0.0),
        ("response", response[0], 250.0, "ms", ">=", response[2] - response[0]),
        ("sdlp_upper95", sdlp[2], design.sdlp_margin_m, "m", "<", sdlp[2] - sdlp[0]),
        ("tlx_upper95", tlx[2], design.tlx_margin, "points", "<", tlx[2] - tlx[0]),
        ("visible", float(visible), 0.0, "frames", "=", 0.0),
    ):
        if relation == "<":
            passed = value < limit and not isclose(value, limit, rel_tol=0, abs_tol=1e-12)
        elif relation == ">=":
            passed = value >= limit
        else:
            passed = value == limit
        safety = name == "visible"
        records.append(record("C-08" if safety else "G3", "H-01" if safety else "H-04",
                              name, revision, value, f"{relation} {limit} {unit}", n,
                              "PASS" if passed else "FAIL", artifact, uncertainty=spread))
    return Analysis("PASS" if all(r.disposition == "PASS" for r in records) else "FAIL",
                    n, withdrawn, tuple(records), response[1])
