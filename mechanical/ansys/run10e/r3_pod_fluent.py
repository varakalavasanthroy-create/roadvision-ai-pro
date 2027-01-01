"""Native pod continuation with a measured, independently checked mass balance."""

import argparse
import gzip
import math
import re
import shutil
from importlib import import_module
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import EXES, PHYSICAL, ROOT, sha, write
from mechanical.ansys.run10e.fluent_native import net_value
from mechanical.ansys.run10e.pod_screen import prepare
from mechanical.ansys.run10e.r2_fluent import numerics, observe
from mechanical.ansys.run10e.r3_mesh_inputs import cluster_cad_radiation, verify_interfaces

POWERS = {"awr2944_2p2w_bga_envelope": 2.2, "imx8mp_3p5w": 3.5,
          "hailo8l_2p0w_envelope": 2.0, "main_pcb_envelope": 1.8}
FLOW = ["inlet_55c_120kmh", "outlet_55c"]


def configure(settings: Any, r4: bool = False) -> dict[str, Any]:
    report = numerics(settings)
    step = settings.solution.run_calculation.pseudo_time_settings.time_step_method
    step.time_step_method.set_state("automatic")
    step.length_scale_methods.set_state("conservative")
    step.time_step_size_scale_factor.set_state(.2 if r4 else .5)
    step.auto_time_size_calc_solid_zone.set_state(True)
    step.time_solid_scale_factor.set_state(1.0 if r4 else .5)
    if r4:
        controls = settings.solution.controls
        factors = (
            ("global_pseudo_time", controls.pseudo_time_explicit_relaxation_factor.global_dt_pseudo_relax),
            ("under_relaxation", controls.under_relaxation),
        )
        for name, equations in factors:
            keys = set(equations.get_object_names()) if equations.is_active() else set()
            key = next((item for item in ("temperature", "energy") if item in keys), None)
            if key is None:
                continue
            equations[key].set_state(.95)
            actual = equations[key].get_state()
            if not math.isclose(actual, .95, abs_tol=1e-12):
                raise ValueError(f"Fluent did not apply the requested energy relaxation factor: {actual}")
            report["energy_under_relaxation"] = {"control": name, "equation_key": key, "value": actual}
            break
        else:
            raise ValueError("Fluent did not expose an energy relaxation factor for the coupled pseudo-transient solve")
    operating = settings.setup.general.operating_conditions
    operating.gravity.enable.set_state(True)
    operating.gravity.components.set_state([0, 0, -9.81])
    operating.operating_temperature.set_state(328.15)
    density = settings.setup.materials.fluid["air"].density
    density.set_state({"option": "incompressible-ideal-gas"})
    return {**report, "automatic_pseudo_time_readback": step.get_state(), "density_readback": density.get_state()}


def radiation(settings: Any, work: Path, ray_tracing: bool = False) -> dict[str, Any]:
    models = settings.setup.models.radiation
    models.model.set_state("s2s")
    if ray_tracing:
        view = models.s2s.viewfactor_settings
        view.basis.set_state("cluster-to-cluster")
        view.method.set_state("ray-tracing")
        clustering = models.s2s.clustering_settings.faces_per_cluster
        clustering.option.set_state("manual")
        # The polyhedral checkpoint permits just one face per surface cluster.
        clustering.global_faces_per_surface_cluster.set_state(1)
        clusters = {"basis": view.basis.get_state(), "method": view.method.get_state(),
                    "clustering": clustering.get_state()}
    else:
        clusters = cluster_cad_radiation(models)
    write(work / "radiation-config.json", clusters)
    walls = settings.setup.boundary_conditions.wall
    emissivity_walls = [name for name, wall in walls.get_state().items()
                        if "internal_emissivity" in wall.get("radiation", {})]
    for name in emissivity_walls:
        walls[name].radiation.internal_emissivity.value.set_state(.9)
    factors = work / "pod.s2s.h5"
    models.s2s.compute_write_vf(file_name=str(factors))
    if not ray_tracing:
        models.s2s.read_vf_file(file_name=str(factors))
    with factors.open("rb") as source, gzip.open(work / "pod.s2s.h5.gz", "wb") as compressed:
        shutil.copyfileobj(source, compressed)
    return {"model": models.model.get_state(), "clustering": clusters, "emissivity_wall_count": len(emissivity_walls),
            "view_factors_sha256": sha(factors), "compressed_sha256": sha(work / "pod.s2s.h5.gz")}


def wall_y_plus(session: Any, work: Path) -> dict[str, Any]:
    labels = session.fields.field_data.get_scalar_fields_info()
    key = next((name for name in labels if name in {"wall-yplus", "wall-y-plus", "y-plus"}), None)
    if key is None:
        return {"status": "UNAVAILABLE", "reason": "Native wall y+ field was not exposed"}
    settings = session.settings
    walls = [name for name in settings.setup.boundary_conditions.wall.get_object_names()
             if name.startswith("air_region") and not name.endswith("-shadow")]
    if not walls:
        return {"status": "UNAVAILABLE", "reason": "No labeled fluid-side walls"}
    path = work / "wall-y-plus.txt"
    settings.results.report.surface_integrals.facet_max(surface_names=walls, report_of=key,
                                                       write_to_file=True, file_name=str(path))
    maximum = net_value(path)
    return {"field": key, "wall_count": len(walls), "max": maximum, "below_five": 0 < maximum < 5}


def run(case: Path, work: Path, report_path: Path, iterations: int, use_radiation: bool,
        cad_interface: str | None = None, r4: bool = False) -> None:
    work.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(Path(__file__), work / "driver.py")
    data = case.with_name(case.name.replace(".cas.h5", ".dat.h5"))
    sources = (case,) if cad_interface and not r4 else (case, data)
    scope = "55°C and 120 km/h full-CAD pod CHT screening" if cad_interface else "55°C and 120 km/h sealed-pod continuation on the preserved R1 mesh"
    report: dict[str, Any] = {"status": "NATIVE_SOLVER_FAIL", "requirements_status": "OPEN_MODEL_SCOPE",
                              "scope": scope, "cad_interface": cad_interface,
                              "physical_gates": PHYSICAL, "work_local_only": work.relative_to(ROOT).as_posix(),
                              "source_sha256": {p.relative_to(ROOT).as_posix(): sha(p) for p in sources},
                              "power_w": POWERS, "samples": [], "new_iterations": 0,
                              "junction_temperature_qualified": False, "native_run_attempted": False,
                              "requested_iteration_cap": iterations}
    if r4:
        report["scope"] = "55°C and 120 km/h continuation of the saved R3 full-CAD prism checkpoint"
        report["screening_temperature_limits_c"] = {
            "awr2944_2p2w_bga_envelope": 140, "imx8mp_3p5w": 105, "hailo8l_2p0w_envelope": 85}
        report["unmodeled_requested_components"] = ["ICM-42688-P", "RPi5"]
    session = None
    try:
        session = import_module("ansys.fluent.core").launch_fluent(
            product_version="26.1.0", fluent_path=str(EXES["fluent"]), precision="double",
            dimension=3, processor_count=2 if cad_interface else 4,
            ui_mode="no_gui", cwd=str(work), start_timeout=120)
        report.update(software_version=session.get_fluent_version().value, native_run_attempted=True)
        session.transcript.start(file_name=str(work / "console.log"), write_to_stdout=False)
        settings = session.settings
        flow = FLOW
        if cad_interface and not r4:
            settings.file.read_mesh(file_name=str(case))
            settings.setup.models.energy.enabled.set_state(True)
            verify_interfaces(session, work, cad_interface == "nonconformal")
            report["cad_setup"] = prepare(session, work, cad=True)
            flow = [name for name, zone in report["cad_setup"]["boundaries"].items()
                    if zone["type"] in {"pressure-outlet", "velocity-inlet"}]
        else:
            settings.file.read_case_data(file_name=str(case))
            if r4:
                verify_interfaces(session, work, False)
                boundaries = settings.setup.boundary_conditions
                flow = [*boundaries.velocity_inlet.get_object_names(), *boundaries.pressure_outlet.get_object_names()]
        settings.mesh.check()
        session.tui.mesh.quality()
        report["numerics"] = configure(settings, r4=r4)
        report["radiation_requested"] = "s2s" if use_radiation else "none"
        write(work / "progress.json", report)
        if r4 and not use_radiation:
            settings.setup.models.radiation.model.set_state("none")
        report["radiation"] = (radiation(settings, work, ray_tracing=r4) if use_radiation
                               else {"model": settings.setup.models.radiation.model.get_state()})
        write(work / "progress.json", report)
        outer = flow + [name for name in settings.setup.boundary_conditions.wall.get_object_names()
                        if name.startswith("roof_55c")]
        for count in range(20, iterations + 1, 20):
            settings.solution.run_calculation.iterate(iter_count=20)
            steps, values = session.monitors.get_monitor_set_data("residual")
            residuals = {key: float(row[-1]) for key, row in values.items() if len(row)}
            mass_file, heat_file = work / "mass.txt", work / "energy.txt"
            settings.results.report.fluxes.mass_flow(zones=flow, write_to_file=True, file_name=str(mass_file))
            settings.results.report.fluxes.heat_transfer(zones=outer, write_to_file=True, file_name=str(heat_file))
            latest_mass = mass_file.read_text().rsplit("Mass Flow Rate", 1)[-1]
            inlet = sum(float(value) for value in re.findall(r"inlet_55c_120kmh(?:_\d+)?\s+([\d.eE+-]+)", latest_mass))
            source = float(re.findall(r"User Energy Source\s+([\d.eE+-]+)", heat_file.read_text())[-1])
            component = {name: observe(settings, work, f"temperature-{name}", [name], False) for name in POWERS}
            sample: dict[str, Any] = {"iteration": int(steps[-1]), "continuity": residuals["continuity"], "energy": residuals["energy"],
                      "net_mass_imbalance_pct": 100 * abs(net_value(mass_file)) / abs(inlet),
                      "net_energy_imbalance_pct": 100 * abs(net_value(heat_file)) / sum(POWERS.values()),
                      "component_envelope_c": component, "verified_heat_source_w": source, "residuals": residuals}
            report["samples"].append(sample)
            if r4 and count == 20:
                report["starting_iteration_from_native_monitor"] = sample["iteration"] - count
            recent = report["samples"][-6:]
            mass = [row["net_mass_imbalance_pct"] for row in recent]
            stable = len(recent) == 6 and max(mass) < .1 and max(mass) - min(mass) < .01
            temp_drift = max(max(row["component_envelope_c"][name] for row in recent)
                             - min(row["component_envelope_c"][name] for row in recent) for name in POWERS)
            report.update(new_iterations=count, mass_stable_over_100=stable, component_drift_c_over_100=temp_drift,
                          converged=((not r4 or count >= 500) and len(recent) == 6 and (sample["continuity"] < 1e-4 or stable)
                                     and sample["energy"] < 1e-6 and sample["net_energy_imbalance_pct"] < 1
                                     and math.isclose(source, 9.5, abs_tol=1e-4) and temp_drift <= .05))
            if r4:
                report["component_envelope_limits_pass"] = {
                    name: component[name] <= limit for name, limit in report["screening_temperature_limits_c"].items()}
            write(work / "progress.json", report)
            if report["converged"] or count % 100 == 0 or (work / "stop-after-block").exists():
                settings.file.write_case_data(file_name=str(work / "checkpoint.cas.h5"))
                if cad_interface:
                    try:
                        report["wall_y_plus"] = wall_y_plus(session, work)
                    except Exception as error:
                        report["wall_y_plus"] = {"status": "UNAVAILABLE", "reason": str(error)}
            if (work / "stop-after-block").exists():
                report["stop_reason"] = "Local stop requested after a completed monitor block and checkpoint"
                break
            if report["converged"]:
                report["status"] = "NATIVE_SCREEN_CONVERGED"
                break
    except Exception as error:
        report["blocker"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        if session is not None:
            session.exit()
        report["artifacts_sha256"] = {p.name: sha(p) for p in work.iterdir()
                                      if p.is_file() and p.suffix in {".log", ".txt", ".h5", ".gz", ".py", ".json"}}
        write(report_path, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--iterations", type=int, default=800)
    parser.add_argument("--without-radiation", action="store_true")
    parser.add_argument("--cad-interface", choices=("spaceclaim", "nonconformal"))
    parser.add_argument("--resume-r4", action="store_true", help="Continue a saved R3 shared-topology pod case and data")
    args = parser.parse_args()
    if args.resume_r4 and (args.cad_interface != "spaceclaim" or not 500 <= args.iterations <= 1000 or args.iterations % 20):
        parser.error("--resume-r4 requires --cad-interface spaceclaim and 500 to 1000 iterations in blocks of 20")
    run(args.case.resolve(), args.work.resolve(), args.out.resolve(), args.iterations, not args.without_radiation,
        args.cad_interface, r4=args.resume_r4)
