from dataclasses import asdict
from itertools import product

import pytest

from datasets.pipelines.ontology import CLASSES
from pod.fusion_kalman import ODD_RANGE
from protocol.hazard_packet import Kind, State
from simulation.scenarios.carla_adapter import OfflineCarla
from simulation.scenarios.scenario_runner import MODES, run_library, transitions
from validation.hil.evidence_schema import SIL, digest


def test_no_carla_dependency() -> None:
    with pytest.raises(RuntimeError, match="disabled"):
        OfflineCarla().connect()


def test_every_state_pair_observed_in_firmware() -> None:
    assert set(transitions()) == set(product(State, repeat=2))


def test_reproducible_scenarios_and_risk_coverage() -> None:
    results = run_library()
    assert len(results) == len({(r.case, r.mode) for r in results}) == 34
    assert digest([asdict(r) for r in results]) == digest([asdict(r) for r in run_library()])
    assert len({r.configuration_digest for r in results}) == 1
    assert all(r.actual.measured_optical_us is None and r.evidence_type == SIL for r in results)
    expected = {f"H-{n:02}" for n in range(1, 6)} | {f"RV-{n:02}" for n in range(1, 11)}
    for mode in MODES:
        group = [r for r in results if r.mode == mode]
        assert {r.label for r in group} == set(CLASSES)
        assert {risk for r in group for risk in r.risks} == expected
    special = {r.case: r for r in results if r.mode == "compound"}
    assert special["wet_glare"].actual.output.state == State.CRITICAL_FAULT
    assert special["night_cattle"].actual.output.hazards == (Kind.FCW,)
    assert not special["monsoon"].actual.output.hazards
    assert "Reposition" in special["adjacent"].actual.guidance
    assert special["wet80"].actual.output.hazards == (Kind.FCW,)
    assert special["wet100"].advisory == ODD_RANGE
    assert not special["wet100"].actual.output.hazards
    for k in ("flooded", "identity_swap", "occluded", "reflection"):
        assert not special[k].actual.output.hazards
