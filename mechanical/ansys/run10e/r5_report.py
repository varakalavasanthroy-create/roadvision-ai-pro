"""Publish completed R5 screens and link the preserved S2S and glasses results."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import OUT, ROOT, sha, write
from mechanical.ansys.run10e.r3_report import gate, number

BUILD = ROOT / "build/run10e"
DOC = ROOT / "docs/RUN_10E_COLLEGE_WORKBENCH_VERIFICATION.md"
LINK = "../mechanical/ansys/run10e/outputs/"
MARKER = "<!-- end-native-run10e-r5 -->"


def read(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_bytes())
    return data


def run() -> None:
    ledger: dict[str, str] = {}

    def record(path: Path, expected: str | None = None) -> None:
        relative = path.relative_to(ROOT).as_posix()
        digest = ledger.get(relative) or sha(path)
        if expected is not None and expected != digest:
            raise ValueError(f"SHA-256 changed for {relative}")
        ledger[relative] = digest

    def publish(path: Path, name: str) -> dict[str, Any]:
        data = read(path)
        record(path)
        destination = OUT / f"r5_{name}.sha256.json"
        write(destination, data)
        record(destination)
        return data

    pod_path = OUT / "r4_pod_s2s.sha256.json"
    pod = read(pod_path)
    structure_path = BUILD / "r5_pod_result.json"
    structure = read(structure_path)
    if (not pod.get("artifacts_sha256") or not pod.get("samples")
            or structure["status"] not in {"NATIVE_SCREEN_COMPLETED", "NATIVE_SCREEN_FAILED"}):
        raise ValueError("Both pod S2S and R5 MAPDL must have reached a terminal state before publication")
    base = subprocess.check_output(["git", "merge-base", "HEAD", "origin/main"], cwd=ROOT, text=True).strip()
    lines = ["# Run 10E-R5 college ANSYS Workbench verification", "",
             f"Draft PR #47 includes `origin/main` `{base[:7]}`. Architecture C, D1–D6 and IP-011 apply. "
             "HFSS remains `BLOCKED_SOLVER_UNAVAILABLE`. All physical gates remain `PHYSICAL_GATE_OPEN`.", "",
             "## D5 insert and housing bearing seat", ""]
    cad_path = BUILD / "r5_cad_01/verified-exports/run10e_cad_report.json"
    cad = publish(cad_path, "cad")
    work = ROOT / cad["native_work_local_only"]
    for name, digest in {**cad["input_sha256"], **cad["local_native_exports_sha256"]}.items():
        record(work / name, digest)
    record(work / "native-result.json", cad["native_result_sha256"])
    record(work / "launch.log", cad["transcript_sha256"])
    if cad["status"] != "NATIVE_SOLVER_PASS" or cad["requirements_status"] != "PASS":
        raise ValueError("The compact R5 STEP requires a verified CAD report")
    source = cad_path.parent / "run10e_pod.step"
    if source.stat().st_size >= 10_000_000:
        raise ValueError("R5 STEP exceeds the compact file limit")
    expected = cad["artifacts_sha256"][source.name]
    record(source, expected)
    step = ROOT / "mechanical/cad/spaceclaim/outputs/run10e_r5_pod_d5_metal_key.step"
    shutil.copyfile(source, step)
    record(step, expected)
    geometry = cad["products"]["pod"]
    box = " × ".join(f"{length:.3f}" for length in geometry["bounding_box_mm"])
    lines += [f"{cad['software_version']} verified **{geometry['conservative_total_mass_g']:.3f} g** and **{box} mm**. "
              "The insert uses Al 6061-T6 at 68.9 GPa, ν 0.33, 2,700 kg/m³ and a specified 276 MPa yield for this screen. "
              "The R4 CAD and MAPDL model already represented an aluminum key with a 240 MPa screening yield. "
              "The R5 housing includes four integral polymer bearing collars and the key retains the 2.75 mm keyway relief. "
              "Stock yield after molding, insert bonding and the physical mating fit remain unqualified. "
              "[SpaceClaim report](../mechanical/ansys/run10e/outputs/r5_cad.sha256.json) · "
              f"[R5 STEP](../mechanical/cad/spaceclaim/outputs/{step.name}) · "
              "[6061 stock reference](https://www.hydro.com/globalassets/01-products--services/extruded-profiles/americas/ena-resources/alloy-data-sheets/hydro_2019_data_sheet_6061.pdf#page=2)", "",
              "The fixture uses full native bearing-face node sets, distributed RBE3 pilots and remote elastic pads. "
              "The insert-to-housing flange uses a finite penalty bond across its mating plane. The static-equivalent loads retain "
              "gravity, the inherited 120 km/h drag envelope and the six signed 30 g directions. "
              "[MAPDL RBE3](https://ansyshelp.ansys.com/public/views/secured/corp/v251/en/ans_cmd/Hlp_C_RBE3.html)", ""]
    publish(structure_path, "pod_mapdl")
    lines += [f"Native MAPDL status `{structure['status']}`. [Per-case MAPDL results]({LINK}r5_pod_mapdl.sha256.json)", ""]
    if structure.get("blocker"):
        lines += [structure["blocker"], ""]
    lines += ["| MAPDL mesh | Solids | Nodes | Native release | Errors | Warnings |",
              "|---|---:|---:|---|---:|---:|"]
    contact_warnings = []
    for level, mesh in structure["densities"].items():
        solution = ROOT / mesh["work_local_only"]
        native = mesh["native"]
        lines.append(f"| {level} | {mesh['elements']} | {mesh['nodes']} | {native['software_version']} | "
                     f"{native['error_count']} | {native['warning_count']} |")
        record(solution / "r5screen.mac", native["input_sha256"])
        record(solution / "r5screen.out", mesh["native"]["transcript_sha256"])
        record(solution / "r5screen.rst", mesh["result_sha256"])
        record(solution / "r5screen.err")
        diagnostics = (solution / "r5screen.err").read_text(errors="replace")
        if "contact pairs" in diagnostics or "internal MPCs" in diagnostics:
            contact_warnings.append(level)
        record(solution / "model-metadata.json")
        record(solution.parent / "mesh/result.json")
        record(solution.parent / "mesh/native-mesh.dat", mesh["mesh_sha256"])
        record(solution.parent / "mesh/body-map.json", mesh["body_map_sha256"])
        for case, values in mesh["cases"].items():
            record(solution / f"{case}.csv", values["body_csv_sha256"])
            record(solution / f"{case}_seat.csv", values["seat_csv_sha256"])
    if contact_warnings:
        lines += ["", f"Native contact overlap or constraint warnings were recorded on the {', '.join(contact_warnings)} mesh level(s). "
                  "See the solver logs in the SHA-256 index."]
    lines += ["", "The table compares the worst stress over the six signed load cases on each mesh. "
              "Forces and allowable stresses are screening inputs.", "",
              "| Region | Medium FoS | Fine FoS | Medium peak MPa | Fine peak MPa | Peak change % | FoS / mesh |",
              "|---|---:|---:|---:|---:|---:|---|"]
    for region in ("key", "bearing_seat", "whole_housing"):
        fos = [min((item["candidate_fos"][region] for item in structure["densities"].get(level, {}).get("cases", {}).values()),
                   default=None) for level in ("medium", "fine")]
        peaks = [max((item["peak_pa"][region]/1e6 for item in structure["densities"].get(level, {}).get("cases", {}).values()),
                     default=None) for level in ("medium", "fine")]
        criteria = structure.get("criteria", {}).get(region, {})
        cells = " | ".join(number(item) for item in [*fos, *peaks, structure.get("peak_refinement_change_pct", {}).get(region)])
        lines.append(f"| {region} | {cells} | {gate(criteria.get('both_fos_ge_2'))} / {gate(criteria.get('peak_delta_lt_5_pct'))} |")
    lines += ["", "Full structural release remains `OPEN_MODEL_SCOPE / BLOCKED_MISSING_INPUT`. "
              "Plasticity, production contact properties, physical retention, the 1–2 kHz vibration input and BGA fatigue remain open.",
              "", "## Preserved native thermal results", ""]
    record(pod_path)
    pod_work = ROOT / pod["work_local_only"]
    for name, digest in pod["artifacts_sha256"].items():
        record(pod_work / name, digest)
    latest = pod["samples"][-1]
    lines += [f"Fluent 26.1.0 completed {pod['new_iterations']} S2S continuation iterations on the R4 thermal model. "
              f"Energy imbalance was **{latest['net_energy_imbalance_pct']:.3f}%** and energy residual was {latest['energy']:.3g}. "
              f"Continuity was {latest['continuity']:.4g} and mass imbalance was {latest['net_mass_imbalance_pct']:.5g}%. "
              f"The alternative stable mass-flux comparison **{gate(pod['mass_stable_over_100'])}**. "
              f"Maximum package monitor drift over the last 100 iterations was {pod['component_drift_c_over_100']:.3f} °C. "
              f"[Preserved S2S report]({LINK}{pod_path.name})", "",
              "| Pod package envelope | Native peak °C | Screening limit °C | Comparison |", "|---|---:|---:|---|"]
    for name, limit in pod["screening_temperature_limits_c"].items():
        value = latest["component_envelope_c"][name]
        lines.append(f"| `{name}` | {value:.3f} | {limit:.1f} | **{gate(value <= limit)}** |")
    lines += ["", "Pod thermal acceptance remains open. The package envelopes give screening values. Junction-to-case "
              "correlation, external housing surface qualification, ICM-42688-P/RPi5 coverage and R5 thermal equivalence remain open.", "",
              "The archived glasses screens were 25.95 °C at 25 °C ambient, 40.97 °C at 40 °C ambient with 0.189% energy imbalance, "
              "and FoS 2.56 for the reinforced nose pads. [25 °C Fluent](../mechanical/ansys/run10e/outputs/r3_glasses_25_fluent.sha256.json) · "
              "[40 °C Fluent](../mechanical/ansys/run10e/outputs/r4_glasses_40_contact.sha256.json) · "
              "[Nose-pad MAPDL](../mechanical/ansys/run10e/outputs/r3_glasses_mapdl.sha256.json)", ""]
    for name in ("r3_glasses_25_fluent", "r4_glasses_40_contact", "r3_glasses_mapdl"):
        record(OUT / f"{name}.sha256.json")

    analysis = BUILD / "r5_drive_analysis.json"
    if analysis.exists():
        drive = publish(analysis, "drive_analysis")
        lines += ["## Drive evidence analysis", "", drive["summary"], "", f"[Drive evidence summary]({LINK}r5_drive_analysis.sha256.json)", ""]
    verification = OUT / "r5_verification.json"
    if verification.exists():
        record(verification)
        checks = read(verification)["checks"]
        for check in checks.values():
            record(ROOT / check["log_local_only"], check["sha256"])
        counts = checks["pytest"]["counts"]
        lines += ["## Local verification", "", f"Pytest returned {counts['passed']} passed, {counts['failed']} failed, "
                  f"{counts['skipped']} skipped and {counts['errors']} errors. [Verification JSON]({LINK}{verification.name})", "",
                  "The hosted suite checks the committed MAPDL attestation and published hashes. Full workstation pytest "
                  "also verifies the original native solver files and their hashes.", "",
                  "| Check | Exit code |", "|---|---:|"]
        lines.extend(f"| {name} | {check['exit_code']} |" for name, check in checks.items())
        lines += ["", "Release tests with failed checks are " + ", ".join(f"`{name}`" for name in checks["pytest"]["failed_test_ids"]) + ".", ""]
    for run_dir, name, title in (("r5-virtual", "virtual", "Standalone virtual suite"),
                                 ("r5-virtual-retry", "virtual_retry", "Standalone virtual suite repeat"),
                                 ("r5-virtual-post55", "virtual_post55", "Standalone virtual suite after PR #55")):
        scoreboard = BUILD / run_dir / "scoreboard.json"
        if scoreboard.exists():
            virtual = publish(scoreboard, name)
            record(BUILD / f"{run_dir}.log")
            passed = sum(item["passed"] for item in virtual.get("gates", {}).values())
            loaded = virtual.get("loaded", {})
            lines += [f"{title} **{gate(virtual['passed'])}**, {passed}/5 numbered stages. "
                      f"Loaded timer-to-sink maximum {number(loaded.get('timer_to_sink_max_ms'))} ms. "
                      f"Watchdog expirations {number(loaded.get('watchdog_expirations'))}. "
                      f"[Scoreboard]({LINK}r5_{name}.sha256.json)", ""]
    write(OUT / "r5_artifacts.sha256.json", dict(sorted(ledger.items())))
    previous = DOC.read_text(encoding="utf-8")
    if MARKER in previous:
        previous = previous.split(MARKER, 1)[1].lstrip("\n")
    lines += [f"[R5 artifact SHA-256 index]({LINK}r5_artifacts.sha256.json)", "", MARKER, "", previous]
    DOC.write_text("\n".join(lines), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    run()
