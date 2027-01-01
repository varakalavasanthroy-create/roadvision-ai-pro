"""Publish R4 screening evidence and keep the R3 archive available."""

import csv
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import OUT, ROOT, sha, write
from mechanical.ansys.run10e.r3_report import gate, number, read

BUILD = ROOT / "build/run10e"
CAD = ROOT / "mechanical/cad/spaceclaim/outputs"
DOC = ROOT / "docs/RUN_10E_COLLEGE_WORKBENCH_VERIFICATION.md"
LINK = "../mechanical/ansys/run10e/outputs/"
MARKER = "<!-- end-native-run10e-r4 -->"


def run() -> None:
    ledger: dict[str, str] = {}

    def record(path: Path, expected: str | None = None) -> None:
        key = path.relative_to(ROOT).as_posix()
        digest = ledger.get(key) or sha(path)
        if expected is not None and digest != expected:
            raise ValueError(f"SHA-256 mismatch for {key}")
        ledger[key] = digest

    def evidence(path: Path, name: str) -> tuple[dict[str, Any], str]:
        raw = path.read_bytes()
        data: dict[str, Any] = json.loads(raw)
        record(path)
        destination = OUT / f"r4_{name}.sha256.json"
        write(destination, data)
        record(destination)
        return data, f"[{name}]({LINK}{destination.name})"

    base = subprocess.check_output(["git", "merge-base", "HEAD", "origin/main"], cwd=ROOT, text=True).strip()
    lines = ["# Run 10E-R4 college ANSYS Workbench verification", "",
             f"Draft PR #47 includes `origin/main` `{base[:7]}`. Architecture C, D1–D6 and IP-011 remain in force. "
             "HFSS is `BLOCKED_SOLVER_UNAVAILABLE` and all physical gates are `PHYSICAL_GATE_OPEN`.", "",
             "## SpaceClaim and D5 structural screening", ""]
    def publish_cad(cad_path: Path, name: str, step_name: str) -> tuple[dict[str, Any], str, str | None]:
        cad = read(cad_path)
        work = ROOT / cad["native_work_local_only"]
        for filename, checksum in cad["input_sha256"].items():
            record(work / filename, checksum)
        record(work / "native-result.json", cad["native_result_sha256"])
        record(work / "launch.log", cad["transcript_sha256"])
        for filename, checksum in cad["local_native_exports_sha256"].items():
            record(work / filename, checksum)
        _, cad_link = evidence(cad_path, name)
        if cad["status"] != "NATIVE_SOLVER_PASS" or cad["requirements_status"] != "PASS":
            return cad, cad_link, None
        source = cad_path.parent / "run10e_pod.step"
        digest = cad["artifacts_sha256"][source.name]
        record(source, digest)
        if source.stat().st_size >= 10_000_000:
            raise ValueError("R4 STEP exceeds the compact artifact limit")
        dest = CAD / step_name
        shutil.copyfile(source, dest)
        record(dest, digest)
        return cad, cad_link, f"[STEP](../mechanical/cad/spaceclaim/outputs/{dest.name})"

    cad_path = BUILD / "r4_cad_01/verified-exports/run10e_cad_report.json"
    cad, cad_link, step_link = publish_cad(cad_path, "cad", "run10e_r4_pod_d5_candidate.step")
    if step_link:
        pod = cad["products"]["pod"]
        envelope = " × ".join(f"{size:.3f}" for size in pod["bounding_box_mm"])
        lines += [f"Native SpaceClaim {cad['software_version'].removeprefix('ANSYS SpaceClaim ')} verified the pod at "
                  f"**{pod['conservative_total_mass_g']:.3f} g** and **{envelope} mm**. The previously measured D5 stress peak at "
                  "(36.000, 49.732, 4.000) mm was 198.312 MPa in element 149735 / node 269709. "
                  "The R4 shoulder adds 1.5 mm of local section depth, a 2.75 mm hotspot round and 0.5 mm entry blends. "
                  "The nominal bearing and top face datums are retained. A mating fit check is open.", "",
                  f"{cad_link} · {step_link}", ""]
    else:
        lines += [f"The R4 CAD gate returned `{cad['requirements_status']}`. {cad_link}", ""]

    import_attempt = BUILD / "r4_struct_pod_01/medium/mesh/result.json"
    if import_attempt.exists():
        _, rejected = evidence(import_attempt, "parasolid_import")
        lines += [f"The Parasolid import lost a named CAD body required for bonding. The verified study uses the native SpaceClaim document. {rejected}", ""]
    for level in ("medium", "fine"):
        hotspot_path = BUILD / f"r4_pod_key_{level}_hotspot.json"
        if not hotspot_path.exists():
            continue
        name = "keyway_hotspot" if level == "medium" else "keyway_fine_hotspot"
        hotspot, link = evidence(hotspot_path, name)
        work = ROOT / hotspot["work_local_only"]
        record(ROOT / hotspot["source_result"], hotspot["source_result_sha256"])
        record(work / "localize.out", hotspot["native"]["transcript_sha256"])
        record(work / "hotspots.csv", hotspot["extraction_csv_sha256"])
        peak = hotspot["top_five"][0]
        location = ", ".join(f"{x:.3f}" for x in peak["xyz_mm"])
        lines += [f"In the first R4 {level} model, the D5 `{hotspot['case']}` peak was at ({location}) mm. "
                  f"Element {peak['element']} / node {peak['node']} recorded {peak['element_max_pa']/1e6:.3f} MPa. {link}", ""]
    mouth_path = BUILD / "r4_cad_mouth_01/verified-exports/run10e_cad_report.json"
    if mouth_path.exists():
        mouth, link, step_link = publish_cad(mouth_path, "keyway_mouth_cad", "run10e_r4_pod_d5_mouth_candidate.step")
        if step_link:
            lines += [f"The second R4 revision rounds both convex keyway-mouth edges to 2.75 mm. SpaceClaim verified "
                      f"geometry and envelope at {mouth['products']['pod']['conservative_total_mass_g']:.3f} g. {link} · {step_link}", ""]
        else:
            lines += [f"The keyway-mouth revision returned `{mouth['requirements_status']}`. {link}", ""]
    case_rows: list[list[Any]] = []
    skip_path = BUILD / "r4_mouth_screen_stop.json"
    for filename, label in (("r4_pod_mapdl_result_02.json", "pod_mapdl"), ("r4_pod_mapdl_mouth_result.json", "keyway_mouth_mapdl")):
        structural = BUILD / filename
        if not structural.exists():
            continue
        data, link = evidence(structural, label)
        for density, mesh in data["densities"].items():
            solution = ROOT / mesh["work_local_only"]
            record(solution / "r3screen.out", mesh["native"]["transcript_sha256"])
            record(solution / "r3screen.rst", mesh["result_sha256"])
            for case, entry in mesh["cases"].items():
                record(solution / f"{case}.csv", entry["csv_sha256"])
                key_fos = entry["material_fos"]["D5_KEYED_QUICK_RELEASE"]
                case_rows.append([label, density, case, key_fos, 240e6 / key_fos, entry["candidate_fos"], entry["csv_sha256"]])
        status = "FAILED_MEDIUM_FOS" if label == "keyway_mouth_mapdl" and skip_path.exists() else data["status"]
        lines += [f"Native MAPDL status `{status}`. {link}", "",
                  "| Mesh | Elements | Minimum D5 FoS | Minimum whole-pod FoS |", "|---|---:|---:|---:|"]
        for level, mesh in data["densities"].items():
            cases = mesh["cases"].values()
            minimum = min(case["material_fos"]["D5_KEYED_QUICK_RELEASE"] for case in cases)
            lines.append(f"| {level} | {mesh['elements']} | {number(minimum)} | {number(min(c['candidate_fos'] for c in cases))} |")
        if "d5_case_refinement_delta_pct" in data:
            max_delta = max(data["d5_case_refinement_delta_pct"].values())
            lines += ["", f"D5 FoS ≥2 comparison **{gate(data['d5_fos_pass'])}**. "
                      f"Peak refinement change was {number(data['d5_peak_refinement_delta_pct'])}% and the maximum change "
                      f"across paired load cases was {number(max_delta)}%. The <5% peak comparison **{gate(data['mesh_independence_pass'])}**."]
        lines += [""]
    if skip_path.exists():
        skip, link = evidence(skip_path, "keyway_mouth_stop")
        lines += [f"The keyway-mouth variant screened at FoS {number(skip['medium_min_d5_fos'])} on the medium mesh. "
                  f"The medium result fails the required two-mesh comparison, so the fine case remains unrun. {link}", ""]
    if case_rows:
        table = OUT / "r4_mapdl_key_cases.csv"
        with table.open("w", encoding="utf-8", newline="") as output:
            writer = csv.writer(output, lineterminator="\n")
            writer.writerow(["study", "density", "case", "d5_fos", "d5_peak_pa", "whole_pod_fos", "native_csv_sha256"])
            writer.writerows(case_rows)
        record(table)
        lines += [f"[All R4 D5 load cases]({LINK}{table.name})", ""]
    lines += ["The R3 nose-pad minimum is 2.56 and clears the local 2.5 comparison. Whole-assembly structural "
              "acceptance remains `OPEN_MODEL_SCOPE / BLOCKED_MISSING_INPUT`.", ""]

    lines += ["## Native Fluent 26.1.0", "",
              "| Run | Iteration | Continuity | Energy residual | Energy imbalance % | Skin proxy upper °C | Status |",
              "|---|---:|---:|---:|---:|---:|---|"]
    notes: list[str] = []
    studies = [("glasses_40_contact", BUILD / "r4_glasses_40_contact_result.json")]
    studies += [("pod_s2s_setup_attempt", BUILD / "r4_pod_s2s_result.json"),
                ("pod_s2s", BUILD / "r4_pod_s2s_retry_result.json"),
                ("pod_continuation", BUILD / "r4_pod_continuation_result.json")]
    for name, report in studies:
        if not report.exists():
            continue
        data, link = evidence(report, name)
        work = ROOT / data["work_local_only"]
        for filename, checksum in data.get("artifacts_sha256", {}).items():
            record(work / filename, checksum)
        for filename, checksum in data.get("source_sha256", {}).items():
            record(ROOT / filename, checksum)
        if "contact_readback_log_local_only" in data:
            record(ROOT / data["contact_readback_log_local_only"], data["contact_readback_log_sha256"])
        sample = (data.get("samples") or data.get("monitor_samples") or [{}])[-1]
        residuals = data.get("last_residuals", sample)
        energy = sample.get("net_energy_imbalance_pct", data.get("energy_imbalance_pct"))
        lines.append(f"| {link} | {sample.get('iteration', 'OPEN')} | {number(residuals.get('continuity'))} | "
                     f"{number(residuals.get('energy'))} | {number(energy)} | "
                     f"{number(data.get('contact_proxy_upper_c'))} | `{data['status']}` |")
        if "contact_proxy_limit_comparison_pass" in data:
            notes += ["", f"The 40 °C contact proxy ≤43 °C comparison **{gate(data['contact_proxy_limit_comparison_pass'])}**. "
                      "The field readback covers the two pad undersides and rear temples. Skin coupling and physical qualification remain open."]
        if sample.get("component_envelope_c"):
            notes += ["", "Pod envelope maxima were " + ", ".join(f"`{part}` {temp:.2f} °C" for part, temp in
                       sample["component_envelope_c"].items()) + ". The 85 °C Hailo and 105 °C i.MX8MP comparisons apply to envelope "
                       "screening values. Junction calibration, ICM-42688-P and RPi5 coverage remain open."]
        if numerics := data.get("numerics"):
            time_scales = numerics.get("automatic_pseudo_time_readback", {})
            relax = numerics.get("energy_under_relaxation", {})
            notes += ["", f"`{name}` read back {numerics['pressure_velocity']} coupling, {numerics['pressure']} pressure, "
                      f"fluid and solid time-scale factors of {time_scales.get('time_step_size_scale_factor', 'OPEN')} and "
                      f"{time_scales.get('time_solid_scale_factor', 'OPEN')}, and energy relaxation {relax.get('value', 'OPEN')}. "
                      "[Fluent 2026 R1 energy controls](https://ansyshelp.ansys.com/public/Views/Secured/corp/v261/en/flu_ug/flu_ug_sec_hxfer.html)"]
        if data.get("blocker"):
            notes += ["", f"`{name}`. {' '.join(data['blocker'].split())}"]
    setup_path = BUILD / "r4_pod_s2s_setup_snapshot.json"
    if setup_path.exists():
        setup, link = evidence(setup_path, "pod_s2s_setup")
        for filename, checksum in setup["source_snapshots_sha256"].items():
            record(ROOT / setup["snapshot_directory_local_only"] / filename, checksum)
        controls = setup["numerics"]
        scales = controls["automatic_pseudo_time_readback"]
        notes += ["", f"The pod retry read back fluid/solid pseudo scales {scales['time_step_size_scale_factor']} / "
                  f"{scales['time_solid_scale_factor']} and the temperature relaxation factor "
                  f"{controls['energy_under_relaxation']['value']}. Fluent started S2S ray tracing with "
                  f"{setup['surface_clusters']:,} native surface clusters. {link}"]
    view_factors = BUILD / "r4_s2s_view_factor_readback.json"
    if view_factors.exists():
        data, link = evidence(view_factors, "pod_s2s_view_factor_readback")
        record(ROOT / data["view_factor_file_local_only"], data["view_factor_file_sha256"])
        record(ROOT / data["transcript_snapshot_local_only"], data["transcript_snapshot_sha256"])
        notes += ["", f"The native transcript verified that Fluent computed and read the S2S view factors. {link}"]
    if not (BUILD / "r4_pod_s2s_retry_result.json").exists():
        notes += ["", "The R4 pod S2S continuation is pending a terminal native report. Pod convergence and junction checks remain open."]
    lines += [*notes, "", "The 25 °C glasses contact result of 25.95 °C and the R3 shared-topology meshes remain the prior verified screens. "
              "The R4 glasses comparison uses the 43 °C project screening limit. Product safety qualification requires the physical touch-temperature test. "
              "[IEC 62368-1](https://webstore.iec.ch/en/publication/69308) · "
              "[TI AWR2944 datasheet](https://www.ti.com/lit/ds/symlink/awr2944.pdf) · "
              "[Fluent S2S mesh limitations](https://ansyshelp.ansys.com/public/Views/Secured/corp/v242/en/flu_ug/flu_ug_sec_radiation.html)", ""]

    verification = OUT / "r4_verification.json"
    if verification.exists():
        record(verification)
        checks = read(verification)["checks"]
        for check in checks.values():
            record(ROOT / check["log_local_only"], check["sha256"])
        counts = checks["pytest"]["counts"]
        lines += ["## Repository verification", "", f"Pytest returned {counts['passed']} passed, {counts['failed']} failed, "
                  f"{counts['skipped']} skipped and {counts['errors']} errors.", "", "| Check | Exit code |", "|---|---:|"]
        lines.extend(f"| {name} | {check['exit_code']} |" for name, check in checks.items())
    scoreboard = BUILD / "r4-virtual-post52/scoreboard.json"
    if not scoreboard.exists():
        scoreboard = BUILD / "r4-virtual/scoreboard.json"
    if scoreboard.exists():
        data, link = evidence(scoreboard, "virtual")
        count = sum(row["passed"] for row in data.get("gates", {}).values())
        lines += ["", f"Standalone virtual suite **{gate(data['passed'])}**, {count}/5 stages. {link}"]

    write(OUT / "r4_artifacts.sha256.json", dict(sorted(ledger.items())))
    prior = DOC.read_text(encoding="utf-8")
    if MARKER in prior:
        prior = prior.split(MARKER, 1)[1].lstrip("\n")
    lines += ["", f"[R4 artifact SHA-256 ledger]({LINK}r4_artifacts.sha256.json)", "", MARKER, "", prior]
    DOC.write_text("\n".join(lines), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    run()
