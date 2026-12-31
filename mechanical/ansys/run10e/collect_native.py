"""Verify local native artifacts and attach scope metadata without promoting failed gates."""

from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import (
    INSTALL,
    OUT,
    PHYSICAL,
    ROOT,
    inventory,
    sha,
    version,
    write,
)
from validation.virtual_lab.test_release_acceptance import (
    REPORTS,
    radome_dimensions,
    report,
    validate_fluent,
    validate_mapdl,
    validate_spaceclaim,
)


def read(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = json.loads(path.read_text("utf8"))
    return result


def collect(cad_work: Path) -> None:
    baseline = read(Path(__file__).with_name("baselines.json"))
    previous_info = read(OUT / "inventory.json")
    info = inventory()
    info["native_execution_base_origin_main"] = previous_info.get("native_execution_base_origin_main", previous_info["base_origin_main"])
    info["integration_origin_main"] = info["base_origin_main"]
    info["regenerated_inputs"] = read(OUT / "inputs.sha256.json")
    found = list(INSTALL.rglob("ansysedt.exe"))
    assert not found, "HFSS discovered: investigate availability rather than publishing a stale blocker"
    info["hfss"]["checked_installation"] = str(INSTALL)
    info["hfss"]["additional_roots_present"] = {
        str(p): p.exists() for p in (Path(r"C:\Program Files\AnsysEM"), Path(r"C:\AnsysEM"))
    }
    info["software"]["mapdl"]["native_banner"] = read(OUT / "mapdl_summary.json")["software_version"]
    info["software"]["mapdl"]["native_worker"] = version(INSTALL / "ansys/bin/winx64/ANSYS.exe")
    info["software"]["fluent"]["native_query"] = read(ROOT / "build/run10e/pod_probe_01/zones.json")["native_version"]
    write(OUT / "inventory.json", info)

    fluent = read(OUT / "fluent_summary.json")
    fluent["software_version"] = "ANSYS Fluent 2026 R1 / 26.1.0 / installed Build Id 10262"
    fluent["version_evidence"] = {
        "installed_executable": info["software"]["fluent"],
        "original_session_version_query_captured": False,
        "independent_native_probe_version": info["software"]["fluent"]["native_query"],
        "note": "Original startup predates transcript capture; exact version independently confirmed by native readback using the same installed executable",
    }
    fluent["requested_baselines"] = baseline
    fluent["user_pod_baselines_applied_to_surrogate"] = False
    fluent["physical_gates"] = PHYSICAL
    pod = read(OUT / "pod_screen.sha256.json")
    pod_work = ROOT / pod["work_local_only"]
    for name, expected in pod["artifacts_sha256"].items():
        assert sha(pod_work / name) == expected, name
    drag = re.search(r"(?m)^Net\s+([0-9.eE+-]+)\s+([0-9.eE+-]+)\s+([0-9.eE+-]+)",
                     (pod_work / "drag.txt").read_text())
    inlet = re.search(r"(?m)^\s*inlet_55c_120kmh\s+([0-9.eE+-]+)", (pod_work / "mass.txt").read_text())
    assert drag and inlet and pod["solver_iterations_completed"] and pod["software_version"] == "26.1.0"
    pod["drag_n_diagnostic_only"] = float(drag[3])
    pod["mass_imbalance_fraction"] = abs(pod["net_mass_imbalance_kg_s"]/float(inlet[1]))
    pod["residual_converged"] = all(pod["last_residuals"][key] < (1e-6 if key == "energy" else 1e-4)
                                     for key in ("continuity", "x-velocity", "y-velocity", "z-velocity", "energy", "k", "omega"))
    pod["energy_balance_pass"] = pod["energy_imbalance_fraction"] < .01
    pod["source_cad_local_only"] = "build/run10e/spaceclaim_09"
    pod["superseded_by_product_cad"] = cad_work.relative_to(ROOT).as_posix()
    pod["final_cad_10_aerodynamics_verified"] = False
    fluent["pod_screening"] = pod
    fluent["full_pod_55c_thermal_verified"] = False
    fluent["tilted_pod_120kmh_aerodynamics_verified"] = False
    for row in fluent["cases"]:
        mass_text = (ROOT / fluent["work_local_only"] / f"mass-{row['case']}.txt").read_text()
        inlet_values = re.findall(r"(?m)^\s*ambient_air_38c\s+([0-9.eE+-]+)\s*$", mass_text)
        assert inlet_values and float(inlet_values[-1]) != 0
        row["mass_imbalance_fraction"] = abs(row["net_mass_imbalance_kg_s"]/float(inlet_values[-1]))
    fluent["blockers"] = [
        "Native 6,528-cell surrogate did not satisfy strict residual convergence; reported hot temperatures are diagnostic only.",
        "At 0.65 W the unconverged skin upper temperature exceeds both 41.0 C frozen C-03 and requested 41.1 C comparison; no accepted safe temperature is available.",
        "Native sealed-pod 55 C/9.5 W/120 km/h screening completed, but continuity and energy conservation fail; temperatures, drag and pressure remain diagnostic only.",
        "Package envelope temperatures are not qualified junction/case predictions; i.MX/Hailo diagnostic temperatures also exceed project comparisons.",
        "CFD used CAD revision 09; final CAD revision 10 adds three perimeter drip-frame pieces. No resolved monsoon water film or final-revision aerodynamic acceptance.",
        "Requested original 17-file frozen manifest unavailable; regenerated inputs are separately hashed.",
    ]
    write(OUT / "fluent_summary.json", fluent)

    mapdl = read(OUT / "mapdl_summary.json")
    assert set(mapdl["products"]) == {"glasses", "pod"}, "Collect completed full-model screening first"
    mapdl["requested_baselines"] = baseline["structural"]
    mapdl["user_50g_11ms_and_10_2000hz_inputs_applied_to_surrogate"] = False
    mapdl["physical_gates"] = PHYSICAL
    legacy = mapdl["legacy_diagnostic"]
    source = ROOT / legacy["work_local_only"] / "assembly_fos.csv"
    assert sha(source) == legacy["native_csv_sha256"]
    shutil.copyfile(source, OUT / "mapdl_cases.csv")
    mapdl["artifacts_sha256"]["mapdl_cases.csv"] = sha(OUT / "mapdl_cases.csv")
    write(OUT / "mapdl_summary.json", mapdl)

    cad_path = ROOT / REPORTS["spaceclaim"]
    cad = read(cad_path)
    assert cad["native_work_local_only"] == cad_work.relative_to(ROOT).as_posix()
    cad["physical_gates"] = PHYSICAL
    cad["verified_radome_geometry"] = radome_dimensions(cad)
    write(cad_path, cad)

    mesh_work = ROOT / "build/run10e/pod_meshing_01"
    mesh_text = (mesh_work / "meshing.log").read_text(errors="replace")
    quality = re.findall(r"Overall Summary\s+none\s+(\d+)\s+([0-9.]+)\s+(\d+)", mesh_text)
    assert quality and "Grid check success" in mesh_text
    mesh_zones = read(ROOT / "build/run10e/pod_probe_01/zones.json")["cell_zones"]
    native: dict[str, Any] = {
        "schema_version": 2, "analysis_scope": "Native CAD, CFD and full-geometry structural screening; physical and full-model qualification remain open",
        "fluent_mesh": read(mesh_work / "mesh-result.json"),
        "fluent_mesh_readback": {
            "native_version": info["software"]["fluent"]["native_query"],
            "cells": int(quality[-1][2]), "minimum_orthogonal_quality": float(quality[-1][1]),
            "grid_check": "SUCCESS", "solid_zones": len(mesh_zones["solid"]), "fluid_zones": len(mesh_zones["fluid"]),
            "geometry_work_local_only": "build/run10e/spaceclaim_07",
            "superseded_by_product_cad": cad["native_work_local_only"],
        },
        "mechanical_transfers": {}, "artifacts": {}, "physical_gates": PHYSICAL,
    }
    paths: list[Path] = []
    native["revised_sealed_pod_mesh"] = read(ROOT / "build/run10e/pod_meshing_02/mesh-result.json")
    revised_text = (ROOT / "build/run10e/pod_meshing_02/meshing.log").read_text(errors="replace")
    revised_quality = re.findall(r"Overall Summary\s+none\s+(\d+)\s+([0-9.]+)\s+(\d+)", revised_text)
    assert revised_quality and "Grid check success" in revised_text
    native["revised_sealed_pod_mesh"]["cells"] = int(revised_quality[-1][2])
    native["revised_sealed_pod_mesh"]["minimum_orthogonal_quality"] = float(revised_quality[-1][1])
    native["revised_sealed_pod_mesh"]["grid_check"] = "SUCCESS"
    for name in ("pod_01", "glasses_01", "pod_02", "pod_03"):
        directory = ROOT / f"build/run10e/workbench_{name}"
        result_path = directory / "transfer-result.json"
        if result_path.exists():
            native["mechanical_transfers"][name] = read(result_path)
            paths.extend(directory / p for p in ("transfer.wbjn", "mechanical.json", "workbench.json", "transfer-result.json", "launcher.log", "assembly.wbpj"))
    for directory in (ROOT / fluent["work_local_only"], ROOT / mapdl["work_local_only"], cad_work, mesh_work, ROOT / "build/run10e/pod_probe_01", ROOT / "build/run10e/pod_meshing_02", *sorted((ROOT / "build/run10e").glob("pod_screen_*")), *sorted((ROOT / "build/run10e").glob("spaceclaim_*"))):
        paths.extend(p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in {
            ".json", ".log", ".out", ".mac", ".csv", ".jou", ".h5", ".step", ".scdocx", ".scscript", ".py", ".msh", ".c",
        })
    # Keep raw failures as local evidence too. Avoid hashing duplicate cloned modal
    # binaries in each transient directory; hash the generating modal files once.
    for pattern in ("screen_mesh_*", "full_*", "thermal_*", "baseline_fields_*", "dynamics_*"):
        for directory in (ROOT / "build/run10e").glob(pattern):
            paths.extend(p for p in directory.rglob("*") if p.is_file() and (
                p.suffix.lower() in {".json", ".log", ".out", ".mac", ".err", ".mcf", ".rdsp", ".py", ".png"}
                or (p.suffix.lower() == ".csv" and not p.name.startswith(("mode_stress_", "mode_shape_")))
            ))
    for product in mapdl["products"].values():
        selected = product["selected_work"]
        base = ROOT / "build/run10e" / selected["base"]
        modal = ROOT / "build/run10e" / selected["modal"]
        thermal = ROOT / "build/run10e" / selected["thermal"]
        paths += [base / "rvmodel.db", thermal / "thermal.rst"]
        paths += [modal / f"modal.{ext}" for ext in ("mode", "rst", "full", "emat", "esav", "mlv")]
        if "shock" in selected:
            shock = ROOT / "build/run10e" / selected["shock"]
            protection = read(shock / "protected-basis.json")
            basis = ROOT / protection["basis_local_only"]
            paths += [basis / f"modal.{ext}" for ext in ("mode", "full", "emat", "esav", "mlv")]
            paths += [basis / "rvmodal.db", basis / "basis.sha256.json"]
        mesh = ROOT / read(base / "model-metadata.json")["mesh_work_local_only"]
        paths += [mesh / "native-mesh.dat", mesh / "body-map.json"]
    paths.append(ROOT / "build/run10e/postprocessor_glasses_final.py")
    for path in sorted(set(paths)):
        if path.is_file():
            native["artifacts"][path.relative_to(ROOT).as_posix()] = {
                "sha256": sha(path), "bytes": path.stat().st_size,
            }
    write(OUT / "native_artifacts.sha256.json", native)

    gates = {}
    for name, validator in (("spaceclaim", validate_spaceclaim), ("fluent", validate_fluent), ("mapdl", validate_mapdl)):
        item = report(name)
        try:
            validator(item)
            outcome, reason = "PASS", "All current native release assertions verified on this machine"
        except (AssertionError, KeyError, ValueError) as error:
            outcome, reason = "FAIL", str(error)
        gates[name] = {"release_gate": outcome, "native_execution": item["status"],
                       "requirements_status": item["requirements_status"], "reason": reason}
    hfss = report("hfss")
    assert hfss["status"] == "BLOCKED_SOLVER_UNAVAILABLE"
    gates["hfss"] = {"release_gate": "FAIL", "native_execution": hfss["status"],
                     "requirements_status": hfss["requirements_status"], "reason": "Native HFSS executable unavailable; openEMS evidence remains separate"}
    write(OUT / "gate_status.json", {"status": "RELEASE_BLOCKED", "gates": gates, "physical_gates": PHYSICAL})
    print(json.dumps(gates, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cad-work", type=Path, required=True)
    arguments = parser.parse_args()
    collect(arguments.cad_work.resolve())
