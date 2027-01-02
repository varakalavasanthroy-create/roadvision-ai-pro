"""Native sealed-pod CHT/aerodynamic screening; unqualified package properties cannot release hardware."""

from __future__ import annotations

import argparse
import json
import math
import shutil
import traceback
from importlib import import_module
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import EXES, OUT, PHYSICAL, ROOT, sha, write
from mechanical.ansys.run10e.fluent_native import net_value, stable_numerics
from mechanical.ansys.run10e.r3_mesh_inputs import split_outer


def properties(name: str) -> tuple[float, float, float]:
    """Density, cp, k: explicitly provisional screening values, not qualified grades."""
    if any(key in name for key in ("aluminum", "al_heat_pedestal", "standoff", "camera_barrel")):
        return 2700, 900, 167
    if "316ss" in name:
        return 8000, 500, 16
    if "ptfe" in name:
        return 2200, 1000, .25
    if "magnet" in name:
        return 7500, 450, 8
    if "pcb" in name or "reference_board" in name:
        return 1900, 1100, .3
    if "lens" in name:
        return 2450, 840, 1
    if "tim_pad" in name:
        return 2300, 1000, 3
    if any(key in name for key in ("awr2944_2", "imx8mp_3", "hailo8l_2", "chassis_imu")):
        return 2000, 700, 2
    return 1200, 1500, .2


def prepare(session: Any, work: Path, cad: bool = False) -> dict[str, Any]:
    settings = session.settings
    settings.setup.models.energy.enabled.set_state(True)
    settings.setup.models.viscous.model.set_state("k-omega")
    settings.setup.models.viscous.k_omega_model.set_state("sst")
    walls = settings.setup.boundary_conditions.wall
    if cad:
        planes = list(split_outer(session, "pod"))
    else:
        before = set(walls.get_object_names())
        settings.mesh.modify_zones.sep_face_zone_angle(face_zone_name="air_region_2:1", angle=45, move_faces=True)
        planes = list(set(walls.get_object_names()) - before | {"air_region_2:1"})
    requests = import_module("ansys.fluent.core.fields.field_data.requests")
    geometry = session.fields.field_data.get_field_data(requests.SurfaceFieldDataRequest(
        surfaces=planes, data_types=[requests.SurfaceDataType.Vertices],
    ))
    classified: dict[str, dict[str, Any]] = {}
    boxes = {name: {"min_m": geometry[name].vertices.min(axis=0).tolist(),
                    "max_m": geometry[name].vertices.max(axis=0).tolist()} for name in planes}
    write(work / "outer-face-boxes.json", boxes)
    coverage = set()
    unclassified = []
    for name in planes:
        vertices = geometry[name].vertices
        low, high = vertices.min(axis=0), vertices.max(axis=0)
        axis = int((high-low).argmin())
        position = float(low[axis])
        limits = ((-.2, .315), (-.3, .5), (0, .25))
        if abs(high[axis]-low[axis]) > 1e-6 or min(abs(position-b) for b in limits[axis]) > 1e-6:
            unclassified.append(name)
            continue  # Preserve nonplanar body walls; never turn them into farfield boundaries.
        coverage.add((axis, min(limits[axis], key=lambda b: abs(b-position))))
        if axis == 1:
            label, kind = ("inlet_55c_120kmh", "velocity-inlet") if position < 0 else ("outlet_55c", "pressure-outlet")
        elif axis == 2 and abs(position) < 1e-7:
            label, kind = "roof_55c", "wall"
        else:
            label, kind = f"farfield_{axis}_{position:.3f}", "symmetry"
        if label in classified:
            label = f"{label}_{len(classified)}"
        settings.mesh.modify_zones.zone_name(zone_name=name, new_name=label)
        if kind != "wall":
            settings.mesh.modify_zones.zone_type(zone_names=[label], new_type=kind)
        classified[label] = {"type": kind, "min_m": low.tolist(), "max_m": high.tolist()}
    assert len(coverage) == 6, f"Six enclosure planes must be identified from real coordinates: {coverage}"
    for name, boundary in classified.items():
        if boundary["type"] == "velocity-inlet":
            inlet = settings.setup.boundary_conditions.velocity_inlet[name]
            inlet.momentum.velocity_magnitude.value.set_state(120/3.6)
            inlet.thermal.temperature.value.set_state(328.15)
        elif boundary["type"] == "pressure-outlet":
            settings.setup.boundary_conditions.pressure_outlet[name].thermal.backflow_total_temperature.value.set_state(328.15)
        elif name.startswith("roof_55c"):
            roof = walls[name].thermal
            roof.thermal_condition.set_state("Temperature")
            roof.temperature.value.set_state(328.15)
    materials = {}
    solids = settings.setup.cell_zone_conditions.solid
    for name in solids.get_object_names():
        rho, cp, conductivity = (2700, 900, 167) if cad and name == "d5_keyed_quick_release" else properties(name)
        material = f"screen_{name}"
        settings.setup.materials.solid.create(name=material)
        settings.setup.materials.solid[material].set_state({
            "density": {"option": "value", "value": rho},
            "specific_heat": {"option": "value", "value": cp},
            "thermal_conductivity": {"option": "value", "value": conductivity},
        })
        solids[name].general.material.set_state(material)
        materials[name] = {"density_kg_m3": rho, "cp_j_kg_k": cp, "k_w_m_k": conductivity,
                           "qualification": "PROVISIONAL_SCREENING_ASSUMPTION"}
    heat_sources = {"awr2944_2p2w_bga_envelope": 2.2, "imx8mp_3p5w": 3.5,
                    "hailo8l_2p0w_envelope": 2, "main_pcb_envelope": 1.8}
    # Native volume-integral reports are unavailable until fields are initialized.
    settings.solution.initialization.hybrid_initialize()
    settings.file.write_case(file_name=str(work / "setup.cas.h5"))
    for name, power in heat_sources.items():
        path = work / f"volume-{name}.txt"
        settings.results.report.volume_integrals.volume(cell_zones=[name], write_to_file=True, file_name=str(path))
        volume = net_value(path)
        assert volume > 0
        source = solids[name].sources
        source.enable.set_state(True)
        source.terms["energy"].resize(1)
        source.terms["energy"][0].set_state({"option": "value", "value": power/volume})
    stable_numerics(session)
    settings.solution.monitor.residual.options.print.set_state(False)
    settings.solution.initialization.hybrid_initialize()
    return {"materials": materials, "boundaries": classified, "heat_sources_w": heat_sources,
            "unclassified_exposed_air_walls": unclassified,
            "unqualified_heat_map": "camera/GNSS/DC-DC 1.8 W distributed in main PCB envelope",
            "water_film_model": "No resolved liquid film; dry airflow on tilted multilayer face"}


def main(mesh: Path, work: Path, iterations: int) -> None:
    work.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(Path(__file__), work / "driver.py")
    evidence: dict[str, Any] = {
        "schema_version": 1, "status": "NATIVE_SOLVER_FAIL", "requirements_status": "OPEN_INPUT_QUALIFICATION",
        "native_run_attempted": True, "physical_gates": PHYSICAL,
        "work_local_only": work.relative_to(ROOT).as_posix(), "mesh_sha256": sha(mesh),
        "source_power_w": 9.5, "ambient_c": 55, "speed_kmh": 120,
        "junction_to_case_models_qualified": False, "design_acceptance": False,
    }
    session = None
    try:
        session = import_module("ansys.fluent.core").launch_fluent(
            product_version="26.1.0", fluent_path=str(EXES["fluent"]), precision="double", dimension=3,
            processor_count=4, ui_mode="no_gui", cwd=str(work),
        )
        evidence["software_version"] = session.get_fluent_version().value
        session.transcript.start(file_name=str(work / "console.log"), write_to_stdout=False)
        session.settings.file.read_mesh(file_name=str(mesh))
        session.settings.mesh.check()
        write(work / "native-zones.json", session.settings.setup.cell_zone_conditions.get_state())
        evidence["setup"] = prepare(session, work)
        for first in range(0, iterations, 200):
            session.settings.solution.run_calculation.iterate(iter_count=min(200, iterations-first))
            history = session.monitors.get_monitor_set_data("residual")
            last = {k: float(v[-1]) for k, v in history[1].items() if len(v)}
            evidence["last_residuals"] = last
            evidence["iteration"] = int(history[0][-1])
            write(work / "progress.json", evidence)
            print(json.dumps({"iteration": evidence["iteration"], "residuals": last}), flush=True)
            if all(last.get(k, math.inf) < (.000001 if k == "energy" else .0001)
                   for k in ("continuity", "x-velocity", "y-velocity", "z-velocity", "energy", "k", "omega")):
                break
        for name in evidence["setup"]["heat_sources_w"]:
            session.settings.results.report.volume_integrals.maximum(
                cell_zones=[name], cell_function="temperature", write_to_file=True,
                file_name=str(work / f"temperature-{name}.txt"),
            )
        evidence["package_envelope_temperatures_c_diagnostic_only"] = {
            name: net_value(work / f"temperature-{name}.txt")-273.15 for name in evidence["setup"]["heat_sources_w"]
        }
        session.settings.results.report.fluxes.heat_transfer(
            zones=["inlet_55c_120kmh", "outlet_55c", *[n for n in evidence["setup"]["boundaries"] if n.startswith("roof_55c")]], write_to_file=True,
            file_name=str(work / "energy.txt"),
        )
        evidence["energy_imbalance_fraction"] = abs(net_value(work / "energy.txt"))/9.5
        session.settings.results.report.fluxes.mass_flow(
            zones=["inlet_55c_120kmh", "outlet_55c"], write_to_file=True,
            file_name=str(work / "mass.txt"),
        )
        evidence["net_mass_imbalance_kg_s"] = net_value(work / "mass.txt")
        outer_walls = [name for name in session.settings.setup.boundary_conditions.wall.get_object_names()
                       if name.startswith("air_region_2-") and not name.endswith("-shadow")]
        session.settings.results.report.forces(
            option="forces", wall_zones=outer_walls, direction_vector=[0, 1, 0],
            write_to_file=True, file_name=str(work / "drag.txt"),
        )
        evidence["drag_report_local_only"] = (work / "drag.txt").relative_to(ROOT).as_posix()
        requests = import_module("ansys.fluent.core.fields.field_data.requests")
        pressure = session.fields.field_data.get_field_data(requests.ScalarFieldDataRequest(
            surfaces=outer_walls, field_name="pressure", node_value=False, boundary_value=True,
        ))
        write(work / "pressure-facets.json", {name: pressure[name].tolist() for name in outer_walls})
        evidence["pressure_facet_count"] = sum(len(pressure[name]) for name in outer_walls)
        session.settings.file.write_case_data(file_name=str(work / "pod.cas.h5"))
        evidence["solver_iterations_completed"] = True
        # Scope remains unqualified even if a screen happens to converge.
        evidence["status"] = "NATIVE_SCREEN_COMPLETED"
    except Exception:
        evidence["blocker"] = traceback.format_exc()
        print(evidence["blocker"], flush=True)
    finally:
        if session is not None:
            session.exit()
    evidence["artifacts_sha256"] = {p.name: sha(p) for p in work.iterdir() if p.is_file() and p.suffix in {".txt", ".log", ".h5", ".py"}}
    write(work / "result.json", evidence)
    write(OUT / "pod_screen.sha256.json", evidence)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mesh", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--iterations", type=int, default=1000)
    args = parser.parse_args()
    main(args.mesh.resolve(), args.work.resolve(), args.iterations)
