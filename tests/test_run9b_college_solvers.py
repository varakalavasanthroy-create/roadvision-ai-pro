"""Native acceptance gates fail closed when solver evidence is unavailable."""

from __future__ import annotations

import copy
import csv
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import pytest

from mechanical.ansys.thermal_cfd.run9b_fluent_native import net_value
from mechanical.ansys.thermal_cfd.run9b_git_audit import audit_entry, traceability_errors
from mechanical.ansys.thermal_cfd.run9b_thermal_revision import mesh
from mechanical.ansys.thermal_cfd.summarize_run9b_revision import accepted, skin_limit_pass
from mechanical.cad.fusion360.run9b_spaceclaim import reference_volume_centroid, revised_design
from validation.virtual_lab.solver_acceptance import (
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
        assert data["assembly"]["screening_acceptance"] == "SCREENING_PASS"
        assert data["mount"]["factor_of_safety_min"] >= 2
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


def test_nonlinear_assembly_passes_both_load_paths_without_relaxing_loads() -> None:
    data = report("mapdl")["assembly"]
    assert data["status"] == "NATIVE_SOLVER_PASS"
    assert data["error_count"] == data["warning_count"] == 0
    assert data["geometric_nonlinearity"] is True
    assert data["plastic_material_model"] is False
    assert len(data["cases"]) == 10
    for row in data["cases"]:
        assert math.isclose(row["fos"], row["yield_pa"] / row["peak_vm_pa"], rel_tol=1e-9)
    assert data["factor_of_safety_min"] == min(row["fos"] for row in data["cases"])
    assert data["governing"]["step"] == 2 and data["governing"]["mat"] == 4
    assert data["factor_of_safety_min"] >= 2
    assert data["failed_materials"] == []
    assert data["strap_section_mm"] == [4, 16]
    assert data["load_spreader_mm"] == [24, 32, 4]
    assert data["loads_or_material_allowables_relaxed"] is False
    prior = json.loads((BASE / "mechanical/ansys/structural_fea/outputs/mapdl_revision1_failed.json").read_text())
    old = {(r["step"], r["mat"]): r for r in prior["assembly"]["cases"]}
    assert min(r["fos"] for r in old.values()) < 2
    for row in data["cases"]:
        assert row["yield_pa"] == old[(row["step"], row["mat"])]["yield_pa"]
        assert row["ultimate_pa"] == old[(row["step"], row["mat"])]["ultimate_pa"]
    deck = BASE / "mechanical/ansys/structural_fea/pod_mount_120kmh_full_assembly.mac"
    assert data["input_sha256_lf"] == hashlib.sha256(deck.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    assert len(data["input_sha256"]) == 64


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
    cad_path = BASE / "mechanical/cad/fusion360/outputs/spaceclaim_mass_cog_report.json"
    cad = json.loads(cad_path.read_text())
    for filename, expected in cad["artifacts_sha256"].items():
        assert hashlib.sha256(cad_path.with_name(filename).read_bytes()).hexdigest() == expected


def test_native_fluent_failures_do_not_become_accepted_steady_temperatures() -> None:
    data = json.loads((BASE / "mechanical/ansys/thermal_cfd/outputs/fluent_revision1_failed.json").read_text())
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


def test_preserved_baseline_bundle_manifest_matches_all_26_files() -> None:
    path = BASE / "mechanical/ansys/thermal_cfd/outputs/run9b_manifest_verification.json"
    data = json.loads(path.read_text("utf8"))
    assert data["status"] == "INPUT_HASH_VERIFIED" and data["file_count"] == 26
    assert len(data["checks"]) == 26
    assert all(row["match"] and row["expected_sha256"] == row["actual_sha256"]
               for row in data["checks"].values())


def test_native_thermal_target_includes_all_powers_airflows_and_sensitivities() -> None:
    data = report("fluent")
    assert data["status"] == "NATIVE_SOLVER_PASS" and data["converged"] is True
    assert data["requirements_status"] == "OPEN_MODEL_SCOPE"
    assert data["thermal_limit_pass"] is True
    assert 38 <= data["T_skin_max_c"] <= 41.0
    assert data["margin_below_43_c"] >= 2.0
    assert data["T_skin_max_c"] == max(row["T_skin_max_c"] for row in data["cases"])
    assert data["margin_below_43_c"] == pytest.approx(43 - data["T_skin_max_c"])
    assert data["native_minus_run8_bound_c"] == pytest.approx(data["T_skin_max_c"] - 41)
    assert data["sampled_airflow_ms"] == [.05, .5]
    assert len(data["cases"]) == 10
    for run in data["runs"]:
        rows = [row for row in data["cases"] if row["run_id"] == run["id"]]
        powers = {.65} if run["mesh"].get("expanded_domain") else {.5, .5625, .65}
        assert {r["power_w"] for r in rows} == powers
        assert run["mesh"]["volumes_m3"]["heat_source_pcb_0p65w"] == pytest.approx(4.2e-6)
    for row in data["cases"]:
        assert accepted(row)
        assert row["thermal_limit_pass"] is True
        assert row["T_skin_max_c"] <= 41
        assert row["native_source_power_w"] == pytest.approx(row["power_w"], abs=1e-6)
        assert row["energy_imbalance_fraction"] == pytest.approx(abs(row["native_energy_net_w"]) / row["power_w"])
        assert row["T_skin_max_c"] == pytest.approx(row["T_skin_raw_max_c"] + .30)
    assert data["mesh_sensitivity"]["fine_cells"] == 8 * data["mesh_sensitivity"]["coarse_cells"]
    assert data["mesh_sensitivity"]["skin_difference_c"] <= .30
    assert data["mesh_sensitivity"]["domain_difference_c"] <= .30
    assert data["mesh_sensitivity"]["formal_grid_independence_established"] is False
    assert data["geometry"]["skin_temperature_prescribed"] is False
    assert data["geometry"]["body_heat_sink"] is False


@pytest.mark.parametrize("mutation", ["hot", "unbalanced", "residual", "missing", "nan", "heat_sink"])
def test_thermal_acceptance_rejects_incomplete_or_unconverged_native_metrics(mutation: str) -> None:
    row = copy.deepcopy(report("fluent")["cases"][0])
    if mutation == "hot":
        row["T_skin_max_c"] = 41.2
        row["T_skin_raw_max_c"] = 40.9
        assert accepted(row)  # Numerical convergence cannot grant the temperature target.
    elif mutation == "unbalanced":
        row["energy_imbalance_fraction"] = .02
    elif mutation == "residual":
        row["last_residuals"]["continuity"] = .002
    elif mutation == "missing":
        row["skin_drift_since_previous_block_c"] = None
    elif mutation == "nan":
        row["T_skin_raw_max_c"] = float("nan")
    else:
        first = next(iter(row["skin_contact_conditions"]))
        row["skin_contact_conditions"][first]["heat_flux"]["value"] = -20
    assert not skin_limit_pass(row)


def test_explicit_pad_mesh_preserves_heat_source_and_two_insulating_supports(tmp_path: Path) -> None:
    result = mesh(tmp_path / "test.msh")
    assert result["cells"] == 4420
    assert result["volumes_m3"]["heat_source_pcb_0p65w"] == pytest.approx(4.2e-6)
    assert len(result["skin_zones_in_mesh"]) == 4
    for name in ("tr90_nose_left", "tr90_nose_right"):
        assert result["volumes_m3"][name] == pytest.approx((5 * 11 * 1 + .5 * .5 * 9) * 1e-9)


def test_spaceclaim_native_mass_balance_and_pod_envelope() -> None:
    path = BASE / "mechanical/cad/fusion360/outputs/spaceclaim_mass_cog_report.json"
    data = json.loads(path.read_text())
    assert data["status"] == "NATIVE_SOLVER_PASS" and data["exit_code"] == 0
    assert "2026.1.0.0" in data["software_version"] and "2026.1.53248.53377" in data["software_version"]
    assert data["requirements_status"] == "PASS_MASS_BALANCE_ENVELOPE"
    glasses, pod = data["products"]["glasses"], data["products"]["pod"]
    assert 0 < glasses["total_mass_g"] <= 44
    assert .50 <= glasses["rear_fraction"] <= .55
    assert 0 < pod["total_mass_g"] <= 340
    assert all(0 < a <= b + 1e-6 for a, b in zip(pod["bounding_box_mm"], [115, 68, 42], strict=True))
    design = revised_design()
    for name, product in data["products"].items():
        assert product["mass_and_balance_or_envelope_pass"] is True
        mass, moment = 0.0, 0.0
        for native, part in zip(product["parts"], design["parts"][name], strict=True):
            volume, centroid = reference_volume_centroid(part)
            assert native["volume_mm3"] == pytest.approx(volume)
            assert native["centroid_mm"] == pytest.approx(centroid)
            mass += volume * part["density"] / 1000
            moment += volume * part["density"] / 1000 * centroid[1]
        mass += sum(p[1] for p in design["payloads"][name])
        moment += sum(p[1] * p[2] for p in design["payloads"][name])
        assert product["total_mass_g"] == pytest.approx(mass)
        assert product["cog_y_mm"] == pytest.approx(moment / mass)
        step = path.with_name(product["step"])
        assert 0 < step.stat().st_size < 10_000_000
        assert step.read_text("ascii", errors="replace").startswith("ISO-10303-21;")
        assert set(product["views"]) == {"front", "right", "top"}
        assert all(isinstance(view, str) for view in product["views"].values())
    assert data["radome"]["hfss_optimized"] is False and data["radome"]["wall_mm"] == 2
    assert set(data["physical_gates"].values()) == {"PHYSICAL_GATE_OPEN"}


def test_nose_pads_and_supports_clear_existing_rx_clip_and_waveguide() -> None:
    parts = revised_design()["parts"]["glasses"]
    keepouts = [p for p in parts if p["name"] in {"Magnetic Rx clip", "Waveguide 0.7 mm"}]
    for part in parts:
        if not (part["name"].startswith("TR90 nose")):
            continue
        a = part["box"]
        for keepout in keepouts:
            b = keepout["box"]
            overlap = math.prod(max(0, min(a[i] + a[i + 3], b[i] + b[i + 3]) - max(a[i], b[i])) for i in range(3))
            assert overlap == 0, (part["name"], keepout["name"])


def test_box_csg_subtracts_intersecting_cutouts_once() -> None:
    # The new steel pocket overlaps the existing enclosure cavity.
    volume, cog = reference_volume_centroid({"box": [0, 0, 0, 10, 10, 10],
                                            "cuts": [[0, 0, 0, 6, 10, 10], [4, 0, 0, 4, 10, 10]]})
    assert volume == 200
    assert cog == [9, 5, 5]


def test_integration_audit_allows_only_run9_traceability_annotations() -> None:
    before = [{"req_id": "C-03", "requirement": "Skin <=41 C", "status": "PHYSICAL_GATE_OPEN"}]
    after = [{**before[0], "status": "PHYSICAL_GATE_OPEN / Run 9 · PHYSICAL_GATE_OPEN"}]
    assert traceability_errors({"run8": "locked", "run9_virtual": "old"},
                               {"run8": "locked", "run9_virtual": "updated"}, before, after) == []


@pytest.mark.parametrize("mutation", ["source_lock", "requirement", "row_loss", "base_status"])
def test_integration_audit_rejects_changes_to_source_locks_and_requirements(mutation: str) -> None:
    before = [{"req_id": "C-03", "requirement": "Skin <=41 C", "status": "PHYSICAL_GATE_OPEN"}]
    after = copy.deepcopy(before)
    register: dict[str, object] = {"run8": "locked"}
    if mutation == "source_lock":
        register["run8"] = "changed"
    elif mutation == "row_loss":
        after = []
    elif mutation == "base_status":
        after[0]["status"] = "PASS"
    else:
        after[0]["requirement"] = "Skin <=43 C"
    assert traceability_errors({"run8": "locked"}, register, before, after)
