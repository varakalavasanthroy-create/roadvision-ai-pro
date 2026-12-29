"""Validate solver evidence; the default CLI is a strict, fail-closed release gate.

Valid evidence may describe successful surrogate execution or an unavailable
solver. Neither constitutes product release. --check-evidence checks the data
contract only; the default command exits 1 while release is blocked.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any

from mechanical.cad.fusion360.run9b_spaceclaim import reference_volume_centroid, revised_design

BASE = Path(__file__).resolve().parents[2]
REPORTS = {
    "fluent": "mechanical/ansys/thermal_cfd/outputs/fluent_thermal_summary.json",
    "mapdl": "mechanical/ansys/structural_fea/outputs/mapdl_fea_summary.json",
    "hfss": "mechanical/ansys/rf_hfss_openems/outputs/hfss_radome_summary.json",
    "spaceclaim": "mechanical/cad/fusion360/outputs/spaceclaim_mass_cog_report.json",
}
OPEN = "PHYSICAL_GATE_OPEN"
SCOPES = {"fluent": "OPEN_MODEL_SCOPE", "mapdl": "OPEN_MODEL_SCOPE",
          "hfss": "OPEN", "spaceclaim": "PASS_MASS_BALANCE_ENVELOPE"}
RESIDUAL_LIMITS = {"continuity": 1e-3, "x-velocity": 1e-3, "y-velocity": 1e-3,
                   "z-velocity": 1e-3, "energy": 1e-6}


def report(name: str) -> dict[str, Any]:
    result: dict[str, Any] = json.loads((BASE / REPORTS[name]).read_text("utf8"))
    return result


def finite(value: Any) -> bool:
    return isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value)


def require_number(data: dict[str, Any], key: str) -> float:
    assert finite(data.get(key)), f"Missing or nonfinite native metric: {key}"
    return float(data[key])


def close(actual: float, expected: float, message: str) -> None:
    assert finite(actual) and finite(expected) and math.isclose(
        actual, expected, rel_tol=1e-9, abs_tol=1e-8,
    ), message


def execution(data: dict[str, Any]) -> None:
    assert data["status"] == "NATIVE_SOLVER_PASS", f"Native execution: {data['status']}"
    assert isinstance(data.get("software_version"), str) and data["software_version"].strip(), (
        "Exact native software version is required"
    )


def require_native(data: dict[str, Any]) -> None:
    """Retain the strict architecture acceptance prerequisite for release validators."""
    execution(data)
    assert data["requirements_status"] == "PASS", (
        f"Architecture C acceptance: {data['requirements_status']}"
    )


def open_gates(data: dict[str, Any]) -> None:
    gates = data["physical_gates"]
    assert {"hardware", "EMC", "optical_lab", "BIS_WPC"} <= gates.keys(), "Missing physical gates"
    assert set(gates.values()) == {OPEN}, "Unsubstantiated physical qualification"


def artifacts(name: str, data: dict[str, Any]) -> None:
    directory = (BASE / REPORTS[name]).parent
    expected = data.get("artifacts_sha256", {})
    required = {
        "fluent": {"fluent_residuals.csv", "fluent_skin_faces.json", "fluent_skin_temp_contour.png"},
        "mapdl": {"mapdl_fit_metrics.csv", "mapdl_mount_metrics.csv", "mapdl_assembly_fos.csv",
                  "glasses_von_mises.png", "pod_mount_120kmh_fos.png"},
        "spaceclaim": {f"spaceclaim_{p}{suffix}" for p in ("glasses", "pod")
                       for suffix in (".step", "_front.png", "_top.png", "_right.png")},
    }[name]
    assert required <= expected.keys(), f"{name} missing artifact hashes"
    for filename, digest in expected.items():
        path = directory / filename
        assert path.resolve().parent == directory.resolve(), "Artifact outside solver output folder"
        assert isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest), "Invalid SHA-256"
        assert path.is_file() and 0 < path.stat().st_size <= 50_000_000, f"Missing/oversize {filename}"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, f"Artifact mismatch: {filename}"
        if path.suffix == ".png":
            assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"), "Invalid PNG"


def fluent_metrics(data: dict[str, Any]) -> None:
    assert data["native_run_attempted"] is True and data["converged"] is True
    assert data["ambient_c"] == 38.0 and data["requested_power_range_w"] == [.5, .65]
    assert data["temperature_includes_uncertainty"] is True and data["uncertainty_c"] == .30
    rows = data["cases"]
    assert rows and {r["power_w"] for r in rows} == {.5, .5625, .65}, "Fluent power coverage"
    assert {r["inlet_velocity_ms"] for r in rows} == {.05, .5}, "Fluent airflow coverage"
    identities = {(r["run_id"], r["case"]) for r in rows}
    assert len(identities) == len(rows), "Duplicate Fluent case"
    for run in data["runs"]:
        cases = [r for r in rows if r["run_id"] == run["id"]]
        powers = {.65} if run["mesh"].get("expanded_domain") else {.5, .5625, .65}
        assert {r["power_w"] for r in cases} == powers, "Incomplete Fluent run"
        close(run["mesh"]["volumes_m3"]["heat_source_pcb_0p65w"], 4.2e-6, "Heat source volume")
    for row in rows:
        assert row["status"] == "NATIVE_SOLVER_PASS" and row["converged"] is True
        assert row["ambient_c"] == 38 and row["source_power_verified"] is True
        assert row["temperature_includes_uncertainty"] is True and row["uncertainty_c"] == .30
        skin = require_number(row, "T_skin_max_c")
        assert 38 <= skin <= 41.0, "Skin temperature exceeds Architecture C limit"
        close(skin, require_number(row, "T_skin_raw_max_c") + .30, "Skin uncertainty omitted")
        close(require_number(row, "margin_below_43_c"), 43 - skin, "Burn margin inconsistent")
        assert row["thermal_limit_pass"] is True and row["margin_below_43_c"] >= 2
        assert require_number(row, "T_brow_max_c") >= 38
        assert 0 <= require_number(row, "energy_imbalance_fraction") < .001, "Energy imbalance"
        assert abs(require_number(row, "skin_drift_since_previous_block_c")) < .01, "Unstable temperature"
        close(require_number(row, "native_source_power_w"), row["power_w"], "Native source power")
        close(abs(require_number(row, "native_energy_net_w")) / row["power_w"],
              row["energy_imbalance_fraction"], "Native energy balance inconsistent")
        for variable, limit in RESIDUAL_LIMITS.items():
            assert 0 <= require_number(row["last_residuals"], variable) <= limit, f"Residual {variable}"
        contacts = row["skin_contact_conditions"]
        assert len(contacts) == 8 and all(
            wall["thermal_condition"] == "Heat Flux" and wall["heat_flux"]["value"] == 0
            for wall in contacts.values()
        ), "Skin heat sink or incomplete contacts"
        assert row["coupled_wall_pairs"] == 11 and len(row["interface_conditions"]) == 22
        assert set(row["interface_conditions"].values()) == {"Coupled"}, "Uncoupled interface"
        assert row["flow_held_fixed_after_convergence"] is False
    close(require_number(data, "T_skin_max_c"), max(r["T_skin_max_c"] for r in rows), "Skin aggregate")
    close(require_number(data, "T_skin_raw_max_c"), max(r["T_skin_raw_max_c"] for r in rows), "Raw aggregate")
    close(require_number(data, "T_brow_max_c"), max(r["T_brow_max_c"] for r in rows), "Brow aggregate")
    close(require_number(data, "margin_below_43_c"), 43 - data["T_skin_max_c"], "Burn margin")
    assert data["margin_below_43_c"] >= 2 and data["thermal_limit_pass"] is True
    assert data["thermal_target_status"] == "PASS_TESTED_CASES"
    close(require_number(data, "native_minus_run8_bound_c"), data["T_skin_max_c"] - 41, "Run 8 comparison")
    comparison = data["run8_correlation"]
    upper = max(r["T_skin_max_c"] for r in rows if r["power_w"] == .5625)
    close(comparison["native_upper_c"], upper, "Run 8 matched-power comparison")
    close(comparison["difference_c"], upper - 41, "Run 8 difference")
    sensitivity = data["mesh_sensitivity"]
    assert 0 <= require_number(sensitivity, "skin_difference_c") <= .30
    assert 0 <= require_number(sensitivity, "domain_difference_c") <= .30
    assert data["geometry"]["skin_temperature_prescribed"] is False
    assert data["geometry"]["body_heat_sink"] is False
    directory = (BASE / REPORTS["fluent"]).parent
    with (directory / "fluent_residuals.csv").open(newline="") as handle:
        history = list(csv.DictReader(handle))
    last: dict[tuple[str, str], dict[str, str]] = {}
    seen: dict[tuple[tuple[str, str], int], dict[str, str]] = {}
    for sample in history:
        key = sample["run_id"], sample["case"]
        iteration = int(sample["iteration"])
        assert key in identities, "Unknown residual sample"
        # Fluent repeats the last monitor sample when an iteration block resumes.
        # Preserve those native events, accepting only byte-equivalent numeric rows.
        assert (key, iteration) not in seen or seen[(key, iteration)] == sample, "Conflicting residual sample"
        seen[(key, iteration)] = sample
        assert all(math.isfinite(float(sample[v])) and float(sample[v]) >= 0 for v in RESIDUAL_LIMITS)
        if key not in last or iteration > int(last[key]["iteration"]):
            last[key] = sample
    assert last.keys() == identities, "Residual coverage"
    for row in rows:
        sample = last[(row["run_id"], row["case"])]
        assert int(sample["iteration"]) == row["iteration"], "Residual final iteration"
        for variable in RESIDUAL_LIMITS:
            close(float(sample[variable]), row["last_residuals"][variable], "Residual table mismatch")


def mapdl_metrics(data: dict[str, Any]) -> None:
    glasses, mount, assembly = data["glasses"], data["mount"], data["assembly"]
    for key in ("max_clamp_force_n_per_temple", "tr90_peak_von_mises_pa", "peak_deflection_m",
                "first_unloaded_coupon_mode_hz"):
        assert require_number(glasses, key) > 0
    assert [r["head_width_mm"] for r in glasses["cases"]] == [134, 145, 156]
    assert len(mount["cases"]) == 6 and mount["speed_kmh"] == 120
    assert {(r["case_id"], r["path_id"]) for r in mount["cases"]} == {
        (c, p) for c in (1, 2, 3) for p in (1, 2)
    }
    rows = assembly["cases"]
    assert len(rows) == 10 and {(r["step"], r["mat"]) for r in rows} == {
        (s, m) for s in (1, 2) for m in range(1, 6)
    }, "Independent MAPDL load-path coverage"
    allowables = {1: 160e6, 2: 40e6, 3: 25e6, 4: 205e6, 5: 205e6}
    for row in rows:
        assert row["yield_pa"] == allowables[row["mat"]], "Unqualified yield allowable"
        assert require_number(row, "peak_vm_pa") > 0
        close(require_number(row, "fos"), row["yield_pa"] / row["peak_vm_pa"], "FoS inconsistent")
        assert row["fos"] >= 2.0, "Retention FoS below Architecture C limit"
    worst = min(rows, key=lambda r: r["fos"])
    assert assembly["governing"] == worst and assembly["failed_materials"] == []
    close(require_number(assembly, "factor_of_safety_min"), worst["fos"], "Assembly FoS aggregate")
    close(require_number(mount, "factor_of_safety_min"), worst["fos"], "Mount FoS aggregate")
    assert assembly["screening_acceptance"] == "SCREENING_PASS" and mount["retention_strength_screen_pass"] is True
    assert assembly["loads_or_material_allowables_relaxed"] is False
    assert assembly["geometric_nonlinearity"] is True and assembly["plastic_material_model"] is False
    assert assembly["material_allowables_qualification"] == OPEN
    assert glasses["zero_plastic_yielding_verified"] is None and glasses["az91d_peak_von_mises_pa"] is None
    assert glasses["full_assembly_first_mode_hz"] is None and mount["no_permanent_deformation_verified"] is None
    source = BASE / "mechanical/ansys/structural_fea/pod_mount_120kmh_full_assembly.mac"
    assert hashlib.sha256(source.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == assembly["input_sha256_lf"]
    assert assembly["input_snapshot"] == "mechanical/ansys/structural_fea/inputs/run9b_revision2_executed.mac"
    snapshot = (BASE / assembly["input_snapshot"]).read_bytes()
    assert hashlib.sha256(snapshot).hexdigest() == assembly["input_sha256"], "Executed MAPDL input hash"
    assert hashlib.sha256(snapshot.replace(b"\r\n", b"\n")).hexdigest() == assembly["input_sha256_lf"]
    for kind, stem in (("glasses", "glasses_frame_fit_apdl"), ("mount", "pod_mount_120kmh_apdl")):
        source = BASE / f"mechanical/ansys/structural_fea/{stem}.mac"
        raw = source.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        run = data["runs"][kind]
        assert hashlib.sha256(raw).hexdigest() == run["input_sha256"], "MAPDL coupon source"
    for run in [assembly, *data["runs"].values()]:
        assert run["status"] == "NATIVE_SOLVER_PASS"
        assert run["exit_code"] == run["error_count"] == run["warning_count"] == 0
        assert run["version"] == data["software_version"]
    directory = (BASE / REPORTS["mapdl"]).parent
    for filename, expected in (("mapdl_assembly_fos.csv", rows), ("mapdl_fit_metrics.csv", glasses["cases"]),
                                ("mapdl_mount_metrics.csv", mount["cases"])):
        with (directory / filename).open(newline="") as handle:
            actual = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(handle)]
        assert actual == expected, "MAPDL table mismatch"


def spaceclaim_metrics(data: dict[str, Any]) -> None:
    assert "SpaceClaim" in data["software_version"], "SpaceClaim evidence required"
    assert data["native_run_attempted"] is True and data["exit_code"] == 0
    products = data["products"]
    assert set(products) == {"glasses", "pod"}
    design = revised_design()
    directory = (BASE / REPORTS["spaceclaim"]).parent
    for name, product in products.items():
        assert product["mass_and_balance_or_envelope_pass"] is True
        assert 0 <= require_number(product, "independent_csg_volume_max_relative_error") <= 1e-8
        mass, moment = 0.0, 0.0
        for row, part in zip(product["parts"], design["parts"][name], strict=True):
            assert row["name"] == part["name"] and row["density_g_cm3"] == part["density"]
            volume, centroid = reference_volume_centroid(part)
            close(require_number(row, "volume_mm3"), volume, "Native CAD volume")
            for a, b in zip(row["centroid_mm"], centroid, strict=True):
                close(a, b, "Native CAD centroid")
            part_mass = volume * part["density"] / 1000
            close(require_number(row, "mass_g"), part_mass, "Native CAD material mass")
            mass += part_mass
            moment += part_mass * centroid[1]
        close(product["native_geometry_mass_g"], mass, "CAD geometry mass aggregate")
        payload = sum(p[1] for p in design["payloads"][name])
        close(product["lumped_payload_mass_g"], payload, "Payload counted incorrectly")
        mass += payload
        moment += sum(p[1] * p[2] for p in design["payloads"][name])
        close(require_number(product, "total_mass_g"), mass, "CAD total mass")
        close(require_number(product, "cog_y_mm"), moment / mass, "CAD CoG")
        assert 0 < mass <= (44 if name == "glasses" else 340), "Architecture C mass limit"
        if name == "glasses":
            rear = require_number(product, "rear_fraction")
            assert .50 <= rear <= .55, "Architecture C longitudinal balance"
            close(rear, product["cog_y_mm"] / 140, "Balance aggregate")
        envelope = [max(p["max_mm"][axis] for p in product["parts"])
                    - min(p["min_mm"][axis] for p in product["parts"]) for axis in range(3)]
        for a, b in zip(product["bounding_box_mm"], envelope, strict=True):
            close(a, b, "CAD bounds aggregate")
        if name == "pod":
            assert all(0 < a <= b + 1e-6 for a, b in zip(envelope, [115, 68, 42], strict=True)), "Pod envelope"
        step = directory / product["step"]
        assert step.name == f"spaceclaim_{name}.step" and 0 < step.stat().st_size < 10_000_000
        assert product["step_bytes"] == step.stat().st_size
        content = step.read_bytes()
        assert content.startswith(b"ISO-10303-21;") and content.rstrip().endswith(b"END-ISO-10303-21;")
        assert product["views"] == {v: f"spaceclaim_{name}_{v}.png" for v in ("front", "top", "right")}
    assert data["radome"]["hfss_optimized"] is False and data["radome"]["wall_mm"] == 2.0


def blocked_hfss(data: dict[str, Any]) -> None:
    assert data["status"] == "BLOCKED_SOLVER_UNAVAILABLE" and data["software_version"] is None
    assert data["native_run_attempted"] is False and data["native_samples_count"] == 0
    assert data["blockers"] and all(isinstance(b, str) and b.strip() for b in data["blockers"])
    for key in ("t_wall_opt_mm", "d_gap_opt_mm", "dry_worst_s11_db",
                "dry_worst_two_way_insertion_loss_db", "wet_worst_two_way_insertion_loss_db",
                "native_effective_average_eirp_dbm", "native_effective_peak_eirp_dbm"):
        assert data[key] is None, f"Unsubstantiated HFSS metric {key}"
    directory = (BASE / REPORTS["hfss"]).parent
    with (directory / "hfss_s_params.csv").open(newline="") as handle:
        assert list(csv.DictReader(handle)) == [], "Unsubstantiated HFSS samples"


def validate_evidence(name: str, data: dict[str, Any]) -> None:
    """A green contract validates the recorded scope, never upgrades it."""
    assert data["schema_version"] == 1
    assert data["requirements_status"] == SCOPES[name], f"{name} unsubstantiated scope promotion"
    open_gates(data)
    if name == "hfss":
        blocked_hfss(data)
        return
    execution(data)
    assert data["limitations"], "Qualification limitations must remain visible"
    {"fluent": fluent_metrics, "mapdl": mapdl_metrics, "spaceclaim": spaceclaim_metrics}[name](data)
    if name == "fluent":
        assert data["mesh_sensitivity"]["formal_grid_independence_established"] is False
    artifacts(name, data)


def validate_fluent(data: dict[str, Any]) -> None:
    require_native(data)
    fluent_metrics(data)
    assert data.get("full_product_geometry_verified") is True, "Full product thermal geometry unverified"
    assert data["mesh_sensitivity"]["formal_grid_independence_established"] is True


def validate_mapdl(data: dict[str, Any]) -> None:
    require_native(data)
    glasses = data["glasses"]
    assert glasses["zero_plastic_yielding_verified"] is True, "Full glasses yielding unverified"
    for key in ("max_clamp_force_n_per_temple", "tr90_peak_von_mises_pa", "az91d_peak_von_mises_pa",
                "peak_deflection_m", "first_unloaded_coupon_mode_hz", "full_assembly_first_mode_hz"):
        assert require_number(glasses, key) > 0
    assert require_number(data["mount"], "factor_of_safety_min") >= 2.0
    assert data["mount"]["no_permanent_deformation_verified"] is True, "Permanent set unverified"
    assert data["mount"]["speed_kmh"] == 120.0


def validate_hfss(data: dict[str, Any], rows: list[dict[str, str]]) -> None:
    require_native(data)
    assert 0.8 <= require_number(data, "t_wall_opt_mm") <= 2.4
    assert 1.2 <= require_number(data, "d_gap_opt_mm") <= 2.8
    assert require_number(data, "native_effective_average_eirp_dbm") < 50
    assert require_number(data, "native_effective_peak_eirp_dbm") < 55
    assert require_number(data, "dry_worst_s11_db") <= -10
    assert 0 <= require_number(data, "dry_worst_two_way_insertion_loss_db") <= 1.5
    assert require_number(data, "wet_worst_two_way_insertion_loss_db") >= 0
    assert len(rows) == data["native_samples_count"] > 0
    for film in (0.0, .1, .2):
        samples = [r for r in rows if math.isclose(float(r["water_film_mm"]), film)]
        frequencies = sorted(float(r["frequency_ghz"]) for r in samples)
        assert len(samples) == 41 and all(math.isclose(a, 77 + i / 10, rel_tol=0, abs_tol=1e-9)
                                          for i, a in enumerate(frequencies)), "Missing/duplicate RF frequency"
        for row in samples:
            assert row["status"] == "NATIVE_SOLVER_PASS"
            assert float(row["t_wall_mm"]) == data["t_wall_opt_mm"] and float(row["d_gap_mm"]) == data["d_gap_opt_mm"]
            s11, s21, loss = map(float, (row["s11_db"], row["s21_db"], row["two_way_insertion_loss_db"]))
            assert all(map(math.isfinite, (s11, s21, loss)))
            assert s21 <= 0 and math.isclose(loss, -2 * s21, abs_tol=1e-6)
            if film == 0:
                assert s11 <= -10 and 0 <= loss <= 1.5


def validate_spaceclaim(data: dict[str, Any]) -> None:
    require_native(data)
    spaceclaim_metrics(data)
    assert data["products"]["pod"].get("ip67_gasket_and_d5_clearance_verified") is True, (
        "IP67 gasket and D5 clearances unverified"
    )


def strict_release(name: str, data: dict[str, Any]) -> None:
    if name == "hfss":
        with (BASE / REPORTS[name]).with_name("hfss_s_params.csv").open(newline="") as handle:
            validate_hfss(data, list(csv.DictReader(handle)))
    else:
        {"fluent": validate_fluent, "mapdl": validate_mapdl, "spaceclaim": validate_spaceclaim}[name](data)
    assert data["physical_gates"] and OPEN not in data["physical_gates"].values(), OPEN


def release_decision(name: str, data: dict[str, Any]) -> dict[str, Any]:
    validate_evidence(name, data)
    blockers = []
    try:
        strict_release(name, data)
    except AssertionError as error:
        blockers.append(str(error))
    blockers.extend(f"{gate}: {state}" for gate, state in data["physical_gates"].items() if state == OPEN)
    blockers.extend(data.get("blockers", data.get("limitations", [])))
    return {"status": "BLOCKED" if blockers else "PASS", "native_status": data["status"],
            "software_version": data["software_version"],
            "requirements_status": data["requirements_status"], "physical_gates": data["physical_gates"],
            "blockers": blockers}


def release_report() -> dict[str, Any]:
    decisions = {name: release_decision(name, report(name)) for name in REPORTS}
    return {"schema_version": 1, "evidence_validation": "PASS",
            "product_release": "BLOCKED" if any(d["status"] != "PASS" for d in decisions.values()) else "PASS",
            "workflows": decisions}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-evidence", action="store_true", help="Check evidence contracts; do not grant release")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = release_report()
    except (AssertionError, KeyError, TypeError, ValueError, OSError) as error:
        result = {"schema_version": 1, "evidence_validation": "FAIL", "product_release": "BLOCKED",
                  "errors": [str(error) or type(error).__name__]}
    content = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(content, encoding="utf8", newline="\n")
    print(content, end="")
    if result["evidence_validation"] != "PASS":
        return 2
    return 0 if args.check_evidence else int(result["product_release"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
