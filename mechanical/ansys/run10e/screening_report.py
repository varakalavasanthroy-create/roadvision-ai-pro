"""Collect executed full-geometry screening without closing qualification gates."""

from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import OUT, PHYSICAL, ROOT, sha, write

SELECTED = {
    "glasses": {"base": "full_glasses_03", "modal": "dynamics_glasses_01",
                "thermal": "thermal_glasses_01", "baseline": "baseline_fields_glasses_01"},
    "pod": {"base": "full_pod_06", "modal": "dynamics_pod_02",
            "thermal": "thermal_pod_02", "baseline": "baseline_fields_pod_02", "shock": "dynamics_pod_shock_06"},
}


def read(path: Path) -> dict[str, Any]:
    value: dict[str, Any] = json.loads(path.read_text("utf8"))
    return value


def rows(path: Path) -> list[dict[str, float]]:
    with path.open(newline="") as stream:
        values = [{key: float(value) for key, value in row.items()} for row in csv.DictReader(stream)]
    assert values and all(math.isfinite(value) for row in values for value in row.values()), path
    return values


def evidence(directory: Path, job: str) -> dict[str, Any]:
    native = read(directory / f"{job}.json")
    source, output = directory / f"{job}.mac", directory / f"{job}.out"
    assert native["clean_native_exit"] and native["exit_code"] == native["error_count"] == 0
    assert sha(source) == native["input_sha256"] and sha(output) == native["transcript_sha256"]
    text = output.read_text(errors="replace")
    assert "RUN COMPLETED" in text and "2026 R1" in native["software_version"]
    assert re.search(r"NUMBER OF ERROR\s+MESSAGES ENCOUNTERED=\s*0\b", text)
    return {**native, "work_local_only": directory.relative_to(ROOT).as_posix(), "job": job}


def product_report(product: str, selected: dict[str, str], psd_attempt: int) -> dict[str, Any]:
    base, modal, thermal, baseline = (ROOT / "build/run10e" / selected[key]
                                     for key in ("base", "modal", "thermal", "baseline"))
    metadata = read(base / "model-metadata.json")
    executions = [evidence(base, job) for job in ("prepare", "static")]
    executions += [evidence(thermal, "thermal"), evidence(modal, "modal"), evidence(modal, "fields"),
                   evidence(baseline, "baseline-fields")]
    frequencies = [row["frequency_hz"] for row in rows(modal / "frequencies.csv")]
    assert len(frequencies) == 60 and 0 < min(frequencies) < 1000 < max(frequencies)
    static = rows(base / "static-results.csv")
    expansion = rows(thermal / "thermal-results.csv")
    assert len(static) == len(expansion) == metadata["bodies"]
    psd = []
    for axis in "xyz":
        case = modal / f"psd_{axis}_{psd_attempt:02d}"
        execution = evidence(case, f"psd_{axis}")
        executions.append(execution)
        macro = (case / f"psd_{axis}.mac").read_text("ascii")
        assert "SET,3,1" in macro and f"SED,{int(axis == 'x')},{int(axis == 'y')},{int(axis == 'z')},RVBASE" in macro
        assert ",mcom" not in macro and "PSDFRQ,1,,10,20,40,80,160,320,400" in macro
        response = rows(case / "rms-results.csv")
        solver = read(case / "result.json")
        assert len(response) == metadata["bodies"]
        stress = max(row["peak_native_psd_eqv_pa"] for row in response)
        displacement = {a.upper(): max(row[f"max_u{a}_sigma_m"] for row in response) for a in "xyz"}
        assert stress > 0 and max(displacement.values()) > 0
        psd.append({"base_axis": axis.upper(), "peak_native_psd_equivalent_stress_pa": stress,
                    "statistical_results_valid": solver["covariance_valid"], "input_grid": solver["input_grid"],
                    "max_component_displacement_sigma_m": displacement,
                    "native_error_count": execution["error_count"], "native_warning_count": execution["warning_count"],
                    "csv_local_only": (case / "rms-results.csv").relative_to(ROOT).as_posix(),
                    "csv_sha256": sha(case / "rms-results.csv")})
    shock = read(OUT / f"full_{product}_screening.sha256.json")
    shock_root = ROOT / "build/run10e" / selected.get("shock", selected["modal"])
    for direction in shock["cases"]:
        axis = direction["direction"][1].lower()
        sign = "p" if direction["direction"][0] == "+" else "m"
        case = shock_root / f"shock_{axis}_{sign}"
        executions.append(evidence(case, case.name))
    assert len(shock["cases"]) == 6
    for name, expected in shock["native_inputs_sha256"].items():
        assert sha(ROOT / name) == expected, name
    known = [row["candidate_yield_pa"] / row["peak_eqv_pa"] for row in expansion
             if row["candidate_yield_pa"] > 0 and row["peak_eqv_pa"] > 0]
    return {"bodies": metadata["bodies"], "solid_nodes": metadata["nodes"], "solid_elements": metadata["elements"],
            "selected_work": selected, "mesh_sha256": metadata["mesh_sha256"], "body_map_sha256": metadata["body_map_sha256"],
            "payload_mass_g": metadata["payload_mass_g"], "material_assumptions": metadata["materials"],
            "native_executions": executions, "frequencies_hz": frequencies,
            "ambient_static": {"uniform_c": 55 if product == "pod" else 38, "reference_c": 20,
                               "peak_native_element_max_vm_pa": max(row["peak_eqv_pa"] for row in expansion),
                               "peak_global_displacement_m": max(row["peak_displacement_m"] for row in expansion),
                               "candidate_factor_of_safety_min": min(known), "imported_cfd_field": False},
            "psd": psd, "shock": shock["cases"],
            "protected_modal_basis": (read(shock_root / "protected-basis.json")
                                      if (shock_root / "protected-basis.json").exists() else None),
            "shock_postprocessing_report_sha256": sha(OUT / f"full_{product}_screening.sha256.json"),
            "bolt_axial_force_n": ([row["axial_force_n"] for row in rows(thermal / "bolt-forces.csv")]
                                   if product == "pod" else []),
            "qualification": "SCREENING_ASSUMPTION"}


def collect(psd_attempt: int = 4) -> dict[str, Any]:
    previous = read(OUT / "mapdl_summary.json")
    legacy = previous.get("legacy_diagnostic", previous)
    products = {name: product_report(name, selected, psd_attempt) for name, selected in SELECTED.items()}
    executions = [e for product in products.values() for e in product["native_executions"]]
    assert len(executions) == 30
    candidate = min(c["candidate_factor_of_safety_min"] for p in products.values() for c in p["shock"])
    all_clean = all(e["clean_native_exit"] and e["error_count"] == e["exit_code"] == 0 for e in executions)
    covariance_valid = all(case["statistical_results_valid"] for p in products.values() for case in p["psd"])
    data = {"schema_version": 2, "status": "NATIVE_SOLVER_PASS" if all_clean and covariance_valid else "NATIVE_SOLVER_FAIL",
            "requirements_status": "OPEN_MODEL_SCOPE", "full_scope_gate": "BLOCKED_MISSING_INPUT",
            "native_run_attempted": True, "exit_code": max(e["exit_code"] for e in executions),
            "error_count": sum(e["error_count"] for e in executions),
            "warning_count": sum(e["warning_count"] for e in executions),
            "software_version": executions[0]["software_version"],
            "native_execution_scope": "Full Architecture C geometry screening in separately fixtured pod and glasses subassemblies; equivalent bonded electronics",
            "requested_native_scope": "Full Architecture C pod + glasses assembly",
            "work_local_only": "build/run10e/full_pod_06", "products": products,
            "screening_inputs": read(Path(__file__).with_name("screening_inputs.json")),
            "screening_inputs_sha256": sha(Path(__file__).with_name("screening_inputs.json")),
            "factor_of_safety_min": None, "candidate_shock_factor_of_safety_min": candidate,
            "candidate_shock_fos_ge_2": candidate >= 2,
            "psd_covariance_valid": covariance_valid, "all_selected_native_exits_clean": all_clean,
            "no_permanent_deformation_verified": False, "modal_10_2000hz_verified": False,
            "random_vibration_verified": False, "thermal_stress_verified": False,
            "optical_datum_0p05mm_verified": False, "coupler_relative_displacement_mm": None,
            "bga_stackup_solder_and_psd_qualified": False, "solder_life_claim": False,
            "rejected_model": {"base": "build/run10e/full_pod_05", "dynamics": "build/run10e/dynamics_pod_01",
                               "reason": "Camera-barrel seal matched the metal barrel rule; corrected compliant seal takes priority and has no candidate metal yield"},
            "blockers": [
                "Full acceptance remains OPEN by user instruction: no approved >1000 Hz PSD extension or exact hybrid PCB stackup/BGA solder-fatigue model.",
                "30 g/11 ms shock and 10-1000 Hz XYZ PSD are screening only; they do not close the prior 50 g/10-2000 Hz qualification envelope.",
                "Linear unprestressed modal basis, coarse mesh, provisional properties, bonded joints and rigid fixture assumptions require qualification; all native warnings are retained.",
                "Candidate shock FoS below 2 and large linear lateral glasses response require redesign/model refinement; no zero-yield/permanent-deformation claim.",
                "Uniform 38/55 C thermal strain is separate from an accepted CFD temperature field; optical coupler relative-datum acceptance remains unqualified.",
                "Full-assembly released-base secondary-tether and solder fatigue qualification remain open; the inherited limited retention diagnostic also missed FoS 2.",
            ], "legacy_diagnostic": legacy, "physical_gates": PHYSICAL,
            "artifacts_sha256": {name: sha(OUT / name) for name in (
                "mapdl_cases.csv", "full_glasses_screening.sha256.json", "full_pod_screening.sha256.json",
                "glasses_shock_screening.csv", "pod_shock_screening.csv")}}
    if not covariance_valid:
        data["blockers"].append("Selected PSD still has negative-covariance warnings; native statistical outputs are diagnostic only.")
    write(OUT / "mapdl_summary.json", data)
    print(json.dumps({"status": data["status"], "requirements_status": data["requirements_status"],
                      "native_phases": len(executions), "candidate_shock_fos_min": candidate,
                      "warnings": data["warning_count"]}))
    return data


if __name__ == "__main__":
    collect()
