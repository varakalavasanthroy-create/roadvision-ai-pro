"""Correlate the locked Run 9 virtual evidence. No solver or release approval is inferred."""

import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
from typing import Any

import yaml

from mechanical.ansys.rf_hfss_openems.wet_radome import screen, summarize
from validation.virtual_lab.solver_acceptance import REPORTS, release_decision, validate_evidence

ROOT = Path(__file__).resolve().parents[2]
DOC = "RUN_9_COMBINED_VIRTUAL_SIGN_OFF.md"
PASS = "NATIVE_SOLVER_PASS"
OPEN = "PHYSICAL_GATE_OPEN"
SOURCES = {
    "ngspice": "hardware/spice/outputs/ngspice_correlation_report.json",
    "openems": "mechanical/ansys/rf_hfss_openems/outputs/openems_correlation.json",
    "carla": "simulation/virtual_loop/outputs/carla_live_summary.json",
    "openscad": "mechanical/cad/opensource/outputs/openscad_report.json",
    "zephyr": "glasses/firmware_zephyr/outputs/zephyr_native_sim_report.json",
    "matlab": "simulation/matlab/outputs/summary.json",
    "kicad": "validation/virtual_lab/run9_kicad.json",
    "mapdl": "mechanical/ansys/structural_fea/outputs/mapdl_fea_summary.json",
    "fluent": "mechanical/ansys/thermal_cfd/outputs/fluent_thermal_summary.json",
    "hfss": "mechanical/ansys/rf_hfss_openems/outputs/hfss_radome_summary.json",
    "spaceclaim": "mechanical/cad/fusion360/outputs/spaceclaim_mass_cog_report.json",
    "wet": "mechanical/ansys/rf_hfss_openems/outputs/openems_wet.json",
    "rerun": "simulation/virtual_loop/outputs/run9_final/carla_live_summary.json",
}
BLOCKED = {
    "hfss": "BLOCKED_SOLVER_UNAVAILABLE",
}
LINKS = {
    "ngspice": "C-05 C-08 C-10 D2",
    "openems": "C-04 C-14 D1",
    "wet": "C-04 C-11 C-14 D1",
    "matlab": "C-07 C-09 C-11 C-12 C-14 D1 D6",
    "openscad": "C-01 C-04 D5",
    "carla": "C-06 C-08 C-09 C-11 C-12 D1 D2 D6",
    "zephyr": "C-08 C-09 C-10 D2",
    "kicad": "C-05 C-07 C-08 C-10 D2 D6",
    "mapdl": "C-01 C-04 D5",
    "fluent": "C-03 C-10",
    "hfss": "C-04 C-14 D1",
    "spaceclaim": "C-01 C-04 D5",
}
PHYSICAL = [
    "Hardware",
    "Thermal",
    "EMC",
    "RF chamber",
    "Optical lab",
    "G1–G5",
    "BIS CRS",
    "WPC ETA",
]
Evidence = dict[str, dict[str, Any]]


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def load() -> Evidence:
    return {key: json.loads((ROOT / path).read_text("utf8")) for key, path in SOURCES.items()}


def bounds(c: dict[str, Any]) -> tuple[float, float]:
    cases = c["cases"]
    require(set(cases) == {"fog30", "monsoon", "night_glare"}, "CARLA coverage")
    times = []
    for x in cases.values():
        wall = x["wall_to_first_warning_ms"]
        require(
            x["frames"] == 36
            and x["warnings"] > 0
            and 0 < wall <= 120
            and 0 < x["sim_e2e_ms"] <= 120
            and x["foveal_pixels"] == 0
            and 3 <= x["flash_hz"] <= 4
            and 0 < x["modeled_blank_us"] < 15000,
            "CARLA safety limits",
        )
        times.append(wall)
    return min(times), max(times)


def validate(data: Evidence) -> None:
    require(set(data) == set(SOURCES), "Evidence source coverage")
    for key, item in data.items():
        if key == "matlab":
            require(
                item["evidence"] == "SIL_HARNESS_PASS" and 0 < item["fusion"]["yaw_error_deg"] < 1,
                "MATLAB synthetic evidence",
            )
        else:
            require(item["status"] == BLOCKED.get(key, PASS), f"{key} disposition")
        if key in REPORTS:
            try:
                validate_evidence(key, item)
            except (AssertionError, KeyError, TypeError, ValueError, OSError) as error:
                raise ValueError(f"{key}: {error}") from error
    for key in ("carla", "rerun"):
        bounds(data[key])
    z = data["zephyr"]
    require(
        z["exit_code"] == 0
        and z["checks"] == dict(gate_us=5000, modeled_extinction_us=8000, bytes=64, foveal_pixels=0)
        and "4.5.1" in z["stdout"],
        "Zephyr",
    )
    native = data["ngspice"]["native"]
    require(0 < native["t_blank_ms"] < 15 and native["V_clamp_peak_V"] <= 40, "ngspice")
    boards = data["kicad"]["boards"]
    require(set(boards) == {"glasses_rigid_flex", "pod_awr2944_ro4350b"}, "KiCad coverage")
    for board in boards.values():
        require(board["erc"] == board["drc"] == board["unconnected"] == 0, "KiCad findings")
        for rule in ["erc", "drc"]:
            source = (ROOT / board[rule + "_source"]).read_bytes().replace(b"\r\n", b"\n")
            require(
                hashlib.sha256(source).hexdigest() == board[rule + "_sha256_lf"], "KiCad source"
            )
    for case, limit in [("glasses", 44), ("pod", 340)]:
        part = data["openscad"][case]
        mass = part["mesh_plus_payload_g"]
        require(
            0 < mass <= limit and abs(mass - part["analytical"]["mass_g"]) < 0.01,
            "mass correlation",
        )
    require(
        0.50 <= data["openscad"]["glasses"]["analytical"]["rear_fraction"] <= 0.55,
        "glasses balance",
    )
    wet = data["wet"]
    base = data["openems"]
    require(
        0 <= wet["max_mesh_difference_db"] <= 0.25
        and 0 <= wet["max_analytic_difference_db"] <= 0.1
        and wet["physical"] == base["physical"] == OPEN
        and wet["gap_mm"] == base["d_gap_opt_mm"] == 1.9,
        "RF evidence",
    )
    with (ROOT / SOURCES["wet"]).with_suffix(".csv").open(encoding="utf8") as f:
        actual = summarize(list(csv.DictReader(f)))
    for key, value in actual.items():
        require(value == wet[key], "wet table mismatch")
    for key, val in screen().items():
        require(math.isclose(wet["selection"][key], val, abs_tol=1e-8), "wet screen mismatch")
    for key, expected in [
        ("s11_db", base["dry_worst_s11_db"]),
        ("two_way_db", base["dry_max_two_way_db"]),
        ("eirp_dbm", base["max_effective_dbm"]),
    ]:
        require(abs(wet["dry_max"]["control"][key] - expected) < 0.01, "control drift")
    require(
        abs(wet["max_loss_db"]["control"]["0.2"] - base["max_two_way_db"]["0.2"]) < 0.01
        and abs(data["matlab"]["radar"]["avg_dbm"] - base["pre_wall_dbm"]) < 0.005,
        "RF baseline",
    )


def evidence(data: Evidence) -> dict[str, Any]:
    items = []
    for key, reqs in LINKS.items():
        artifacts = [SOURCES[key]]
        if key == "wet":
            artifacts += [SOURCES["wet"].replace(".json", ext) for ext in [".csv", ".png"]]
        if key == "mapdl":
            artifacts += [
                SOURCES[key].replace("mapdl_fea_summary.json", name)
                for name in (
                    "glasses_von_mises.png",
                    "pod_mount_120kmh_stress.png",
                    "mapdl_fit_metrics.csv",
                    "mapdl_mount_metrics.csv",
                    "mapdl_assembly_fos.csv",
                    "pod_mount_120kmh_fos.png",
                )
            ]
        if key == "fluent":
            artifacts += [str(Path(SOURCES[key]).parent / name).replace("\\", "/") for name in (
                "fluent_residuals.csv", "fluent_skin_faces.json", "fluent_skin_temp_contour.png")]
        if key == "spaceclaim":
            artifacts += [str(Path(SOURCES[key]).parent / f"spaceclaim_{part}{suffix}").replace("\\", "/")
                          for part in ("glasses", "pod") for suffix in (
                              ".step", "_front.png", "_top.png", "_right.png")]
        if key == "carla":
            artifacts.append(SOURCES["rerun"])
        if key == "matlab":
            artifacts.append("docs/RUN_9A_LAPTOP_SOLVERS.md")
        items.append(
            dict(
                id="R9-" + key.upper(),
                requirements=reqs.split(),
                status=BLOCKED.get(key, PASS),
                requirements_status=data[key].get("requirements_status", "VIRTUAL_SCOPE_ONLY"),
                artifacts=artifacts,
                test="tests/test_cross_solver_correlation.py::test_signed_virtual_snapshot",
                physical=OPEN,
            )
        )
    release = {name: release_decision(name, data[name]) for name in REPORTS}
    return dict(
        report="docs/" + DOC,
        release="BLOCKED" if any(d["status"] != "PASS" for d in release.values()) else "PASS",
        release_tests="validation/virtual_lab/test_release_acceptance.py",
        release_command="python -m validation.virtual_lab.solver_acceptance",
        release_tests_scope="Regression checks validate evidence and blocked decisions; CLI gates release",
        release_decisions=release,
        physical_gates=dict.fromkeys(PHYSICAL, OPEN),
        entries=items,
    )


def report(d: Evidence) -> str:
    n = d["ngspice"]["native"]
    model = d["ngspice"]["analytical"]["d2_watchdog_blanking"]["optical"] * 1000
    fw = n["t_blank_ms"] - n["delta_firmware_ms"]
    z = d["zephyr"]["checks"]
    w = d["wet"]
    base = w["dry_max"]["control"]
    tuned = w["dry_max"]["matched"]
    losses = w["max_loss_db"]
    selection = w["selection"]
    matlab = d["matlab"]
    lo, hi = bounds(d["carla"])
    lo2, hi2 = bounds(d["rerun"])
    m = d["mapdl"]
    g = m["glasses"]
    cfd = d["fluent"]
    cad = d["spaceclaim"]
    cg, cp = cad["products"]["glasses"], cad["products"]["pod"]
    mount = m["mount"]
    peak = max(x["peak_vm_pa"] for x in mount["cases"]) / 1e6
    frame = d["openscad"]["glasses"]
    pod = d["openscad"]["pod"]
    config = yaml.safe_load(
        (ROOT / "mechanical/ansys/thermal_cfd/thermal_boundary_conditions.yaml").read_text("utf8")
    )
    floor = config["literature"]["low_temp_burn_floor_c"]
    thermal = {
        x["power_w"]: x["upper_c_including_uncertainty"]
        for x in d["fluent"]["analytical_screen_only"]
    }
    require(
        all(
            math.isclose(38 + p * 4.8 + config["uncertainty_c"], t, abs_tol=1e-6)
            for p, t in thermal.items()
        )
        and thermal[0.5625] <= 41 < thermal[0.65],
        "thermal screen",
    )
    require(0 < model < 15 and 0 < fw < 15 and 0 < floor - thermal[0.5625], "reference bounds")
    films = "\n".join(
        f"| {k} | {v:.3f} | {losses['matched'][k]:.3f} | {v - losses['matched'][k]:+.3f} |"
        for k, v in losses["control"].items()
    )
    links = "\n".join(
        f"| [{entry['id']}](../{entry['artifacts'][0]}) | {entry['status']} | {entry['requirements_status']} |"
        for entry in evidence(d)["entries"]
    )
    return f"""# Run 9 combined virtual digital-twin sign-off

**Virtual comparison complete. Product release is blocked.** The recorded laptop evidence is now correlated with the ten converged college Fluent cases, revised nonlinear MAPDL retention screening and native SpaceClaim CAD. SpaceClaim replaces Fusion 360 in active validation; historical Fusion evidence is retained separately. Regression checks validate the evidence and its limits. The strict release command still exits blocked for the four scopes below. This report does not grant road-use clearance, regulatory approval or physical qualification.

## Cross-solver results

| Subsystem | Reference | Laptop | College or outstanding check |
| --- | --- | --- | --- |
| D2 blanking, <15 ms | Analytical {model:.3f} ms, C model {fw:.1f} ms | ngspice 47 current tail {n["t_blank_ms"]:.3f} ms, Zephyr 4.5.1 native_sim gate {z["gate_us"] / 1000:g} ms and modeled extinction {z["modeled_extinction_us"] / 1000:g} ms | Photodiode extinction and independent hardware fault injection remain open |
| Radar window, 77–81 GHz | MATLAB R2025a pre-window average {matlab["radar"]["avg_dbm"]:.2f} dBm, project cap 50 dBm | openEMS {w["version"]}, original 1.10 mm ASA, {w["gap_mm"]:.2f} mm gap. Worst dry S11 {base["s11_db"]:.3f} dB, round-trip {base["two_way_db"]:.3f} dB, effective average {base["eirp_dbm"]:.3f} dBm | HFSS `{d["hfss"]["status"]}`. No antenna pattern or native S-parameters |
| Skin contact at 38 °C | Analytical screen {thermal[0.5625]:.2f} °C at 0.5625 W, {thermal[0.65]:.2f} °C at 0.65 W; 0.30 °C uncertainty | ngspice thermal transitions {", ".join(f"{t:.2f}" for t in n["trips_c"])} °C | {cfd["software_version"]} `{cfd["status"]}`. Explicit-pad surrogate: worst upper **{cfd["T_skin_max_c"]:.5f} °C**, margin **{cfd["margin_below_43_c"]:.5f} °C**, ten cases at 0.05/0.5 m/s. Matched-power native upper {cfd["run8_correlation"]["native_upper_c"]:.5f} °C; complete product qualification remains `OPEN_MODEL_SCOPE` |
| Mass and balance | Glasses {frame["analytical"]["mass_g"]:.2f} g, {frame["analytical"]["rear_fraction"]:.2%} rear. Pod {pod["analytical"]["mass_g"]:.2f} g | OpenSCAD 2026.11-RC1 mesh plus payload {frame["mesh_plus_payload_g"]:.3f} g and {pod["mesh_plus_payload_g"]:.3f} g | {cad["software_version"]} `{cad["status"]}`. Revised glasses **{cg["total_mass_g"]:.5f} g**, **{cg["rear_fraction"]:.4%} rear**; pod **{cp["total_mass_g"]:.4f} g**, 115 × 68 × 42 mm. `PASS_MASS_BALANCE_ENVELOPE`; gasket, clearances and handling qualification remain open |
| Frame and retention | 120 km/h equivalent, required assembly FoS ≥2.0 | Exact executed macro retained with raw and LF-normalized source hashes | MAPDL {m["software_version"]} `NATIVE_SOLVER_PASS`: both independent paths, five materials each, governing FoS **{mount["factor_of_safety_min"]:.6f}**. Elastic ideal-bonded surrogate; full-glasses yield/modal and permanent-set acceptance remain `OPEN_MODEL_SCOPE` |
| D6, perception and HUD | MATLAB synthetic yaw error {matlab["fusion"]["yaw_error_deg"]:.6f}°. The planning reference was 0.0241° | CARLA {d["carla"]["server"]} host first warnings {lo:.2f}–{hi:.2f} ms across three scenarios and 108 driving frames. Rerun {lo2:.2f}–{hi2:.2f} ms. Both show 4 Hz and zero foveal pixels | Zephyr received {z["bytes"]} bytes and reported {z["foveal_pixels"]} central pixels. Host timing and a rigid brow proxy cannot qualify human response or light output |
| PCB and rails | Protected input ceiling 40 V | ngspice peak {n["V_clamp_peak_V"]:.3f} V. KiCad {d["kicad"]["version"]} found zero ERC/DRC violations or unconnected items on both templates | Component tolerances, physical boards and EMC remain open |

## Wet window experiment

The minimum worst-case loss at 0.20 mm among {selection["eligible"]} dry-qualified candidates came from **{selection["wall_mm"]:.2f} mm ASA with a {selection["liner_mm"]:.2f} mm PTFE inner matching sheet**. The air clearance stays at {w["gap_mm"]:.2f} mm to the first surface. Both faces are planar. The 2.15 mm dielectric stack needs a separate packaging, seal and mass review before CAD adoption.

The analytical ranking checks independent ±0.05 mm thickness corners. Worst matched corner loss was {selection["worst_corner_db"]:.3f} dB against {selection["bare_worst_corner_db"]:.3f} dB for the best bare wall ({selection["bare_best_wall_mm"]:.2f} mm). Native verification covers nominal geometries. The table reports maximum two-way insertion loss in dB at 81 frequencies, spaced 50 MHz. Positive differences mean reduced loss.

| Film (mm) | Original | Matched | Original minus matched |
| ---: | ---: | ---: | ---: |
{films}

The 0.20 mm film improved by at least {w["min_improvement_db"]:.3f} dB at every frequency. Dry performance has less headroom. Worst S11 was {tuned["s11_db"]:.3f} dB (limit −10), loss {tuned["two_way_db"]:.3f} dB (limit 1.5), effective average EIRP {tuned["eirp_dbm"]:.3f} dBm (cap 50). EIRP adds one-way S21 to the rounded MATLAB reference. Peak and installed radiation remain unverified.

Both designs use the same uniform water, material conductivity fixed at 79 GHz and normal-incidence TEM fixture. The inner sheet assumes relative permittivity 2.1, loss tangent 0.001 and perfect contact. All 30 native solves (two grids, each with one empty guide and 14 window/film combinations) reached the −100 dB energy stop in the recorded run. No reduction in water thickness is credited. The 12.5 and 6.25 µm meshes differed by at most {w["max_mesh_difference_db"]:.4f} dB. The largest fine-mesh difference from the transfer matrix was {w["max_analytic_difference_db"]:.4f} dB.

**Wet operation remains unqualified.** Preserve blockage detection and inhibition. Measure material dispersion, adhesive thickness and voids, wetting, drainage, incidence angle and installed antenna loading. The dry baseline remains unchanged pending these checks. See the [plot](../mechanical/ansys/rf_hfss_openems/outputs/openems_wet.png) and [per-frequency results](../mechanical/ansys/rf_hfss_openems/outputs/openems_wet.csv).

## Four open release checks

| Check | Result | Evidence needed |
| --- | --- | --- |
| Fluent | BLOCKED · OPEN_MODEL_SCOPE | Complete manufactured geometry and unqualified thermal physics, airflow and grid independence |
| HFSS | FAIL · BLOCKED_SOLVER_UNAVAILABLE | Installed solver, antenna and feed geometry, verified materials and native dry and wet sweep |
| SpaceClaim | BLOCKED · PASS_MASS_BALANCE_ENVELOPE | Gasket compression, sealing, payload and D5 clearances, handling strength and physical mass qualification |
| MAPDL | FAIL · OPEN_MODEL_SCOPE | Complete frame, mating joint, fasteners, tether, contact and nonlinear material data for yield, permanent set and safety factor |

The [TR90 beam](../mechanical/ansys/structural_fea/outputs/glasses_von_mises.png) reached {g["tr90_peak_von_mises_pa"] / 1e6:.3f} MPa with maximum clamp force {g["max_clamp_force_n_per_temple"]:.3f} N per temple. The older [isolated lugs](../mechanical/ansys/structural_fea/outputs/pod_mount_120kmh_stress.png) reached {peak:.3f} MPa in the equivalent drop case. Those six coupon cases remain separate from the ten revised assembly results. The revised steel strap/load spreader passes its stated aero/vibration screening; drop, joint failure, slack, plasticity and permanent-set qualification remain open.

**PHYSICAL_GATE_OPEN** applies to hardware, thermal, EMC, RF chamber, optics, human factors, G1–G5, BIS CRS and WPC ETA. IP-011 and Architecture C decisions D1–D6 remain in force.

## Evidence index

| ID and source | Solver disposition | Requirement scope |
| --- | --- | --- |
{links}

The [Run 9A report](RUN_9A_LAPTOP_SOLVERS.md) records the MATLAB batch execution. Its numeric summary retains the original synthetic SIL classification. The [register](evidence_register_v2.json) keeps this virtual evidence separate from the Run 8 source locks.

## Reproduction

The first command regenerates this comparison and its traceability annotations without rerunning or modifying openEMS. The ordinary suite checks evidence consistency and fail-closed release policy. The final command is the product release gate: it reports `BLOCKED` and exits **1** while qualification is open. Green pytest is not product approval.

~~~powershell
python -m validation.virtual_lab.cross_solver_correlation
python -m pytest
python -m validation.virtual_lab.solver_acceptance --check-evidence
python -m validation.virtual_lab.solver_acceptance
~~~
"""


def build(data: Evidence) -> dict[Path, str]:
    validate(data)
    summary = report(data)
    docs = ROOT / "docs"
    register = docs / "evidence_register_v2.json"
    index = json.loads(register.read_text("utf8"))
    run = evidence(data)
    index["run9_virtual"] = run
    matrix = docs / "RTM_V2.csv"
    rows = list(csv.DictReader(matrix.read_text("utf8").splitlines()))
    ids = {r["req_id"] for r in rows}
    for item in run["entries"]:
        require(
            set(item["requirements"]) <= ids
            and all((ROOT / p).is_file() for p in item["artifacts"]),
            "unresolved links",
        )
    for row in rows:
        selected = [i for i in run["entries"] if row["req_id"] in i["requirements"]]
        if not selected:
            continue
        for column in ("verification_method", "evidence_type", "status"):
            row[column] = row[column].split(" / Run 9 · ")[0]
        row["verification_method"] += (
            " / Run 9 · "
            + " ".join(f"[{i['id']}](evidence_register_v2.json)" for i in selected)
            + f" [Comparison]({DOC})"
        )
        row["evidence_type"] += " / Run 9 · " + " | ".join(
            f"{i['id']} {i['status']}" + (
                f" ({i['requirements_status']})" if i["requirements_status"] != "VIRTUAL_SCOPE_ONLY" else "")
            for i in selected
        )
        row["status"] += " / Run 9 · PHYSICAL_GATE_OPEN including BIS CRS and WPC ETA"
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return {
        docs / DOC: summary,
        register: json.dumps(index, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        matrix: stream.getvalue(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    for path, content in build(load()).items():
        if check:
            require(path.read_text("utf8") == content, f"Out of date {path}")
        else:
            path.write_text(content, "utf8", newline="\n")
        print(path.name)
