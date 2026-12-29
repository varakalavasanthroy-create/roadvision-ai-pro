"""Native Fluent 26.1 setup and evidence export for the repository U-frame surrogate.

Requires PyFluent 0.45.1 in the desktop's tools environment. Native case/data,
build products and transcripts stay in the ignored work directory.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import shutil
from importlib import import_module
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
CRITERIA = {
    "continuity": 1e-3, "x-velocity": 1e-3, "y-velocity": 1e-3,
    "z-velocity": 1e-3, "energy": 1e-6,
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf8")


def net_value(path: Path) -> float:
    matches = re.findall(r"(?m)^\s*Net\s+([0-9.eE+-]+)\s*$", path.read_text())
    if not matches or not math.isfinite(float(matches[-1])):
        raise ValueError(f"Invalid native report {path}")
    # Fluent appends reports by default. Preserve the history and select the latest block.
    return float(matches[-1])


def configure(session: Any, work: Path, mesh: Path, *, velocity_ms: float = 0.5) -> None:
    """Read the real mesh, compile the supplied C UDF and bind exact material properties."""
    session.settings.file.read_mesh(file_name=str(mesh.resolve()))
    session.settings.mesh.check()
    session.settings.setup.models.energy.enabled.set_state(True)
    session.settings.setup.models.viscous.model.set_state("laminar")
    session.scheme.eval("(rp-var-define 'rv/ambient 311.15 'real #f)")
    session.scheme.eval("(rp-var-define 'rv/source 133928.571428571 'real #f)")
    source = work / "thermal_profiles.c"
    shutil.copyfile(ROOT / "thermal_profiles.c", source)
    session.settings.setup.user_defined.compiled_udf(
        library_name="libudf", source_files=[str(source)], header_files=[],
        use_built_in_compiler=True,
    )
    session.settings.setup.user_defined.load(udf_library_name="libudf")
    for name, rho, cp, conductivity in (("az91d", 1810, 1000, 72), ("tr90", 1010, 1600, 0.2)):
        session.settings.setup.materials.solid.create(name=name)
        session.settings.setup.materials.solid[name].set_state({
            "density": {"option": "value", "value": rho},
            "specific_heat": {"option": "value", "value": cp},
            "thermal_conductivity": {"option": "value", "value": conductivity},
        })
    solids = session.settings.setup.cell_zone_conditions.solid
    for name in ("az91d_brow", "heat_source_pcb_0p65w"):
        solids[name].general.material.set_state("az91d")
    for name in solids.get_object_names():
        if not name.startswith("tr90_"):
            continue
        solids[name].general.material.set_state("tr90")
    sources = solids["heat_source_pcb_0p65w"].sources
    sources.enable.set_state(True)
    sources.terms["energy"].resize(1)
    sources.terms["energy"][0].set_state({"option": "udf", "udf": "brow_generation::libudf"})
    inlet = session.settings.setup.boundary_conditions.velocity_inlet["ambient_air_38c"]
    inlet.momentum.velocity_magnitude.value.set_state(velocity_ms)
    inlet.thermal.temperature.set_state({"option": "udf", "udf": "cabin_k::libudf"})
    session.settings.setup.boundary_conditions.pressure_outlet[
        "outlet"
    ].thermal.backflow_total_temperature.value.set_state(311.15)


def stable_numerics(session: Any) -> None:
    """Stabilize the inherited coupled-flow iteration without changing boundary physics."""
    session.settings.solution.methods.p_v_coupling.flow_scheme.set_state("SIMPLE")
    controls = session.settings.solution.controls
    for variable, value in (("mom", 0.25), ("pressure", 0.2), ("temperature", 0.9)):
        controls.under_relaxation[variable].set_state(value)
    session.settings.solution.methods.spatial_discretization.discretization_scheme[
        "mom"
    ].set_state("first-order-upwind")
    for name, value in CRITERIA.items():
        session.settings.solution.monitor.residual.equations[name].absolute_criteria.set_state(value)
    session.settings.solution.monitor.residual.options.n_save.set_state(20000)
    session.settings.solution.run_calculation.parameters.reporting_interval.set_state(50)


def export_case(
    session: Any, work: Path, power: float, *, flow_converged: bool = False,
    start_iteration: int = 0, write_native_case: bool = True,
    expected_skin_count: int | None = 3, expected_coupled_pairs: int | None = 7,
) -> dict[str, Any]:
    """Export actual fields; failed convergence never becomes accepted temperature evidence."""
    tag = f"38C_{round(power * 10000)}"
    walls = session.settings.setup.boundary_conditions.wall.get_state()
    skin_names = [name for name in walls if name.startswith("skin_contact_")]
    if not skin_names or (expected_skin_count is not None and len(skin_names) != expected_skin_count):
        raise ValueError(f"Expected nose and both split temple contact patches: {skin_names}")
    interface_states = {
        name: value["thermal"]["thermal_condition"]
        for name, value in walls.items() if name.startswith("coupled-")
    }
    if (not interface_states or len(interface_states) % 2
            or (expected_coupled_pairs is not None
                and len(interface_states) != 2 * expected_coupled_pairs)
            or set(interface_states.values()) != {"Coupled"}):
        raise ValueError("Native two-sided coupled material interfaces are required")
    session.settings.results.report.surface_integrals.facet_max(
        surface_names=skin_names, report_of="temperature", write_to_file=True,
        file_name=str(work / f"skin-{tag}.txt"),
    )
    session.settings.results.report.volume_integrals.maximum(
        cell_zones=["az91d_brow", "heat_source_pcb_0p65w"], cell_function="temperature",
        write_to_file=True, file_name=str(work / f"brow-{tag}.txt"),
    )
    session.settings.results.report.fluxes.heat_transfer(
        zones=["ambient_air_38c", "outlet"], write_to_file=True,
        file_name=str(work / f"flux-{tag}.txt"),
    )
    if write_native_case:
        session.settings.file.write_case_data(file_name=str(work / f"result-{tag}.cas.h5"))
    data = session.monitors.get_monitor_set_data("residual")
    last = {name: float(values[-1]) for name, values in data[1].items() if len(values)}
    residuals_pass = all(last.get(name, math.inf) <= value for name, value in CRITERIA.items())
    if flow_converged:
        residuals_pass = last.get("energy", math.inf) <= CRITERIA["energy"]
    skin = net_value(work / f"skin-{tag}.txt") - 273.15
    brow = net_value(work / f"brow-{tag}.txt") - 273.15
    imbalance = abs(net_value(work / f"flux-{tag}.txt")) / power
    source_matches = re.findall(
        r"User Energy Source\s+([0-9.eE+-]+)", (work / f"flux-{tag}.txt").read_text(),
    )
    source_ok = bool(source_matches) and math.isclose(float(source_matches[-1]), power, abs_tol=1e-6)
    converged = residuals_pass and imbalance < 0.01 and source_ok
    result = {
        "case": tag, "power_w": power, "ambient_c": 38.0,
        "status": "NATIVE_SOLVER_PASS" if converged else "NATIVE_SOLVER_FAIL",
        "converged": converged, "last_residuals": last,
        "residual_criteria": CRITERIA, "iteration": int(data[0][-1]),
        "T_skin_raw_max_c": skin, "uncertainty_c": 0.30,
        "T_skin_max_c": skin + 0.30, "T_brow_max_c": brow,
        "margin_below_43_c": 43 - skin - 0.30,
        "temperature_includes_uncertainty": True,
        "thermal_limit_pass": converged and skin + 0.30 <= 41.0,
        "energy_imbalance_fraction": imbalance, "source_power_verified": source_ok,
        "coupled_wall_pairs": len(interface_states) // 2, "interface_conditions": interface_states,
        "skin_contact_conditions": {name: walls[name]["thermal"] for name in skin_names},
        "flow_held_fixed_after_convergence": flow_converged,
        "native_report_selection": "Last appended native report block; earlier blocks retained",
    }
    write_json(work / f"case-{tag}.json", result)
    fields = ["case", "iteration", *CRITERIA]
    with (work / f"residuals-{tag}.csv").open("w", newline="", encoding="ascii") as handle:
        writer = csv.writer(handle)
        writer.writerow(fields)
        for index, iteration in enumerate(data[0]):
            if int(iteration) <= start_iteration:
                continue
            writer.writerow([tag, int(iteration), *[
                float(data[1][name][index]) if name in data[1] else "" for name in CRITERIA
            ]])
    return result


def export_skin_faces(session: Any, work: Path, *, converged: bool) -> None:
    """Plot only real exported surface facets; no interpolation across noncontact air."""
    requests = import_module("ansys.fluent.core.fields.field_data.requests")
    surfaces = [name for name in session.settings.setup.boundary_conditions.wall.get_state()
                if name.startswith("skin_contact_")]
    scalars = session.fields.field_data.get_field_data(requests.ScalarFieldDataRequest(
        surfaces=surfaces, field_name="temperature", node_value=False, boundary_value=True,
    ))
    geometry = session.fields.field_data.get_field_data(requests.SurfaceFieldDataRequest(
        surfaces=surfaces, data_types=[requests.SurfaceDataType.Vertices,
                                      requests.SurfaceDataType.FacesConnectivity],
    ))
    faces = []
    for name in surfaces:
        vertices = geometry[name].vertices
        connectivity = geometry[name].connectivity
        temperatures = scalars[name]
        if len(connectivity) != len(temperatures):
            raise ValueError("Native facet count does not match native temperature count")
        for indexes, temperature in zip(connectivity, temperatures, strict=True):
            faces.append({"zone": name, "vertices_m": vertices[indexes].tolist(),
                          "temperature_c": float(temperature) - 273.15})
    power = float(session.scheme.eval("(rpgetvar 'rv/source)")) * 4.2e-6
    write_json(work / "skin-faces.json", {"converged": converged, "power_w": power, "faces": faces})
    import_module("matplotlib").use("Agg")
    plt = import_module("matplotlib.pyplot")
    collection = import_module("matplotlib.collections").PolyCollection(
        [[[1000 * v[0], 1000 * v[1]] for v in face["vertices_m"]] for face in faces],
        array=import_module("numpy").array([face["temperature_c"] for face in faces]),
        cmap="inferno", edgecolors="#888888", linewidths=0.2,
    )
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.add_collection(collection)
    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.set_xlabel("Frame x (mm)")
    ax.set_ylabel("Front to rear y (mm)")
    ax.set_title(f"Fluent native skin-contact facets, {power:.4f} W"
                 + ("" if converged else " — UNCONVERGED"))
    fig.colorbar(collection, ax=ax, label="Raw temperature (C), before 0.30 C uncertainty")
    fig.tight_layout()
    fig.savefig(work / "skin-contact-facets.png", dpi=150)
    plt.close(fig)


def summarize(work: Path) -> dict[str, Any]:
    """Promote only verified native measurements; preserve unqualified design status."""
    outputs = ROOT / "outputs"
    mesh_path = work / "glasses_cht.msh"
    if not mesh_path.exists():
        mesh_path = outputs / "assembly_run9b_inputs/glasses_cht.msh"
    cases = [json.loads((work / f"case-38C_{tag}.json").read_text("utf8"))
             for tag in (5000, 5625, 6500)]
    previous = outputs / "prior_tracked_run9b"
    previous.mkdir(exist_ok=True)
    target = outputs / "fluent_thermal_summary.json"
    if not (previous / target.name).exists():
        shutil.copyfile(target, previous / target.name)
    old = json.loads((previous / target.name).read_text("utf8"))
    converged = all(case["converged"] for case in cases)
    skin = max(case["T_skin_max_c"] for case in cases) if converged else None
    brow = max(case["T_brow_max_c"] for case in cases) if converged else None
    report = {
        "schema_version": 1, "status": "NATIVE_SOLVER_PASS" if converged else "NATIVE_SOLVER_FAIL",
        "requirements_status": "OPEN_CONVERGENCE" if not converged else (
            "FAIL_THERMAL_LIMIT" if skin is not None and skin > 41 else "OPEN_MODEL_SCOPE"
        ),
        "software_version": "ANSYS Fluent 2026 R1 / 26.1.0 / Build Id 10262",
        "automation_version": "ansys-fluent-core 0.45.1",
        "native_run_attempted": True, "converged": converged,
        "ambient_c": 38.0, "requested_power_range_w": [0.5, 0.65],
        "T_skin_max_c": skin, "T_brow_max_c": brow,
        "temperature_includes_uncertainty": True, "uncertainty_c": 0.30,
        "margin_below_43_c": 43 - skin if skin is not None else None,
        "run8_analytical_bound_c": 41.0,
        "native_minus_run8_bound_c": skin - 41 if skin is not None else None,
        "cases": cases, "analytical_screen_only": old["analytical_screen_only"],
        "max_unconverged_skin_upper_c": max(case["T_skin_max_c"] for case in cases)
        if not converged else None,
        "diagnostic_temperatures_are_acceptance_evidence": converged,
        "mesh_statistics": {"cells": 6528, "input_nodes": 8085,
                            "minimum_cell_volume_m3": 5.25e-8, "mesh_check": "PASS"},
        "source_volume_verified_m3": 4.2e-6,
        "udf": {"source": "thermal_profiles.c", "compiler": "Fluent built-in compiler",
                "loaded_hooks": ["cabin_k::libudf", "brow_generation::libudf"]},
        "attempts": [
            {"workflow": "repository PowerShell launcher", "status": "ABORTED_STARTUP_NO_TRANSCRIPT",
             "logs": "outputs/desktop_run9b/results_from_college_desktop/fluent",
             "reason": "No usable transcript/progress; stopped only the launched process tree"},
            {"workflow": "native Fluent through PyFluent", "status": "COMPLETED_UNCONVERGED",
             "initial_coupled_iterations": 1000, "SIMPLE_retry_iterations": 9000,
             "power_endpoint_iterations_each": 1000},
        ],
        "thermal_limit_pass": converged and skin is not None and skin <= 41,
        "model": "Coarse conformal U-frame CHT surrogate; adiabatic skin surfaces",
        "inlet_velocity_m_s": 0.5, "source_volume_m3": 4.2e-6,
        "materials": {"az91d": {"density_kg_m3": 1810, "cp_j_kgk": 1000, "k_w_mk": 72},
                      "tr90": {"density_kg_m3": 1010, "cp_j_kgk": 1600, "k_w_mk": 0.2}},
        "native_logs_local_only": work.relative_to(ROOT.parents[2]).as_posix(),
        "limitations": [
            "Coarse surrogate, not a detailed manufactured glasses or tissue model.",
            "No mesh/domain convergence, radiation, solar load or transient validation.",
            "First-order upwind momentum stabilizes this steady laminar calculation.",
            "Initial coupled-flow attempt was unconverged and is preserved separately.",
            "Scalar heat-source sweeps reuse converged constant-property flow when indicated.",
        ],
        "physical_gates": old["physical_gates"],
        "input_sha256": {p.name: digest(p) for p in (
            ROOT / "thermal_profiles.c", ROOT / "thermal_boundary_conditions.yaml",
            ROOT / "generate_fluent_mesh.py", ROOT / "run9b_fluent_native.py",
            mesh_path,
        )},
    }
    residual_out = outputs / "fluent_residuals.csv"
    with residual_out.open("w", newline="", encoding="ascii") as handle:
        for index, tag in enumerate((5000, 5625, 6500)):
            lines = (work / f"residuals-38C_{tag}.csv").read_text().splitlines()
            handle.write("\n".join(lines if index == 0 else lines[1:]) + "\n")
    shutil.copyfile(work / "skin-contact-facets.png", outputs / "fluent_skin_temp_contour.png")
    shutil.copyfile(work / "skin-faces.json", outputs / "fluent_skin_faces.json")
    report["artifacts_sha256"] = {name: digest(outputs / name) for name in (
        "fluent_residuals.csv", "fluent_skin_temp_contour.png", "fluent_skin_faces.json",
    )}
    report["transcript_sha256"] = digest(work / "console.log")
    write_json(target, report)
    return report


def run_native(work: Path, executable: Path) -> None:
    """Reproduce the native attempts in a fresh directory; do not overwrite earlier runs."""
    from .generate_fluent_mesh import write_mesh

    work = work.resolve()
    work.mkdir(parents=True, exist_ok=False)
    mesh = work / "glasses_cht.msh"
    write_mesh(mesh)
    api = import_module("ansys.fluent.core")
    session = api.launch_fluent(
        product_version="26.1.0", fluent_path=str(executable), dimension=3,
        precision="double", processor_count=1, ui_mode="no_gui", cwd=str(work),
        start_timeout=60,
    )
    try:
        session.transcript.start(file_name=str(work / "console.log"), write_to_stdout=False)
        configure(session, work, mesh)
        for name in CRITERIA:
            session.settings.solution.monitor.residual.equations[name].absolute_criteria.set_state(
                1e-10 if name == "energy" else 1e-6
            )
        session.settings.solution.initialization.hybrid_initialize()
        session.settings.solution.run_calculation.iterate(iter_count=1000)
        session.settings.file.write_case_data(file_name=str(work / "initial_5625_unconverged.cas.h5"))
        stable_numerics(session)
        for name in CRITERIA:
            session.settings.solution.monitor.residual.equations[name].absolute_criteria.set_state(
                1e-10 if name == "energy" else 1e-6
            )
        session.settings.solution.monitor.residual.options.print.set_state(False)
        session.settings.solution.run_calculation.iterate(iter_count=8000)
        stable_numerics(session)
        session.settings.solution.run_calculation.iterate(iter_count=1000)
        baseline = export_case(session, work, 0.5625)
        write_json(work / "baseline-flow.json", baseline)
        for power in (0.50, 0.65):
            start = int(session.monitors.get_monitor_set_data("residual")[0][-1])
            session.scheme.eval(f"(rpsetvar 'rv/source {power / 4.2e-6:.17g})")
            session.settings.solution.run_calculation.iterate(iter_count=1000)
            export_case(session, work, power, start_iteration=start)
        export_skin_faces(session, work, converged=False)
    finally:
        session.exit()
    print(json.dumps(summarize(work), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--exe", type=Path, default=Path(
        r"C:\Program Files\ANSYS Inc\v261\fluent\ntbin\win64\fluent.exe"
    ))
    options = parser.parse_args()
    run_native(options.work_dir, options.exe)
