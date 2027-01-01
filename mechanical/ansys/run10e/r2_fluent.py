"""Native conjugate heat-transfer screening with independent convergence checks."""

import argparse
import gzip
import json
import math
import re
import shutil
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np

from mechanical.ansys.run10e.common import EXES, PHYSICAL, ROOT, sha, write
from mechanical.ansys.run10e.fluent_native import CRITERIA, net_value
from mechanical.ansys.run10e.pod_screen import properties


def numerics(settings: Any) -> dict[str, Any]:
    methods = settings.solution.methods
    methods.p_v_coupling.flow_scheme.set_state("Coupled")
    methods.pseudo_time_method.formulation.coupled_solver.set_state("global-time-step")
    pressure = methods.spatial_discretization.discretization_scheme["pressure"]
    candidates = pressure.allowed_values()
    selected = next(option for option in candidates if "body-force-weighted" in option.lower())
    pressure.set_state(selected)
    control = settings.solution.monitor.residual
    for name, limit in CRITERIA.items():
        control.equations[name].absolute_criteria.set_state(limit/100)
    control.options.n_save.set_state(20000)
    control.options.print.set_state(False)
    return {"pressure_velocity": methods.p_v_coupling.flow_scheme.get_state(),
            "pseudo_time": methods.pseudo_time_method.formulation.coupled_solver.get_state(),
            "pressure": pressure.get_state()}


def material_properties(name: str) -> tuple[float, float, float]:
    if name.startswith("az91d"):
        return 1810, 1000, 72
    if name.startswith("tr90"):
        return 1010, 1600, .22
    if "seal" in name or "gasket" in name:
        return 1150, 1500, .2
    return properties(name)


def set_sources(settings: Any, work: Path, powers: dict[str, float]) -> None:
    for name, power in powers.items():
        report = work / f"source-volume-{name}.txt"
        settings.results.report.volume_integrals.volume(
            cell_zones=[name], write_to_file=True, file_name=str(report),
        )
        volume = net_value(report)
        assert volume > 0
        source = settings.setup.cell_zone_conditions.solid[name].sources
        source.enable.set_state(True)
        source.terms["energy"].resize(1)
        source.terms["energy"][0].set_state({"option": "value", "value": power/volume})


def glasses(session: Any, work: Path, ambient: float) -> tuple[list[str], list[str], dict[str, float]]:
    settings = session.settings
    settings.setup.models.energy.enabled.set_state(True)
    settings.setup.models.viscous.model.set_state("laminar")
    operating = settings.setup.general.operating_conditions
    operating.gravity.enable.set_state(True)
    operating.gravity.components.set_state([0, 0, -9.81])
    operating.operating_temperature.set_state(ambient)
    settings.setup.materials.fluid["air"].density.set_state({"option": "incompressible-ideal-gas"})
    solids = settings.setup.cell_zone_conditions.solid
    names = solids.get_object_names()
    for name in names:
        rho, cp, conductivity = material_properties(name)
        material = f"r2_{name}"
        settings.setup.materials.solid.create(name=material)
        settings.setup.materials.solid[material].set_state({
            "density": {"option": "value", "value": rho},
            "specific_heat": {"option": "value", "value": cp},
            "thermal_conductivity": {"option": "value", "value": conductivity},
        })
        solids[name].general.material.set_state(material)
    walls = settings.setup.boundary_conditions.wall
    wall_names = walls.get_object_names()
    requests = import_module("ansys.fluent.core.fields.field_data.requests")
    air_walls = [name for name in wall_names if name.startswith("air_region") and not name.endswith("-shadow")]
    boxes = session.fields.field_data.get_field_data(requests.SurfaceFieldDataRequest(
        surfaces=air_walls, data_types=[requests.SurfaceDataType.Vertices],
    ))
    # All exterior chamber faces have vertices on the native enclosure planes.
    limits = [(-.11, .11), (-.06, .21), (-.06, .06)]
    outer = []
    for name in air_walls:
        coordinates = boxes[name].vertices
        on_plane = [abs(coordinates[:, axis]-pos) < 1e-6
                    for axis, pair in enumerate(limits) for pos in pair]
        if np.any(on_plane, axis=0).all():
            outer.append(name)
    assert outer, "Native outer enclosure walls not identified"
    for name in outer:
        thermal = walls[name].thermal
        thermal.thermal_condition.set_state("Mixed")
        thermal.heat_transfer_coeff.value.set_state(5)
        thermal.free_stream_temp.value.set_state(ambient)
        thermal.external_emissivity.value.set_state(.8)
        thermal.ext_rad_temperature.value.set_state(ambient)
    radiation = settings.setup.models.radiation
    radiation.model.set_state("s2s")
    participated = []
    for name in wall_names:
        wall = walls[name]
        if "internal_emissivity" in wall.radiation.get_active_child_names():
            wall.radiation.internal_emissivity.value.set_state(.9)
            participated.append(name)
    assert participated
    vf = work / "enclosure.s2s.h5"
    radiation.s2s.compute_write_vf(file_name=str(vf))
    assert vf.is_file()
    radiation.s2s.read_vf_file(file_name=str(vf))
    with vf.open("rb") as source, gzip.open(str(vf)+".gz", "wb") as compressed:
        shutil.copyfileobj(source, compressed)
    skin = [name for name in air_walls if "tr90_nose_pad_" in name or "tr90_curved_temple_" in name]
    assert any("nose_pad" in name for name in skin) and any("temple" in name for name in skin)
    powers = {"left_mcu_board_envelope": .325, "microled_525nm_peripheral_module": .325}
    settings.solution.initialization.hybrid_initialize()
    set_sources(settings, work, powers)
    write(work / "boundary-evidence.json", {"outer_mixed_walls": outer, "radiating_walls": participated,
                                            "skin_envelope_walls": skin, "gravity_m_s2": [0, 0, -9.81],
                                            "radiation": radiation.model.get_state(), "view_factors_sha256": sha(vf),
                                            "compressed_view_factors_sha256": sha(Path(str(vf)+".gz")),
                                            "thermal_conditions": {name: walls[name].thermal.get_state() for name in outer}})
    return outer, skin, powers


def observe(settings: Any, work: Path, tag: str, zones: list[str], surface: bool) -> float:
    path = work / f"{tag}.txt"
    if surface:
        settings.results.report.surface_integrals.facet_max(
            surface_names=zones, report_of="temperature", write_to_file=True, file_name=str(path),
        )
    else:
        settings.results.report.volume_integrals.maximum(
            cell_zones=zones, cell_function="temperature", write_to_file=True, file_name=str(path),
        )
    return net_value(path)-273.15


def archive_stopped_pod(case: Path, data: Path, work: Path, output: Path, reason: str) -> None:
    """Preserve the last complete native monitor block after the process stops."""
    report = json.loads((work / "progress.json").read_text())
    if not report["native_run_attempted"] or report["software_version"] != "26.1.0" or report["converged"]:
        raise ValueError("Expected an unconverged native Fluent 26.1.0 continuation")
    temperatures = {
        name: net_value(work / f"temperature-{name}.txt") - 273.15 for name in report["sources_w"]
    }
    sample = report["monitor_samples"][-1]
    imbalance = 100 * abs(net_value(work / "net-energy.txt")) / sum(report["sources_w"].values())
    if max(temperatures.values()) != sample["max_temperature_c"] or imbalance != sample["energy_imbalance_pct"]:
        raise ValueError("Native flow monitors disagree with the last completed sample")
    if sha(case) != report["input_sha256"]:
        raise ValueError("Original pod case changed during continuation")
    report.update(blocker=reason, native_exit_status="INTERRUPTED_AFTER_NATIVE_MONITOR_BLOCK",
                  component_temperature_c_diagnostic=temperatures,
                  source_case_data_sha256={path.relative_to(ROOT).as_posix(): sha(path)
                                           for path in (case, data)},
                  artifacts_sha256={p.name: sha(p) for p in sorted(work.iterdir())
                                    if p.is_file() and p.suffix in {".log", ".txt", ".py", ".json"}})
    write(output, report)


def main(source: Path, work: Path, output: Path, ambient_c: float, iterations: int, pod: bool) -> None:
    work.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(Path(__file__), work / "driver.py")
    report: dict[str, Any] = {
        "status": "NATIVE_SOLVER_FAIL", "requirements_status": "OPEN_MODEL_SCOPE",
        "work_local_only": work.relative_to(ROOT).as_posix(), "input_sha256": sha(source),
        "ambient_c": ambient_c, "native_run_attempted": False, "physical_gates": PHYSICAL,
    }
    session = None
    try:
        session = import_module("ansys.fluent.core").launch_fluent(
            product_version="26.1.0", fluent_path=str(EXES["fluent"]), precision="double",
            dimension=3, processor_count=4, ui_mode="no_gui", cwd=str(work), start_timeout=120,
        )
        report["native_run_attempted"] = True
        report["software_version"] = session.get_fluent_version().value
        session.transcript.start(file_name=str(work / "console.log"), write_to_stdout=False)
        settings = session.settings
        if pod:
            settings.file.read_case_data(file_name=str(source))
            outer = ["inlet_55c_120kmh", "outlet_55c", *[
                name for name in settings.setup.boundary_conditions.wall.get_object_names() if name.startswith("roof_55c")
            ]]
            skin: list[str] = []
            powers = {"awr2944_2p2w_bga_envelope": 2.2, "imx8mp_3p5w": 3.5,
                      "hailo8l_2p0w_envelope": 2, "main_pcb_envelope": 1.8}
            report["scope"] = "Continued R1 sealed-pod flow/CHT mesh. Envelope maxima, not junction models. RPi5 absent."
        else:
            settings.file.read_mesh(file_name=str(source))
            outer, skin, powers = glasses(session, work, ambient_c+273.15)
            report["scope"] = "Rectilinear surrogate CHT in buoyant air enclosure. Full temple/nose surface maxima bound contact patches."
        settings.mesh.check()
        session.tui.mesh.quality()
        report["solver_settings"] = numerics(settings)
        report["sources_w"] = powers
        history = []
        total_power = sum(powers.values())
        for start in range(0, iterations, 20):
            settings.solution.run_calculation.iterate(iter_count=min(20, iterations-start))
            residual_data = session.monitors.get_monitor_set_data("residual")
            residuals = {key: float(values[-1]) for key, values in residual_data[1].items() if len(values)}
            temperature = (max(observe(settings, work, f"temperature-{name}", [name], False) for name in powers)
                           if pod else observe(settings, work, "skin-temperature", skin, True))
            flux_file = work / "net-energy.txt"
            settings.results.report.fluxes.heat_transfer(
                zones=outer, write_to_file=True, file_name=str(flux_file),
            )
            flux = flux_file.read_text()
            sources = re.findall(r"User Energy Source\s+([0-9.eE+-]+)", flux)
            source_verified = bool(sources) and math.isclose(float(sources[-1]), total_power, abs_tol=1e-5)
            step = int(residual_data[0][-1])
            history.append({"iteration": step, "max_temperature_c": temperature,
                            "energy_imbalance_pct": 100*abs(net_value(flux_file))/total_power})
            report.update(last_residuals=residuals, source_power_verified=source_verified,
                          monitor_samples=history, energy_imbalance_pct=history[-1]["energy_imbalance_pct"])
            window = [row for row in history if step - row["iteration"] <= 100]
            min_span = step - window[0]["iteration"]
            drift = max(row["max_temperature_c"] for row in window)-min(row["max_temperature_c"] for row in window)
            report["last_100_monitor_span_c"] = drift if min_span == 100 else None
            report["converged"] = bool(
                min_span == 100 and drift <= .05 and source_verified and history[-1]["energy_imbalance_pct"] < 1
                and all(0 <= residuals.get(name, math.inf) < limit for name, limit in CRITERIA.items())
            )
            write(work / "progress.json", report)
            if report["converged"]:
                break
        if pod:
            report["component_temperature_c_diagnostic"] = {
                name: observe(settings, work, f"final-{name}", [name], False) for name in powers
            }
        else:
            report["skin_envelope_raw_c"] = temperature
            report["skin_envelope_upper_c"] = temperature+.30
            report["skin_limit_c"] = 41 if ambient_c == 25 else 43
            report["skin_limit_pass"] = report["converged"] and temperature+.30 <= report["skin_limit_c"]
        if report["converged"] and report["software_version"] == "26.1.0":
            report["status"] = "NATIVE_SCREEN_CONVERGED"
        settings.file.write_case_data(file_name=str(work / "result.cas.h5"))
    except Exception as error:
        report["blocker"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        if session is not None:
            session.exit()
        report["artifacts_sha256"] = {p.name: sha(p) for p in sorted(work.iterdir())
                                      if p.is_file() and p.suffix.lower() in {".log", ".txt", ".h5", ".py", ".gz", ".json"}}
        write(output, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "work", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--ambient-c", type=float, required=True)
    parser.add_argument("--iterations", type=int, default=1000)
    parser.add_argument("--pod", action="store_true")
    args = parser.parse_args()
    main(args.source.resolve(), args.work.resolve(), args.out.resolve(), args.ambient_c, args.iterations, args.pod)
