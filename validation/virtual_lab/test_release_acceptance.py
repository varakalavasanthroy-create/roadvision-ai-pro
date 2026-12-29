"""Regression tests for evidence and strict release policy, including expected blockers.

Product release is evaluated by python -m validation.virtual_lab.solver_acceptance.
That command must still exit 1 for the current unqualified product.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from typing import Any

import pytest

from validation.virtual_lab import solver_acceptance
from validation.virtual_lab.solver_acceptance import (
    BASE,
    OPEN,
    REPORTS,
    mapdl_metrics,
    release_decision,
    report,
    strict_release,
    validate_evidence,
    validate_hfss,
)


@pytest.mark.release_gate
@pytest.mark.parametrize("name", list(REPORTS))
def test_release_gate_reports_current_evidence_disposition(name: str) -> None:
    data = report(name)
    validate_evidence(name, data)
    decision = release_decision(name, data)
    assert decision["status"] == "BLOCKED" and decision["blockers"]
    assert decision["native_status"] == data["status"]
    assert decision["requirements_status"] == data["requirements_status"]
    assert set(decision["physical_gates"].values()) == {OPEN}
    with pytest.raises(AssertionError):
        strict_release(name, data)


@pytest.mark.parametrize("name", list(REPORTS))
def test_scope_and_physical_flags_cannot_be_promoted(name: str) -> None:
    original = report(name)
    for field, value in (("requirements_status", "PASS"),
                         ("physical_gates", {k: "PASS" for k in original["physical_gates"]})):
        data = copy.deepcopy(original)
        data[field] = value
        with pytest.raises(AssertionError):
            validate_evidence(name, data)


@pytest.mark.parametrize("name,path,value", [
    ("fluent", ("T_skin_max_c",), 41.01),
    ("fluent", ("cases", 0, "last_residuals", "continuity"), .002),
    ("fluent", ("cases", 0, "energy_imbalance_fraction"), .01),
    ("fluent", ("cases", 0, "native_source_power_w"), .4),
    ("fluent", ("cases", 0, "skin_drift_since_previous_block_c"), None),
    ("fluent", ("cases", 0, "T_skin_raw_max_c"), float("nan")),
    ("fluent", ("temperature_includes_uncertainty",), False),
    ("fluent", ("converged",), False),
    ("mapdl", ("mount", "factor_of_safety_min"), 10),
    ("mapdl", ("glasses", "zero_plastic_yielding_verified"), True),
    ("mapdl", ("mount", "no_permanent_deformation_verified"), True),
    ("mapdl", ("assembly", "input_sha256"), "0" * 64),
    ("spaceclaim", ("products", "glasses", "total_mass_g"), 44.01),
    ("spaceclaim", ("products", "glasses", "rear_fraction"), .49),
    ("spaceclaim", ("products", "pod", "total_mass_g"), 340.01),
    ("spaceclaim", ("products", "pod", "bounding_box_mm"), [116, 68, 42]),
    ("spaceclaim", ("software_version",), "Autodesk Fusion 360 fixture"),
    ("spaceclaim", ("radome", "hfss_optimized"), True),
    ("hfss", ("native_samples_count",), 1),
    ("hfss", ("t_wall_opt_mm",), 1.1),
    ("hfss", ("native_effective_peak_eirp_dbm",), 40),
])
def test_malformed_or_false_evidence_cannot_become_a_valid_blocked_report(
    name: str, path: tuple[str | int, ...], value: Any,
) -> None:
    data = copy.deepcopy(report(name))
    parent: Any = data
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = value
    # A release BLOCKED result must not swallow corrupt data or a failed target.
    with pytest.raises(AssertionError):
        release_decision(name, data)


def test_retention_limit_still_rejects_a_self_consistent_fos_below_two() -> None:
    data = copy.deepcopy(report("mapdl"))
    row = data["assembly"]["cases"][0]
    row["fos"] = 1.99
    row["peak_vm_pa"] = row["yield_pa"] / 1.99
    with pytest.raises(AssertionError, match="Retention FoS"):
        mapdl_metrics(data)


@pytest.mark.parametrize("name", ["fluent", "mapdl", "spaceclaim"])
def test_qualification_flags_alone_cannot_close_physical_gates(name: str) -> None:
    data = copy.deepcopy(report(name))
    data["requirements_status"] = "PASS"
    if name == "fluent":
        data["full_product_geometry_verified"] = True
        data["mesh_sensitivity"]["formal_grid_independence_established"] = True
    elif name == "mapdl":
        data["glasses"].update({"zero_plastic_yielding_verified": True,
                                "az91d_peak_von_mises_pa": 1e6, "full_assembly_first_mode_hz": 50})
        data["mount"]["no_permanent_deformation_verified"] = True
    else:
        data["products"]["pod"]["ip67_gasket_and_d5_clearance_verified"] = True
    with pytest.raises(AssertionError, match=OPEN):
        strict_release(name, data)


def rf_fixture() -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Synthetic unit fixture only; never exported as native project evidence."""
    rows = [{"frequency_ghz": str(77 + index / 10), "water_film_mm": str(film),
             "status": "NATIVE_SOLVER_PASS", "t_wall_mm": "1.1", "d_gap_mm": "1.9",
             "s11_db": "-12", "s21_db": "-0.5", "two_way_insertion_loss_db": "1.0"}
            for film in (0.0, .1, .2) for index in range(41)]
    data = {"status": "NATIVE_SOLVER_PASS", "requirements_status": "PASS",
            "software_version": "synthetic unit fixture", "t_wall_opt_mm": 1.1, "d_gap_opt_mm": 1.9,
            "native_effective_average_eirp_dbm": 35.23, "native_effective_peak_eirp_dbm": 40,
            "dry_worst_s11_db": -12, "dry_worst_two_way_insertion_loss_db": 1,
            "wet_worst_two_way_insertion_loss_db": 1, "native_samples_count": len(rows)}
    return data, rows


def test_strict_rf_gate_accepts_complete_numeric_fixture() -> None:
    validate_hfss(*rf_fixture())


@pytest.mark.parametrize("field,bad", [
    ("native_effective_average_eirp_dbm", 50), ("native_effective_peak_eirp_dbm", 55),
    ("dry_worst_s11_db", -9.99), ("dry_worst_two_way_insertion_loss_db", 1.501),
    ("wet_worst_two_way_insertion_loss_db", float("nan")),
])
def test_strict_rf_limits_are_unchanged(field: str, bad: float) -> None:
    data, rows = rf_fixture()
    data[field] = bad
    with pytest.raises(AssertionError):
        validate_hfss(data, rows)


def test_strict_rf_gate_rejects_duplicate_frequency_even_with_expected_row_count() -> None:
    data, rows = rf_fixture()
    rows[1] = rows[0].copy()
    with pytest.raises(AssertionError):
        validate_hfss(data, rows)


def test_strict_rf_gate_rejects_a_frequency_outside_the_requested_band() -> None:
    data, rows = rf_fixture()
    rows[0]["frequency_ghz"] = "76.99"
    with pytest.raises(AssertionError, match="RF frequency"):
        validate_hfss(data, rows)


@pytest.mark.parametrize("args", [[], ["--check-evidence"]])
def test_cli_corrupt_evidence_is_an_error_not_an_expected_release_blocker(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], args: list[str],
) -> None:
    def invalid_report() -> dict[str, Any]:
        raise AssertionError("Artifact mismatch")

    monkeypatch.setattr(solver_acceptance, "release_report", invalid_report)
    monkeypatch.setattr(sys, "argv", ["solver_acceptance", *args])
    assert solver_acceptance.main() == 2
    data = json.loads(capsys.readouterr().out)
    assert data["evidence_validation"] == "FAIL" and data["product_release"] == "BLOCKED"
    assert data["errors"] == ["Artifact mismatch"]


def test_release_cli_stays_blocked_while_evidence_check_passes() -> None:
    for args, code in (([], 1), (["--check-evidence"], 0)):
        result = subprocess.run([sys.executable, "-m", "validation.virtual_lab.solver_acceptance", *args],
                                cwd=BASE, capture_output=True, text=True, check=False)
        assert result.returncode == code, result.stderr
        data = json.loads(result.stdout)
        assert data["evidence_validation"] == "PASS" and data["product_release"] == "BLOCKED"
        assert set(data["workflows"]) == set(REPORTS)
        assert all(d["status"] == "BLOCKED" for d in data["workflows"].values())
