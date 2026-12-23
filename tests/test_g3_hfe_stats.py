"""Synthetic margins exercise the evaluator. No participant records."""
from dataclasses import asdict, replace

import pytest

from validation.hfe_g3.g3_stats_evaluator import (
    CONDITIONS,
    Design,
    Driver,
    Pair,
    evaluate,
    paired_bounds,
)

PLAN = Design(40, 0.05, 5, True, True, True)
PAIR = Pair("clear", 950, 700, .25, .26, 50, 52, (.5, .9), 1, 0)


def cohort(pair: Pair = PAIR) -> list[Driver]:
    pairs = tuple(replace(pair, condition=c) for c in CONDITIONS)
    return [Driver(f"SIL-{i}", 20+i, True, None if i % 2 else -2, True, pairs)
            for i in range(40)]


def test_paired_effect_and_evidence() -> None:
    drivers = cohort()
    result = evaluate(drivers, PLAN)
    assert result.disposition == "PASS" and result.paired_n == 40
    assert len(result.records) == 7 and result.response_lower_ms == 250
    assert all(len(asdict(r)) == 13 and r.evidence_type == "SIL_HARNESS_PASS"
               for r in result.records)
    mixed = [replace(d, pairs=tuple(replace(p, reference_ms=950+i, aided_ms=700+i)
                                    for p in d.pairs)) for i, d in enumerate(drivers)]
    assert evaluate(mixed, PLAN).response_lower_ms == 250
    # t(.95, 2) = 2.91998558. This distinguishes a paired Student bound from a z bound.
    assert paired_bounds([1., 2., 3.])[2] == pytest.approx(2 + 2.91998558 / 3**0.5)


@pytest.mark.parametrize("pair", [
    replace(PAIR, glances_s=(1.,)), replace(PAIR, glances_s=(0.1, 1.5)),
    replace(PAIR, aided_ms=700.1), replace(PAIR, aided_sdlp_m=.30),
    replace(PAIR, aided_tlx=55), replace(PAIR, visible_frames=1),
])
def test_endpoint_failure(pair: Pair) -> None:
    assert evaluate(cohort(pair), PLAN).disposition == "FAIL"


@pytest.mark.parametrize("metric", ["sdlp", "tlx"])
def test_mean_inside_margin_but_upper_bound_fails(metric: str) -> None:
    drivers = cohort()
    for i in range(40):
        p = (replace(PAIR, aided_sdlp_m=0.39 if i % 2 else 0.19) if metric == "sdlp"
             else replace(PAIR, aided_tlx=64 if i % 2 else 44))
        drivers[i] = replace(drivers[i], pairs=tuple(replace(p, condition=c) for c in CONDITIONS))
    result = evaluate(drivers, PLAN)
    assert result.disposition == "FAIL"
    assert [r.test_case_id for r in result.records if r.disposition == "FAIL"] == [metric+"_upper95"]


@pytest.mark.parametrize("plan", [
    replace(PLAN, required_n=41), replace(PLAN, power_approved=False),
    replace(PLAN, ethics_approved=False), replace(PLAN, margins_approved=False),
])
def test_approvals_and_power(plan: Design) -> None:
    assert evaluate(cohort(), plan).disposition == "INCONCLUSIVE"


def test_missing_and_withdrawn() -> None:
    group = cohort()
    for changed in (replace(group[0], age=66), replace(group[0], magnetic_rx_d=-12.01),
                    replace(group[0], magnetic_rx_d=6.01), replace(group[0], consent=False),
                    replace(group[0], licensed_in_india=False), replace(group[0], pairs=(PAIR,)),
                    replace(group[0], pairs=(PAIR,)*4), group[1]):
        assert evaluate([changed, *group[1:]], PLAN).disposition == "INCONCLUSIVE"
    assert evaluate(group[:-1], PLAN).disposition == "INCONCLUSIVE"
    assert evaluate([replace(d, magnetic_rx_d=None) for d in group],
                    PLAN).disposition == "INCONCLUSIVE"
    withdrawn = Driver("removed", 35, True, None, False, (), withdrawn=True)
    assert evaluate([*group, withdrawn], PLAN).disposition == "INCONCLUSIVE"
    result = evaluate([*group, replace(withdrawn, withdrawal_logged=True)], PLAN)
    assert result.disposition == "PASS" and result.withdrawals == 1
    assert evaluate(cohort(replace(PAIR, critical_faults=0)), PLAN).disposition == "INCONCLUSIVE"
    assert evaluate(cohort(replace(PAIR, visible_frames=1))[:1], PLAN).disposition == "FAIL"
    with pytest.raises(ValueError):
        replace(PLAN, required_n=39)
