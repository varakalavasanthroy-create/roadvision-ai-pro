"""Native acceptance gates fail closed when solver evidence is unavailable."""

from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import pytest

from mechanical.ansys.thermal_cfd.run9b_git_audit import audit_entry

BASE = Path(__file__).resolve().parents[1]
REPORTS = {
    "fluent": "mechanical/ansys/thermal_cfd/outputs/fluent_thermal_summary.json",
    "mapdl": "mechanical/ansys/structural_fea/outputs/mapdl_fea_summary.json",
    "hfss": "mechanical/ansys/rf_hfss_openems/outputs/hfss_radome_summary.json",
    "fusion360": "mechanical/cad/fusion360/outputs/fusion360_mass_cog_report.json",
}


def report(name: str) -> dict[str, Any]:
    result: dict[str, Any] = json.loads((BASE / REPORTS[name]).read_text("utf8"))
    return result


def finite(value: Any) -> bool:
    return isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value)


def require_number(data: dict[str, Any], key: str) -> float:
    assert finite(data.get(key)), f"Missing or nonfinite native metric: {key}"
    return float(data[key])


def require_native(data: dict[str, Any]) -> None:
    assert data["status"] == "NATIVE_SOLVER_PASS", f"Native execution: {data['status']}"
    assert data["software_version"], "Exact native software version is required"
    assert data["requirements_status"] == "PASS", (
        f"Architecture C acceptance: {data['requirements_status']}"
    )


def validate_fluent(data: dict[str, Any]) -> None:
    require_native(data)
    assert data["converged"] is True
    assert data["temperature_includes_uncertainty"] is True
    assert data["ambient_c"] == 38.0
    assert 38.0 <= require_number(data, "T_skin_max_c") <= 41.0
    assert require_number(data, "T_brow_max_c") >= 38.0
    assert require_number(data, "margin_below_43_c") >= 2.0
    assert math.isclose(data["margin_below_43_c"], 43 - data["T_skin_max_c"], abs_tol=1e-6)
    assert {0.5, 0.65} <= {r["power_w"] for r in data["cases"]}
    for row in data["cases"]:
        assert row["converged"] is True
        assert require_number(row, "T_skin_max_c") <= 41.0
    assert finite(data["native_minus_run8_bound_c"])


def validate_mapdl(data: dict[str, Any]) -> None:
    require_native(data)
    glasses = data["glasses"]
    assert glasses["zero_plastic_yielding_verified"] is True
    for key in ("max_clamp_force_n_per_temple", "tr90_peak_von_mises_pa",
                "az91d_peak_von_mises_pa", "peak_deflection_m", "first_unloaded_coupon_mode_hz"):
        assert require_number(glasses, key) > 0
    assert require_number(data["mount"], "factor_of_safety_min") >= 2.0
    assert data["mount"]["no_permanent_deformation_verified"] is True
    assert data["mount"]["speed_kmh"] == 120.0


def validate_hfss(data: dict[str, Any], rows: list[dict[str, str]]) -> None:
    require_native(data)
    assert 0.8 <= require_number(data, "t_wall_opt_mm") <= 2.4
    assert 1.2 <= require_number(data, "d_gap_opt_mm") <= 2.8
    assert require_number(data, "native_effective_average_eirp_dbm") < 50.0
    assert require_number(data, "native_effective_peak_eirp_dbm") < 55.0
    assert require_number(data, "dry_worst_s11_db") <= -10.0
    assert 0 <= require_number(data, "dry_worst_two_way_insertion_loss_db") <= 1.5
    assert require_number(data, "wet_worst_two_way_insertion_loss_db") >= 0
    assert len(rows) == data["native_samples_count"] > 0
    for film in (0.0, 0.1, 0.2):
        samples = [r for r in rows if math.isclose(float(r["water_film_mm"]), film)]
        assert {round(float(r["frequency_ghz"]) * 10) for r in samples} == set(range(770, 811))
        assert len(samples) == 41, "Duplicate or missing frequency samples"
        for row in samples:
            assert row["status"] == "NATIVE_SOLVER_PASS"
            assert float(row["t_wall_mm"]) == data["t_wall_opt_mm"]
            assert float(row["d_gap_mm"]) == data["d_gap_opt_mm"]
            s11, s21, loss = map(float, (row["s11_db"], row["s21_db"],
                                       row["two_way_insertion_loss_db"]))
            assert all(map(math.isfinite, (s11, s21, loss)))
            assert s21 <= 0 and math.isclose(loss, -2 * s21, abs_tol=1e-6)
            if film == 0:
                assert s11 <= -10.0 and 0 <= loss <= 1.5


def validate_fusion(data: dict[str, Any]) -> None:
    require_native(data)
    assert data["geometry_built"] is True
    assert 0 < require_number(data["glasses"], "mass_g") <= 44.0
    assert 0.50 <= require_number(data["glasses"], "rear_fraction") <= 0.55
    assert 0 < require_number(data["pod"], "mass_g") <= 340.0
    envelope = data["pod"]["bounding_box_mm"]
    assert len(envelope) == 3
    assert all(finite(x) and 0 < x <= y for x, y in zip(envelope, [115, 68, 42], strict=True))
    assert data["pod"]["ip67_gasket_and_d5_clearance_verified"] is True


@pytest.mark.parametrize("name", list(REPORTS))
def test_native_architecture_c_acceptance(name: str) -> None:
    """These are release gates: blocked evidence must fail, never skip or pass."""
    data = report(name)
    if name == "fluent":
        validate_fluent(data)
    elif name == "mapdl":
        validate_mapdl(data)
    elif name == "fusion360":
        validate_fusion(data)
    else:
        with (BASE / REPORTS[name]).with_name("hfss_s_params.csv").open(newline="") as handle:
            validate_hfss(data, list(csv.DictReader(handle)))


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
        assert run["input_sha256"] == hashlib.sha256((source_dir / f"{stem}.mac").read_bytes()).hexdigest()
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
    for product, filename in (("glasses", "mapdl_fit_metrics.csv"),
                              ("mount", "mapdl_mount_metrics.csv")):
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
    assert data["mount"]["factor_of_safety_min"] is None
    assert data["mount"]["no_permanent_deformation_verified"] is None


def test_thermal_screen_remains_separate_and_high_power_needs_derating() -> None:
    data = report("fluent")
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
    assert all(r["status"] == "BLOCKED_SOLVER_UNAVAILABLE" and not r["dry_worst_s11_db"] for r in rows)
    with out.with_name("hfss_s_params.csv").open(newline="") as handle:
        assert list(csv.DictReader(handle)) == []


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf"), True, "40.0"])
def test_missing_or_nonfinite_metrics_cannot_pass(bad: Any) -> None:
    with pytest.raises(AssertionError, match="nonfinite"):
        require_number({"temperature": bad}, "temperature")


@pytest.mark.parametrize("status", ["SCREENING_ONLY", "BLOCKED_AUTHENTICATION", "NOT_RUN"])
def test_only_native_execution_can_enter_acceptance(status: str) -> None:
    with pytest.raises(AssertionError, match="Native execution"):
        require_native({"status": status, "software_version": "fixture", "requirements_status": "PASS"})


@pytest.mark.parametrize("name,size", [
    ("docs/SRS_ARCHITECTURE_C.md", 100),
    ("mechanical/ansys/rf_hfss_openems/outputs/openems_s_params.csv", 100),
    ("mechanical/ansys/thermal_cfd/outputs/result.cas.h5", 100),
    ("mechanical/ansys/thermal_cfd/outputs/result.dat.gz", 100),
    ("mechanical/ansys/structural_fea/outputs/result.rst", 100),
    ("mechanical/ansys/structural_fea/outputs/result.db", 100),
    ("mechanical/ansys/rf_hfss_openems/hfss_model.aedtresults/hfss_field.json", 100),
    ("mechanical/cad/fusion360/outputs/exterior_pod.step", 10_000_000),
    ("mechanical/ansys/thermal_cfd/outputs/fluent_thermal_summary.json", 50_000_001),
])
def test_staging_guard_rejects_unowned_and_heavy_artifacts(name: str, size: int) -> None:
    assert audit_entry(name, size)


def test_staging_guard_allows_compact_native_summaries() -> None:
    assert audit_entry(REPORTS["mapdl"], 5000) == []
    assert audit_entry("mechanical/cad/fusion360/outputs/exterior_pod.step", 9_999_999) == []
