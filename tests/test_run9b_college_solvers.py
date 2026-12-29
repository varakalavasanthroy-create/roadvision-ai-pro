"""Native acceptance gates fail closed when solver evidence is unavailable."""

from __future__ import annotations

import csv
import hashlib
import math
from pathlib import Path
from typing import Any

import pytest

from mechanical.ansys.thermal_cfd.run9b_fluent_native import net_value
from mechanical.ansys.thermal_cfd.run9b_git_audit import audit_entry
from validation.virtual_lab.test_release_acceptance import (
    BASE,
    REPORTS,
    finite,
    report,
    require_native,
    require_number,
)


@pytest.mark.parametrize("name", list(REPORTS))
def test_release_claim_tracks_native_evidence(name: str) -> None:
    """Executed solvers and failed/open design requirements remain separate."""
    data = report(name)
    if data["requirements_status"] == "PASS":
        require_native(data)
    else:
        reason = data["requirements_status"] if data["status"] == "NATIVE_SOLVER_PASS" else data["status"]
        with pytest.raises(AssertionError, match=reason):
            require_native(data)


@pytest.mark.parametrize("name", list(REPORTS))
def test_honest_evidence_and_physical_gate_labels(name: str) -> None:
    data = report(name)
    assert data["schema_version"] == 1
    assert all(value == "PHYSICAL_GATE_OPEN" for value in data["physical_gates"].values())
    assert {"hardware", "EMC", "optical_lab", "BIS_WPC"} <= data["physical_gates"].keys()
    if data["status"].startswith("BLOCKED_"):
        assert data["native_run_attempted"] is False
        assert data["requirements_status"] == "OPEN"
        assert data["blockers"]


def test_mapdl_native_coupon_provenance_and_metrics() -> None:
    data = report("mapdl")
    assert data["status"] == "NATIVE_SOLVER_PASS"
    assert data["software_version"] == "2026 R1            Build: 26.1       Update: UP20260202"
    source_dir = BASE / "mechanical/ansys/structural_fea"
    for key, stem in (("glasses", "glasses_frame_fit_apdl"), ("mount", "pod_mount_120kmh_apdl")):
        run = data["runs"][key]
        assert run["exit_code"] == 0 and run["error_count"] == 0 and run["warning_count"] == 0
        # MAPDL hashed the CRLF input on the college desktop. Git stores LF.
        raw = (source_dir / f"{stem}.mac").read_bytes()
        original = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        assert run["input_sha256"] == hashlib.sha256(original).hexdigest()
        assert len(run["transcript_sha256"]) == 64
    rows = data["glasses"]["cases"]
    assert [row["head_width_mm"] for row in rows] == [134, 145, 156]
    assert all(rows[i]["clamp_n"] < rows[i + 1]["clamp_n"] for i in range(2))
    assert data["glasses"]["first_unloaded_coupon_mode_hz"] > 0
    assert len(data["mount"]["cases"]) == 6
    assert {(r["case_id"], r["path_id"]) for r in data["mount"]["cases"]} == {
        (c, p) for c in (1, 2, 3) for p in (1, 2)
    }
    for row in data["mount"]["cases"]:
        assert all(finite(v) and v > 0 for v in row.values())
        assert math.isclose(row["drag_n"], 3.9445, abs_tol=1e-6)
    for product, filename in (
        ("glasses", "mapdl_fit_metrics.csv"),
        ("mount", "mapdl_mount_metrics.csv"),
    ):
        with (source_dir / "outputs" / filename).open(newline="") as handle:
            csv_rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(handle)]
        assert csv_rows == data[product]["cases"]
    for image in ("glasses_von_mises.png", "pod_mount_120kmh_stress.png"):
        assert (source_dir / "outputs" / image).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_incomplete_geometry_does_not_prove_yield_or_fos() -> None:
    data = report("mapdl")
    assert data["requirements_status"] == "OPEN_MODEL_SCOPE"
    assert data["glasses"]["az91d_peak_von_mises_pa"] is None
    assert data["glasses"]["zero_plastic_yielding_verified"] is None
    if "assembly" in data:
        assert data["assembly"]["screening_acceptance"] == "FAIL_FOS_BELOW_2"
        assert data["mount"]["factor_of_safety_min"] < 2
    else:
        assert data["mount"]["factor_of_safety_min"] is None
    assert data["mount"]["no_permanent_deformation_verified"] is None


def test_thermal_screen_remains_separate_and_high_power_needs_derating() -> None:
    data = report("fluent")
    if not data["converged"]:
        assert data["T_skin_max_c"] is None and data["T_brow_max_c"] is None
    rows = {row["power_w"]: row for row in data["analytical_screen_only"]}
    assert rows[0.5625]["upper_c_including_uncertainty"] == 41.0
    assert rows[0.65]["upper_c_including_uncertainty"] == 41.42
    assert rows[0.65]["threshold_pass"] is False
    assert all(row["status"] == "SCREENING_ONLY" for row in rows.values())


def test_hfss_plan_is_not_native_optimization() -> None:
    data = report("hfss")
    assert data["native_samples_count"] == 0
    assert data["t_wall_opt_mm"] is None and data["d_gap_opt_mm"] is None
    assert data["native_effective_peak_eirp_dbm"] is None
    out = BASE / REPORTS["hfss"]
    with out.with_name("hfss_optimization_sweep.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 289
    assert len({(r["t_wall_mm"], r["d_gap_mm"]) for r in rows}) == 289
    assert all(
        r["status"] == "BLOCKED_SOLVER_UNAVAILABLE" and not r["dry_worst_s11_db"] for r in rows
    )
    with out.with_name("hfss_s_params.csv").open(newline="") as handle:
        assert list(csv.DictReader(handle)) == []


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf"), True, "40.0"])
def test_missing_or_nonfinite_metrics_cannot_pass(bad: Any) -> None:
    with pytest.raises(AssertionError, match="nonfinite"):
        require_number({"temperature": bad}, "temperature")


@pytest.mark.parametrize("status", ["SCREENING_ONLY", "BLOCKED_AUTHENTICATION", "NOT_RUN"])
def test_only_native_execution_can_enter_acceptance(status: str) -> None:
    with pytest.raises(AssertionError, match="Native execution"):
        require_native(
            {"status": status, "software_version": "fixture", "requirements_status": "PASS"}
        )


@pytest.mark.parametrize(
    "name,size",
    [
        ("docs/SRS_ARCHITECTURE_C.md", 100),
        ("mechanical/ansys/rf_hfss_openems/outputs/openems_s_params.csv", 100),
        ("mechanical/ansys/thermal_cfd/outputs/result.cas.h5", 100),
        ("mechanical/ansys/thermal_cfd/outputs/result.dat.gz", 100),
        ("mechanical/ansys/structural_fea/outputs/result.rst", 100),
        ("mechanical/ansys/structural_fea/outputs/result.db", 100),
        ("mechanical/ansys/rf_hfss_openems/hfss_model.aedtresults/hfss_field.json", 100),
        ("mechanical/cad/fusion360/outputs/exterior_pod.step", 10_000_000),
        ("mechanical/ansys/thermal_cfd/outputs/fluent_thermal_summary.json", 50_000_001),
    ],
)
def test_staging_guard_rejects_unowned_and_heavy_artifacts(name: str, size: int) -> None:
    assert audit_entry(name, size)


def test_staging_guard_allows_compact_native_summaries() -> None:
    assert audit_entry(REPORTS["mapdl"], 5000) == []
    assert audit_entry("mechanical/cad/fusion360/outputs/exterior_pod.step", 9_999_999) == []


def test_nonlinear_assembly_records_failed_secondary_path() -> None:
    data = report("mapdl")["assembly"]
    assert data["status"] == "NATIVE_SOLVER_PASS"
    assert data["error_count"] == data["warning_count"] == 0
    assert data["geometric_nonlinearity"] is True
    assert data["plastic_material_model"] is False
    assert len(data["cases"]) == 10
    for row in data["cases"]:
        assert math.isclose(row["fos"], row["yield_pa"] / row["peak_vm_pa"], rel_tol=1e-9)
    assert data["factor_of_safety_min"] == min(row["fos"] for row in data["cases"])
    assert data["governing"]["step"] == 2 and data["governing"]["mat"] == 3
    assert data["factor_of_safety_min"] == pytest.approx(1.01635952)
    assert {r["mat"] for r in data["failed_materials"]} == {3, 4}
    deck = BASE / "mechanical/ansys/structural_fea/pod_mount_120kmh_full_assembly.mac"
    assert data["input_sha256"] == hashlib.sha256(deck.read_bytes()).hexdigest()


def test_fluent_appended_reports_select_latest_without_discarding_history(tmp_path: Path) -> None:
    path = tmp_path / "flux.txt"
    path.write_text("Net -0.003\nNet -0.0002\n")
    assert net_value(path) == -0.0002
    assert path.read_text() == "Net -0.003\nNet -0.0002\n"
    path.write_text("No native report\n")
    with pytest.raises(ValueError, match="Invalid native report"):
        net_value(path)


def test_resumed_artifact_hashes() -> None:
    for name in ("mapdl", "fluent"):
        data = report(name)
        for filename, expected in data.get("artifacts_sha256", {}).items():
            target = (BASE / REPORTS[name]).with_name(filename)
            assert hashlib.sha256(target.read_bytes()).hexdigest() == expected


def test_native_fluent_failures_do_not_become_accepted_steady_temperatures() -> None:
    data = report("fluent")
    assert data["status"] == "NATIVE_SOLVER_FAIL"
    assert data["requirements_status"] == "OPEN_CONVERGENCE"
    assert data["native_run_attempted"] is True and data["converged"] is False
    assert data["T_skin_max_c"] is None and data["T_brow_max_c"] is None
    assert data["native_minus_run8_bound_c"] is None
    assert {r["power_w"] for r in data["cases"]} == {0.5, 0.5625, 0.65}
    for row in data["cases"]:
        assert row["status"] == "NATIVE_SOLVER_FAIL"
        assert row["source_power_verified"] is True
        assert row["converged"] is False
        assert row["coupled_wall_pairs"] == 7
        assert len(row["interface_conditions"]) == 14
        assert row["last_residuals"]["continuity"] > row["residual_criteria"]["continuity"]
        assert row["T_skin_max_c"] > 41
        assert row["thermal_limit_pass"] is False
    assert max(row["energy_imbalance_fraction"] for row in data["cases"]) > 0.01


def test_regenerated_bundle_manifest_matches_all_current_inputs() -> None:
    import json

    path = BASE / "mechanical/ansys/thermal_cfd/outputs/run9b_manifest_verification.json"
    data = json.loads(path.read_text("utf8"))
    assert data["status"] == "INPUT_HASH_VERIFIED" and data["file_count"] == 26
    assert len(data["checks"]) == 26
    assert all(row["match"] and row["expected_sha256"] == row["actual_sha256"]
               for row in data["checks"].values())
