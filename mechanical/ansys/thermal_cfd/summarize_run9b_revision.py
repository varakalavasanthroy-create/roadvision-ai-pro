"""Combine native revision 2 runs without promoting surrogate evidence to release."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING or __package__:
    from .run9b_fluent_native import CRITERIA, digest, net_value, write_json
else:
    _native = import_module("run9b_fluent_native")
    CRITERIA, digest, net_value, write_json = _native.CRITERIA, _native.digest, _native.net_value, _native.write_json

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"


def accepted(row: dict[str, Any]) -> bool:
    """All physical and numerical conditions are required; a status string is insufficient."""
    def finite(value: Any) -> bool:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

    metrics = ("energy_imbalance_fraction", "skin_drift_since_previous_block_c",
               "T_skin_max_c", "T_skin_raw_max_c", "T_brow_max_c")
    if not all(finite(row.get(key)) for key in metrics):
        return False
    return bool(
        row.get("converged") is True and row.get("status") == "NATIVE_SOLVER_PASS"
        and row.get("source_power_verified") is True
        and row.get("ambient_c") == 38 and row.get("power_w") in {.5, .5625, .65}
        and 0 <= row.get("energy_imbalance_fraction", math.inf) < .001
        and abs(row.get("skin_drift_since_previous_block_c", math.inf)) < .01
        and row.get("temperature_includes_uncertainty") is True
        and row.get("uncertainty_c") == .30
        and math.isclose(row["T_skin_max_c"], row["T_skin_raw_max_c"] + .30, abs_tol=1e-8)
        and all(finite(row["last_residuals"].get(k, math.inf))
                and 0 <= row["last_residuals"].get(k, math.inf) <= v for k, v in CRITERIA.items())
        and all(condition["thermal_condition"] == "Heat Flux"
                and condition["heat_flux"]["value"] == 0
                for condition in row.get("skin_contact_conditions", {}).values())
        and len(row.get("skin_contact_conditions", {})) == 8
        and row.get("coupled_wall_pairs") == 11
        and len(row.get("interface_conditions", {})) == 22
        and set(row.get("interface_conditions", {}).values()) == {"Coupled"}
        and row.get("flow_held_fixed_after_convergence") is False
    )


def skin_limit_pass(row: dict[str, Any]) -> bool:
    return accepted(row) and 38 <= row["T_skin_max_c"] <= 41.0


def plot_contacts(source: Path, run_id: str, mesh_cells: int) -> None:
    """Collapse coincident wall/shadow facets with their conservative maximum."""
    field = json.loads(source.read_text("utf8"))
    if not field["converged"]:
        raise ValueError("Unconverged facets cannot be promoted")
    merged: dict[tuple[tuple[float, ...], ...], dict[str, Any]] = {}
    for face in field["faces"]:
        face_key = tuple(sorted(tuple(round(v, 12) for v in point) for point in face["vertices_m"]))
        if face_key not in merged or face["temperature_c"] > merged[face_key]["temperature_c"]:
            merged[face_key] = face
    faces = list(merged.values())
    field.update({"run_id": run_id, "faces": faces, "conservative_wall_shadow_max": True,
                  "uncertainty_c": .30, "mesh_cells": mesh_cells})
    write_json(OUT / "fluent_skin_faces.json", field)
    import_module("matplotlib").use("Agg")
    plt = import_module("matplotlib.pyplot")
    collections = import_module("matplotlib.collections")
    colors = import_module("matplotlib.colors")
    np = import_module("numpy")
    norm = colors.Normalize(min(f["temperature_c"] for f in faces), max(f["temperature_c"] for f in faces))
    fig, axes = plt.subplots(1, 4, figsize=(10, 5), layout="constrained")
    for axis, key, title in zip(axes, ("nose_left", "nose_right", "temple_left", "temple_right"),
                                ("Left nose pad", "Right nose pad", "Left temple", "Right temple"), strict=True):
        selected = [f for f in faces if key in f["zone"]]
        pc = collections.PolyCollection(
            [[[1000 * v[0], 1000 * v[1]] for v in f["vertices_m"]] for f in selected],
            array=np.array([f["temperature_c"] for f in selected]), cmap="inferno", norm=norm,
            edgecolors="#aaaaaa", linewidths=.25,
        )
        axis.add_collection(pc)
        axis.autoscale_view()
        axis.set_aspect("equal")
        axis.set_title(title, fontsize=10)
        axis.set_xlabel("x (mm)")
        axis.set_ylabel("y (mm)")
    fig.colorbar(pc, ax=list(axes), label="Raw native temperature (C); add 0.30 C uncertainty", shrink=.8)
    fig.suptitle(f"Fluent 26.1: native contact facets, {field['power_w']:.2f} W at 38 C\n"
                 f"{mesh_cells:,} cells; conservative wall/shadow maximum; no skin heat sink", fontsize=11)
    fig.savefig(OUT / "fluent_skin_temp_contour.png", dpi=150)
    plt.close(fig)


def summarize(workdirs: list[Path]) -> dict[str, Any]:
    cases, runs = [], []
    for work in workdirs:
        run = json.loads((work / "run.json").read_text("utf8"))
        if run["status"] != "COMPLETE":
            raise ValueError(f"Incomplete native run {work}")
        transcript = work / "console.log"
        text = transcript.read_text(errors="replace")
        if "Checking mesh" not in text or "cabin_k" not in text or "brow_generation" not in text:
            raise ValueError("Native mesh check and both loaded UDF hooks must be retained")
        runs.append({
            "id": work.name, "mesh": run["mesh"], "velocity_ms": run["inlet_velocity_ms"],
            "logs_local_only": work.relative_to(ROOT.parents[2]).as_posix(),
            "transcript_sha256": digest(transcript),
            "input_sha256": {p.name: digest(p) for p in work.iterdir()
                             if p.is_file() and p.suffix in {".py", ".c", ".yaml", ".msh"}},
        })
        for row in run["cases"]:
            tag = f"38C_{round(row['power_w'] * 10000)}"
            flux = work / f"flux-{tag}.txt"
            source_power = float(re.findall(r"User Energy Source\s+([0-9.eE+-]+)", flux.read_text())[-1])
            if not (math.isclose(source_power, row["power_w"], abs_tol=1e-6)
                    and math.isclose(net_value(work / f"skin-{tag}.txt") - 273.15,
                                     row["T_skin_raw_max_c"], abs_tol=1e-8)
                    and math.isclose(abs(net_value(flux)) / row["power_w"],
                                     row["energy_imbalance_fraction"], abs_tol=1e-12)):
                raise ValueError("JSON metrics disagree with retained native report files")
            cases.append({**row, "run_id": work.name, "mesh_cells": run["mesh"]["cells"],
                          "mesh_refined": run["mesh"]["refined"],
                          "expanded_domain": run["mesh"].get("expanded_domain", False),
                          "native_source_power_w": source_power,
                          "native_energy_net_w": net_value(flux),
                          "native_report_sha256": {kind: digest(work / f"{kind}-{tag}.txt")
                                                   for kind in ("skin", "brow", "flux")}})
    converged = all(accepted(row) for row in cases)
    worst = max(cases, key=lambda r: r["T_skin_max_c"])
    low_flow = [r for r in cases if r["inlet_velocity_ms"] == .05 and r["power_w"] == .65]
    coarse = next(r for r in low_flow if not r["mesh_refined"] and not r["expanded_domain"])
    fine = next(r for r in low_flow if r["mesh_refined"] and not r["expanded_domain"])
    expanded = next(r for r in low_flow if r["expanded_domain"])
    mesh_delta = abs(fine["T_skin_max_c"] - coarse["T_skin_max_c"])
    domain_delta = abs(expanded["T_skin_max_c"] - coarse["T_skin_max_c"])
    skin = worst["T_skin_max_c"] if converged else None
    source_volume = 4.2e-6
    target_pass = (converged and all(skin_limit_pass(row) for row in cases)
                   and mesh_delta <= .30 and domain_delta <= .30)
    previous = json.loads((OUT / "fluent_revision1_failed.json").read_text("utf8"))
    correlation = max(r["T_skin_max_c"] for r in cases if r["power_w"] == .5625)
    report: dict[str, Any] = {
        "schema_version": 1, "design_revision": 2,
        "status": "NATIVE_SOLVER_PASS" if converged else "NATIVE_SOLVER_FAIL",
        "requirements_status": "OPEN_MODEL_SCOPE" if target_pass else "FAIL_THERMAL_TARGET",
        "thermal_target_status": "PASS_TESTED_CASES" if target_pass else "FAIL",
        "software_version": "ANSYS Fluent 2026 R1 / 26.1.0 / Build Id 10262",
        "automation_version": "ansys-fluent-core 0.45.1", "native_run_attempted": True,
        "ambient_c": 38.0, "requested_power_range_w": [.5, .65], "converged": converged,
        "T_skin_max_c": skin, "T_skin_raw_max_c": worst["T_skin_raw_max_c"] if converged else None,
        "T_brow_max_c": max(r["T_brow_max_c"] for r in cases) if converged else None,
        "uncertainty_c": .30, "temperature_includes_uncertainty": True,
        "margin_below_43_c": 43 - skin if skin is not None else None,
        "thermal_limit_pass": target_pass, "run8_analytical_bound_c": 41.0,
        "native_minus_run8_bound_c": skin - 41 if skin is not None else None,
        "run8_correlation": {"power_w": .5625, "native_upper_c": correlation if converged else None,
                             "analytical_bound_c": 41.0,
                             "difference_c": correlation - 41 if converged else None},
        "skin_definition": "Maximum over four contact patches AND their insulated air-side shadows",
        "model": "Explicit-pad floating U-frame CHT surrogate; AZ91D brow and TR90 temples/pads",
        "geometry": {"nose_pad_each_mm": [5, 11, 1], "support_each_mm": [.5, .5, 9],
                     "nose_pad_center_x_mm": [-5, 5], "support_y_mm": [0, .5],
                     "skin_temperature_prescribed": False, "body_heat_sink": False},
        "source_volume_verified_m3": source_volume,
        "source_volume_verification": "Generated volume and native integrated source at each requested power",
        "materials": previous["materials"], "analytical_screen_only": previous["analytical_screen_only"],
        "cases": cases, "runs": runs, "worst_case": {"run_id": worst["run_id"], "power_w": worst["power_w"]},
        "sampled_airflow_ms": sorted({r["inlet_velocity_ms"] for r in cases}),
        "mesh_sensitivity": {"coarse_cells": coarse["mesh_cells"], "fine_cells": fine["mesh_cells"],
                             "skin_difference_c": mesh_delta, "domain_difference_c": domain_delta,
                             "within_retained_0p30c_allowance": max(mesh_delta, domain_delta) <= .30,
                             "formal_grid_independence_established": False},
        "numerics": {"pressure_velocity": "SIMPLE", "momentum": "first-order-upwind",
                     "temperature_under_relaxation": 1.0, "energy_stopping_criterion": 1e-12,
                     "residual_acceptance": CRITERIA, "energy_imbalance_limit_fraction": .001,
                     "skin_stability_limit_c": .01, "flow_frozen": False},
        "recovery": [
            "Preserved revision 1 unconverged bare-brow/floor-boundary diagnostics and native logs.",
            "Added explicit insulating pads; moved all air boundaries away from the floating frame.",
            "Retested original 0.5 m/s and lower-cooling 0.05 m/s with unchanged ambient, power and materials.",
            "Used temperature relaxation 1.0 and tighter energy stopping to close actual energy balance.",
            "First revision 2 residual-only stopping attempt is retained locally as revision2_flow005_01.",
        ],
        "limitations": [
            "Surrogate brow/source/temple sections are not the complete manufactured CAD assembly.",
            "Only the sampled airflow/domain/mesh conditions are verified; no minimum cabin airflow is certified.",
            "Two-level mesh/domain sensitivity is not a formal asymptotic discretization-error bound.",
            "Radiation, buoyancy, solar load, transient behavior, anatomical contact and component ratings remain unqualified.",
            "Nose thermal-break handling strength and skin contact under fit variation need physical qualification.",
        ],
        "physical_gates": previous["physical_gates"],
        "previous_failed_summary": {"file": "fluent_revision1_failed.json",
                                    "sha256": digest(OUT / "fluent_revision1_failed.json")},
        "current_source_sha256": {p.name: digest(p) for p in (
            ROOT / "run9b_thermal_revision.py", ROOT / "run9b_fluent_native.py", ROOT / "thermal_profiles.c")},
    }
    with (OUT / "fluent_residuals.csv").open("w", newline="", encoding="ascii") as handle:
        writer = csv.writer(handle)
        writer.writerow(["run_id", "case", "iteration", *CRITERIA])
        for work in workdirs:
            run = json.loads((work / "run.json").read_text("utf8"))
            for row in run["cases"]:
                filename = f"residuals-38C_{round(row['power_w'] * 10000)}.csv"
                with (work / filename).open(newline="", encoding="ascii") as source:
                    rows = list(csv.reader(source))
                writer.writerows([[work.name, *r] for r in rows[1:]])
    if converged:
        work = next(w for w in workdirs if w.name == worst["run_id"])
        plot_contacts(work / f"{round(worst['power_w'] * 10000)}-skin-faces.json", work.name, worst["mesh_cells"])
    report["artifacts_sha256"] = {name: digest(OUT / name) for name in (
        "fluent_residuals.csv", "fluent_skin_faces.json", "fluent_skin_temp_contour.png")}
    write_json(OUT / "fluent_thermal_summary.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workdirs", type=Path, nargs="+")
    args = parser.parse_args()
    result = summarize([p.resolve() for p in args.workdirs])
    print(json.dumps({k: result[k] for k in ("status", "thermal_target_status", "T_skin_max_c",
                                            "T_brow_max_c", "margin_below_43_c", "mesh_sensitivity")}, indent=2))
