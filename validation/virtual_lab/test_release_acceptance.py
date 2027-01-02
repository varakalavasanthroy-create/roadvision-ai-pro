"""Release-only suite. Run with python -m pytest validation/virtual_lab/test_release_acceptance.py."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any

import pytest

BASE = Path(__file__).resolve().parents[2]
REPORTS = {
    "fluent": "mechanical/ansys/run10e/outputs/fluent_summary.json",
    "mapdl": "mechanical/ansys/run10e/outputs/mapdl_summary.json",
    "hfss": "mechanical/ansys/rf_hfss_openems/outputs/hfss_radome_summary.json",
    "spaceclaim": "mechanical/cad/spaceclaim/outputs/run10e_cad_report.json",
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
    assert data["native_run_attempted"] is True
    assert set(data["physical_gates"].values()) == {"PHYSICAL_GATE_OPEN"}


def require_hash(path: Path, expected: Any) -> None:
    assert isinstance(expected, str) and re.fullmatch(r"[0-9a-f]{64}", expected)
    assert path.is_file(), f"Native evidence unavailable on this machine: {path}"
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    assert actual == expected, f"SHA-256 mismatch: {path}"


def local_work(data: dict[str, Any], key: str = "work_local_only") -> Path:
    assert isinstance(data[key], str)
    work = (BASE / str(data[key])).resolve()
    assert work.is_relative_to(BASE / "build/run10e"), "Evidence must identify an isolated native run"
    assert work.is_dir(), "Original native work directory must be available to verify execution"
    return work


def validate_fluent(data: dict[str, Any]) -> None:
    require_native(data)
    assert "26.1.0" in data["software_version"]
    work = local_work(data)
    require_hash(work / "console.log", data["transcript_sha256"])
    assert data["converged"] is True
    assert 38.0 <= require_number(data, "T_skin_max_c") <= 41.0
    assert {0.5, 0.65} <= {r["power_w"] for r in data["cases"]}
    for row in data["cases"]:
        assert row["converged"] is True
        assert row["ambient_c"] == 38.0 and row["temperature_includes_uncertainty"] is True
        assert require_number(row, "T_skin_max_c") <= 41.0
        assert require_number(row, "margin_below_43_c") >= 2.0
        assert math.isclose(row["T_skin_max_c"], row["T_skin_raw_max_c"] + row["uncertainty_c"], abs_tol=1e-8)
        for name in ("continuity", "x-velocity", "y-velocity", "z-velocity", "energy"):
            assert 0 <= require_number(row["last_residuals"], name) < (1e-6 if name == "energy" else 1e-4)
        assert 0 <= require_number(row, "energy_imbalance_fraction") < .01
        assert row["source_power_verified"] is True
        assert 0 <= require_number(row, "mass_imbalance_fraction") < .01
        for name, expected in row["native_report_sha256"].items():
            require_hash(work / f"{name}-{row['case']}.txt", expected)
    assert data["full_pod_55c_thermal_verified"] is True
    assert data["tilted_pod_120kmh_aerodynamics_verified"] is True
    pod = data["pod"]
    assert pod["converged"] is True and pod["ambient_c"] == 55 and pod["source_power_w"] == 9.5
    assert pod["junction_to_case_models_qualified"] is True
    for component, limit in (("AWR2944_Tj", 125), ("IMX8MP_Tj", 105), ("HAILO8L_Tc", 85), ("IMX585", 85)):
        assert require_number(pod["component_temperatures_c"], component) <= limit
    assert data["aerodynamics"]["speed_kmh"] == 120 and data["aerodynamics"]["tilt_deg"] == 15
    assert require_number(data["aerodynamics"], "drag_n") > 0
    assert data["aerodynamics"]["pressure_distribution_exported"] is True


def validate_mapdl(data: dict[str, Any]) -> None:
    require_native(data)
    validate_mapdl_execution(data)
    assert "2026 R1" in data["software_version"] and "26.1" in data["software_version"]
    assert data["exit_code"] == data["error_count"] == 0
    assert data["native_execution_scope"] == "Full Architecture C pod + glasses assembly"
    assert require_number(data, "factor_of_safety_min") >= 2
    assert data["no_permanent_deformation_verified"] is True
    assert data["modal_10_2000hz_verified"] is data["random_vibration_verified"] is True
    assert data["thermal_stress_verified"] is data["optical_datum_0p05mm_verified"] is True
    assert abs(require_number(data, "coupler_relative_displacement_mm")) <= .05
    assert data["bga_stackup_solder_and_psd_qualified"] is True


def validate_mapdl_attestation(data: dict[str, Any]) -> None:
    """Validate committed MAPDL summaries and artifacts on any checkout."""
    assert set(data["products"]) == {"glasses", "pod"}
    phases = []
    for name, product in data["products"].items():
        assert product["bodies"] == (21 if name == "glasses" else 58)
        assert product["solid_elements"] > 0 and product["solid_nodes"] > 0
        assert len(product["frequencies_hz"]) == 60 and min(product["frequencies_hz"]) > 0
        assert {case["base_axis"] for case in product["psd"]} == {"X", "Y", "Z"}
        assert {case["direction"] for case in product["shock"]} == {s+a for s in ("+", "-") for a in "XYZ"}
        if name == "pod":
            protection = product["protected_modal_basis"]
            assert protection["all_source_hashes_unchanged"] is True
        for phase in product["native_executions"]:
            assert phase["clean_native_exit"] and phase["error_count"] == phase["exit_code"] == 0
            assert "2026 R1" in phase["software_version"] and "26.1" in phase["software_version"]
            phases.append(phase)
    assert len(phases) == 30
    for name, expected in data["artifacts_sha256"].items():
        require_hash((BASE / REPORTS["mapdl"]).with_name(name), expected)


def validate_mapdl_execution(data: dict[str, Any]) -> None:
    """Rehash native inputs and logs on the solver workstation."""
    validate_mapdl_attestation(data)
    protection = data["products"]["pod"]["protected_modal_basis"]
    basis = local_work({"work_local_only": protection["basis_local_only"]})
    for filename, expected in protection["files"].items():
        require_hash(basis / filename, expected)
    for product in data["products"].values():
        for phase in product["native_executions"]:
            work = local_work(phase)
            output = work / f"{phase['job']}.out"
            require_hash(output, phase["transcript_sha256"])
            require_hash(work / f"{phase['job']}.mac", phase["input_sha256"])
            text = output.read_text(errors="replace")
            assert "RUN COMPLETED" in text
            assert re.search(r"NUMBER OF ERROR\s+MESSAGES ENCOUNTERED=\s*0\b", text)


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
            s11, s21, loss = map(
                float, (row["s11_db"], row["s21_db"], row["two_way_insertion_loss_db"])
            )
            assert all(map(math.isfinite, (s11, s21, loss)))
            assert s21 <= 0 and math.isclose(loss, -2 * s21, abs_tol=1e-6)
            if film == 0:
                assert s11 <= -10.0 and 0 <= loss <= 1.5


def validate_spaceclaim(data: dict[str, Any]) -> None:
    require_native(data)
    assert data["software_version"] == "ANSYS SpaceClaim 2026.1.0.0 / file 2026.1.53248.53377 / API V261"
    assert data["executable_metadata"]["ProductVersion"] == "2026.1.0.0"
    assert data["exit_code"] == 0 and data["geometry_and_mass_targets_pass"] is True
    work = local_work(data, "native_work_local_only")
    require_hash(work / "native-result.json", data["native_result_sha256"])
    require_hash(work / "launch.log", data["transcript_sha256"])
    raw = json.loads((work / "native-result.json").read_text("utf8"))
    assert raw["native_script_completed"] is True and not raw["errors"]
    for name, expected in data["input_sha256"].items():
        require_hash(work / name, expected)
    for name, expected in data["local_native_exports_sha256"].items():
        require_hash(work / name, expected)
    for name, expected in data["artifacts_sha256"].items():
        require_hash((BASE / REPORTS["spaceclaim"]).parent / name, expected)
    targets = data["design_targets"]
    assert targets["frame_width_mm"] == 144 and targets["temple_centerline_length_mm"] == 148
    assert (targets["asa_mm"], targets["ptfe_mm"], targets["air_gap_mm"], targets["face_tilt_deg"]) == (.9, .35, 1.9, 15)
    assert set(data["products"]) == {"glasses", "pod"}
    for name, product in data["products"].items():
        assert product["parts"] == raw["products"][name]["parts"]
        assert not product["interferences"] and not product["interference_check_errors"]
        assert product["named_groups"] >= len(product["parts"]) > 0
        for part in product["parts"]:
            assert part["is_closed"] is True and part["is_manifold"] is True
            assert part["naked_edge_count"] == 0 and require_number(part, "volume_mm3") > 0
            assert math.isclose(part["mass_g"], part["volume_mm3"] * part["density_g_cm3"] / 1000, abs_tol=1e-8)
        mass = sum(p["mass_g"] for p in product["parts"]) + product["payload_allowance_g"]
        assert math.isclose(mass, require_number(product, "conservative_total_mass_g"), abs_tol=1e-8)
        assert 0 < mass <= (44 if name == "glasses" else 340)
        extent = [max(p["maximum_mm"][a] for p in product["parts"]) - min(p["minimum_mm"][a] for p in product["parts"]) for a in range(3)]
        assert all(math.isclose(x, y, abs_tol=1e-6) for x, y in zip(extent, product["bounding_box_mm"], strict=True))
        if name == "pod":
            assert all(0 < x <= y + 1e-6 for x, y in zip(extent, [115, 68, 42], strict=True))
        else:
            assert math.isclose(extent[0], 144, abs_tol=1e-6)
        assert (work / f"run10e_{name}.scdocx").is_file()
        step = work / f"run10e_{name}.step"
        assert 0 < step.stat().st_size < 10_000_000
    dimensions = radome_dimensions(data)
    for key, expected in (("asa_mm", .9), ("ptfe_mm", .35), ("gap_mm", 1.9), ("tilt_deg", 15)):
        assert math.isclose(dimensions[key], expected, abs_tol=1e-6), f"Native radome dimension: {key}"
    regions = raw["products"]["pod"]["computational_air_regions"]
    assert len(regions) == 4, "Sealed pod cavity must be separate from the exterior and two pad pockets"
    assert all(r["closed"] and r["manifold"] and r["volume_mm3"] > 0 for r in regions)
    drip_parts = [p for p in data["products"]["pod"]["parts"] if "PERIMETER_1MM_45DEG_DRIP_EDGE" in p["name"]]
    assert len(drip_parts) == 4, "Four perimeter drip-frame edges must exist in native geometry"


def radome_dimensions(data: dict[str, Any]) -> dict[str, float]:
    """Derive slab thickness, tilt and gap from real kernel volumes/centroids.

    Native slabs have rectangular 78 x 16 mm apertures. The centroid difference
    between their parallel faces identifies the inward normal independently of
    the target labels stored in the authoring configuration.
    """
    parts = {p["name"]: p for p in data["products"]["pod"]["parts"]}
    asa, ptfe = parts["ASA_RADOME_0P900MM_15DEG"], parts["PTFE_LINER_0P350MM"]
    board = parts["RADAR_PATCH_REFERENCE_BOARD_AIRGAP_1P900MM"]
    ta, tp, tb = (float(p["volume_mm3"])/(78*16) for p in (asa, ptfe, board))
    delta = [float(b)-float(a) for a, b in zip(asa["centroid_mm"], ptfe["centroid_mm"], strict=True)]
    magnitude = math.sqrt(sum(x*x for x in delta))
    assert math.isclose(magnitude, (ta+tp)/2, abs_tol=1e-6)
    normal = [x/magnitude for x in delta]
    board_delta = [float(b)-float(a) for a, b in zip(ptfe["centroid_mm"], board["centroid_mm"], strict=True)]
    gap = sum(a*b for a, b in zip(board_delta, normal, strict=True)) - (tp+tb)/2
    return {"asa_mm": ta, "ptfe_mm": tp, "gap_mm": gap,
            "tilt_deg": math.degrees(math.atan2(normal[2], normal[1]))}


@pytest.mark.release_gate
@pytest.mark.parametrize("name", list(REPORTS))
def test_native_architecture_c_acceptance(name: str) -> None:
    """These are release gates: blocked evidence must fail, never skip or pass."""
    data = report(name)
    if name == "fluent":
        validate_fluent(data)
    elif name == "mapdl":
        validate_mapdl(data)
    elif name == "spaceclaim":
        validate_spaceclaim(data)
    else:
        with (BASE / REPORTS[name]).with_name("hfss_s_params.csv").open(newline="") as handle:
            validate_hfss(data, list(csv.DictReader(handle)))
