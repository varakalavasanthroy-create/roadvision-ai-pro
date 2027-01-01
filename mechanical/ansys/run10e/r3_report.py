"""Render the R3 evidence and its SHA-256 ledger while preserving the R2 archive."""

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import OUT, ROOT, sha, write

BUILD = ROOT / "build/run10e"
DOC = ROOT / "docs/RUN_10E_COLLEGE_WORKBENCH_VERIFICATION.md"
MARKER = "<!-- end-native-run10e-r3 -->"
LINKS = "../mechanical/ansys/run10e/outputs/"


def read(path: Path) -> dict[str, Any]:
    value: dict[str, Any] = json.loads(path.read_text("utf8"))
    return value


def number(value: float | None, spec: str = ".5g") -> str:
    return format(value, spec) if value is not None else "OPEN"


def gate(value: bool | None) -> str:
    return "OPEN" if value is None else "PASS" if value else "FAIL"


def run() -> None:
    main = subprocess.check_output(["git", "rev-parse", "origin/main"], cwd=ROOT, text=True).strip()
    ledger: dict[str, str] = {}

    def record(path: Path, expected: str | None = None) -> None:
        relative = path.relative_to(ROOT).as_posix()
        digest = ledger.get(relative) or sha(path)
        if expected is not None and digest != expected:
            raise ValueError(f"Evidence digest mismatch: {relative}")
        ledger[relative] = digest

    lines = ["# Run 10E-R3 college ANSYS Workbench verification", "",
             f"Draft PR #47 was rebased onto `origin/main` `{main[:7]}` after PR #50 merged. The post-rebase checks use its Windows "
             "symlink handling and firmware changes. HFSS remains `BLOCKED_SOLVER_UNAVAILABLE`. Physical gates remain "
             "`PHYSICAL_GATE_OPEN`.", "",
             "The R2 mass and convergence evidence is preserved below. Its 0.832% energy imbalance was measured on the pod "
             "continuation. The separately modeled glasses pads met their screening comparisons at 25°C and 40°C.", "",
             "## R2 stress locations read back in MAPDL", ""]
    hotspots = OUT / "r3_r2_hotspots.sha256.json"
    if hotspots.exists():
        record(hotspots)
        lines += ["| Assembly | Element | Node | X / Y / Z, mm | von Mises, MPa | Body |",
                  "|---|---:|---:|---|---:|---|"]
        for product, data in read(hotspots).items():
            work = ROOT / data["work_local_only"]
            record(ROOT / data["source_result"], data["source_result_sha256"])
            record(work / "localize.out", data["native"]["transcript_sha256"])
            record(work / "hotspots.csv", data["extraction_csv_sha256"])
            if "top_five_distinct_nodes" in data:
                record(work / "unique_nodes.csv", data["distinct_node_csv_sha256"])
            for row in data.get("top_five_distinct_nodes", data["top_five"]):
                xyz = " / ".join(f"{value:.4f}" for value in row["xyz_mm"])
                lines.append(f"| {product} | {row['element']} | {row['node']} | {xyz} | {row['node_von_mises_pa']/1e6:.3f} | `{row['body']}` |")
        lines += ["", "The glasses peaks localize to the thin TR90 stems near the brow attachment. The pod peaks localize to "
                       "PCB standoff sidewalls and roots. The D5 key governs the R2 pod FoS because its assigned yield is lower.",
                  f"[Native hotspot evidence]({LINKS}{hotspots.name})", ""]

    lines += ["## Native CAD and Fluent mesh", "",
              "| CAD revision | Assembly | Mass, g | Envelope, mm | Native round faces | CAD gate |",
              "|---|---|---:|---|---:|---|"]
    for name in ("r3_cad_01", "r3_cad_02", "r3_cad_03", "r3_cad_04"):
        work = BUILD / name
        report = work / "verified-exports/run10e_cad_report.json"
        if not report.exists():
            continue
        data = read(report)
        record(report)
        for artifact, digest in data["input_sha256"].items():
            record(work / artifact, digest)
        record(work / "native-result.json", data["native_result_sha256"])
        record(work / "launch.log", data["transcript_sha256"])
        for artifact, expected in data["local_native_exports_sha256"].items():
            record(work / artifact, expected)
        for product, row in data["products"].items():
            envelope = " × ".join(f"{size:.3f}" for size in row["bounding_box_mm"])
            rounds = sum(part["fillets"]["native_round_face_count"] for part in row["parts"] if part.get("fillets"))
            passed = all(row[key] for key in ("geometry_checks_pass", "mass_pass", "envelope_pass"))
            lines.append(f"| {name} | {product} | {row['conservative_total_mass_g']:.3f} | {envelope} | {rounds} | {gate(passed)} |")
            if passed and name == "r3_cad_01":
                step = f"run10e_{product}.step"
                source = report.parent / step
                record(source, data["artifacts_sha256"][step])
                if source.stat().st_size >= 10_000_000:
                    raise ValueError("R3 STEP exceeds compact artifact limit")
                destination = ROOT / "mechanical/cad/spaceclaim/outputs" / f"run10e_r3_{product}.step"
                shutil.copyfile(source, destination)
                record(destination, data["artifacts_sha256"][step])
                if product == "glasses":
                    image = "run10e_glasses_front.png"
                    if image in data["artifacts_sha256"]:
                        front = destination.with_name("run10e_r3_glasses_front.png")
                        record(report.parent / image, data["artifacts_sha256"][image])
                        shutil.copyfile(report.parent / image, front)
                        record(front, data["artifacts_sha256"][image])
            if passed and name == "r3_cad_04" and product == "pod":
                source = report.parent / "run10e_pod.step"
                digest = data["artifacts_sha256"][source.name]
                record(source, digest)
                if source.stat().st_size >= 10_000_000:
                    raise ValueError("Revised D5 STEP exceeds compact artifact limit")
                candidate = ROOT / "mechanical/cad/spaceclaim/outputs/run10e_r3_pod_d5_candidate.step"
                shutil.copyfile(source, candidate)
                record(candidate, digest)
        write(OUT / f"{name}.sha256.json", data)
        record(OUT / f"{name}.sha256.json")
    lines += ["", "SpaceClaim V261 used native B-rep rounds at the nose-pad and temple shoulders and at the pod boss roots. "
                  "Repair and share results are recorded per operation. The selected load paths retain qualification gates for "
                  "actual pad compliance, joint preload and manufactured material.", "",
              "[R3 glasses STEP](../mechanical/cad/spaceclaim/outputs/run10e_r3_glasses.step) · "
              "[R3 pod STEP](../mechanical/cad/spaceclaim/outputs/run10e_r3_pod.step) · "
              "[Revised D5 candidate STEP](../mechanical/cad/spaceclaim/outputs/run10e_r3_pod_d5_candidate.step)", "",
              "![R3 glasses front view](../mechanical/cad/spaceclaim/outputs/run10e_r3_glasses_front.png)", ""]
    renders = BUILD / "r3_pod_views/render-result.json"
    if renders.exists():
        views = read(renders)
        record(renders)
        record(BUILD / "r3_pod_view_native_launch.log")
        record(BUILD / "render_r3_pod.scscript")
        record(BUILD / "render_r3_pod_driver.py")
        source_document = Path(views["source"])
        cad_data = read(BUILD / "r3_cad_04/verified-exports/run10e_cad_report.json")
        record(source_document, cad_data["local_native_exports_sha256"][source_document.name])
        if not views["errors"]:
            for filename in views["renders"]:
                source = renders.parent / filename
                record(source)
                image = ROOT / "mechanical/cad/spaceclaim/outputs" / filename
                shutil.copyfile(source, image)
                record(image, ledger[source.relative_to(ROOT).as_posix()])
            lines += ["![R3 D5 pod front view](../mechanical/cad/spaceclaim/outputs/run10e_r3_pod_d5_front.png)", ""]
    lines += ["| Fluent CAD mesh attempt | Topology route | Volume mesh saved | Native prism control layers | Min. orthogonal quality |",
              "|---|---|---|---:|---:|"]
    for path in sorted(BUILD.glob("r3_mesh_*/mesh-result.json")):
        data = read(path)
        record(path)
        log = path.with_name("meshing.log")
        record(log, data["transcript_sha256"])
        quality = re.findall(r"minimum Orthogonal Quality of:\s*([\d.eE+-]+)", log.read_text(errors="replace"), re.I)
        if data["mesh_written"]:
            record(path.with_name("cad.msh.h5"), data["mesh_sha256"])
        layers = data.get("boundary_layer_control", {}).get("arguments", {}).get("NumberOfLayers")
        if layers is not None:
            record(path.with_name("boundary-layer-state.json"))
        lines.append(f"| {path.parent.name} | {data['topology_mode']} | {gate(data['mesh_written'])} | "
                     f"{number(layers)} | {number(float(quality[-1]) if quality else None)} |")
    for path in sorted(BUILD.glob("r3_mesh_*/quality-result.json")):
        data = read(path)
        record(path)
        if data.get("transcript_sha256"):
            record(path.with_name("meshing.log"), data["transcript_sha256"])
        if data["mesh_written"]:
            record(path.with_name("cad.msh.h5"), data["mesh_sha256"])
        quality = data.get("reported_quality") or []
        lines += ["", f"Native volume improvement `{path.parent.name}` requested 0.16. Mesh write {gate(data['mesh_written'])}. "
                  + ("; ".join(quality) + "." if quality else "The native minimum was unavailable.")]
        if data.get("blocker"):
            lines += ["", data["blocker"], ""]
    lines += ["", "Mesher quality is the minimum reported by Fluent. Layer controls and achieved wall resolution need "
                  "separate verification. This run retains the sealed pod. Its architecture uses i.MX8MP, with no RPi5 or open vents.", "",
              "## Thermal results", "",
              "Native solver versions were Fluent `26.1.0`, MAPDL `26.1` build `UP20260202`, and SpaceClaim `2026.1.0.0`.", "",
              "Fluent caps polyhedral S2S clustering at one face per cluster. Radiation setup attempts and any separate "
              "convection/conduction diagnostics are recorded individually. [Fluent radiation guide](https://ansyshelp.ansys.com/public/Views/Secured/corp/v271/en/flu_ug/flu_ug_sec_radiation.html)", "",
              "| Study | Status | S2S | Iteration | Continuity | Energy residual | Mass imbalance % | Energy imbalance % | Contact / max envelope °C |",
              "|---|---|---|---:|---:|---:|---:|---:|---:|"]
    thermal_details = []
    for artifact in sorted(OUT.glob("r3_*fluent.sha256.json")):
        data = read(artifact)
        record(artifact)
        work = ROOT / data["work_local_only"]
        for name, digest in data.get("artifacts_sha256", {}).items():
            record(work / name, digest)
        for name, digest in data.get("source_sha256", {}).items():
            record(ROOT / name, digest)
        sample = (data.get("samples") or data.get("monitor_samples") or [{}])[-1]
        residuals = data.get("last_residuals", sample)
        temps = sample.get("component_envelope_c", {})
        top = data.get("contact_proxy_upper_c", max(temps.values(), default=data.get("skin_envelope_upper_c")))
        mode = data.get("s2s_radiation")
        if mode is None and "radiation" in data:
            mode = data["radiation"]["model"] == "s2s"
        radiation = "OPEN" if mode is None else "On" if mode else "Off"
        lines.append(f"| [{artifact.name}]({LINKS}{artifact.name}) | {data['status']} | {radiation} | {sample.get('iteration', 'OPEN')} | "
                     f"{number(residuals.get('continuity'))} | {number(residuals.get('energy'))} | "
                     f"{number(sample.get('net_mass_imbalance_pct'))} | "
                     f"{number(data.get('energy_imbalance_pct', sample.get('net_energy_imbalance_pct')))} | {number(top)} |")
        if temps:
            thermal_details += ["", f"`{artifact.name}` last pod component envelopes in °C are "
                      + ", ".join(f"`{name}` {temp:.3f}" for name, temp in temps.items()) + ".", ""]
        if y_plus := data.get("wall_y_plus"):
            thermal_details += ["", f"Fluid-side maximum wall y+ was {number(y_plus.get('max'))}. The <5 comparison was "
                      f"{gate(y_plus.get('below_five'))}.", ""]
        if detail := data.get("blocker") or data.get("stop_reason"):
            thermal_details += ["", f"`{artifact.name}`. {detail}", ""]
    lines += [*thermal_details, "",
              "The 25 °C glasses run cleared the nominal contact proxy screening limit. The 40 °C warm start did not converge, "
              "and its reported maximum is the envelope temperature. Contact coupling, S2S and wall y+ remain open. "
              "Pod package envelopes are screening temperatures. The junction-to-case path and D6 IMU limit require component-level evidence. "
              "Pod energy closure requires <1% and steady temperature monitors. The Fluent release gate remains open.", "",
              "## Structural results", "",
              "| Study | Coarse / medium / fine elements | Minimum candidate FoS | Maximum medium-to-fine stress change % | FoS / mesh gates |",
              "|---|---:|---:|---:|---|"]
    local_results = []
    structural_details = []
    for artifact in sorted(OUT.glob("r3_*mapdl.sha256.json")):
        data = read(artifact)
        record(artifact)
        densities = data.get("densities", {})
        for mesh in densities.values():
            work = ROOT / mesh["work_local_only"]
            record(work / "r3screen.out", mesh["native"]["transcript_sha256"])
            record(work / "r3screen.rst", mesh["result_sha256"])
            for case, entry in mesh["cases"].items():
                record(work / f"{case}.csv", entry["csv_sha256"])
        cells = " / ".join(str(densities.get(key, {}).get("elements", "OPEN")) for key in ("coarse", "medium", "fine"))
        fos = data.get("medium_fine_min_candidate_fos")
        max_change = max(data.get("medium_fine_peak_change_pct", {}).values(), default=None)
        lines.append(f"| [{artifact.name}]({LINKS}{artifact.name}) | {cells} | {number(fos)} | {number(max_change)} | "
                     f"{gate(data.get('candidate_fos_pass'))} / {gate(data.get('mesh_independence_pass'))} |")
        targets = ("TR90_NOSE_PAD_",) if data["product"] == "glasses" else (
            "D5_KEYED_QUICK_RELEASE", "REAR_316SS_SAFETY_TETHER_LUG", "IP67_HOUSING_PROPOSAL",
        )
        for target in targets:
            per_mesh = [min((entry for case in densities.get(level, {}).get("cases", {}).values()
                             for body, entry in case["material_fos"].items() if body.startswith(target)), default=None)
                        for level in ("coarse", "medium", "fine")]
            medium, fine = per_mesh[1:]
            local_pass = None if medium is None or fine is None else min(medium, fine) >= 2
            local_results.append(f"| {artifact.name} | `{target}` | {' / '.join(number(fos) for fos in per_mesh)} | {gate(local_pass)} |")
        if data.get("blocker"):
            structural_details += ["", f"`{artifact.name}`. {data['blocker']}", ""]
    lines += structural_details
    if local_results:
        lines += ["", "| Study | Target load path | Coarse / medium / fine minimum FoS | Medium and fine ≥2 |",
                  "|---|---|---:|---|", *local_results, ""]
    for artifact in sorted(OUT.glob("r3_*_hotspots.sha256.json")):
        data = read(artifact)
        if "source_result" not in data:
            continue
        record(artifact)
        record(ROOT / data["source_result"], data["source_result_sha256"])
        work = ROOT / data["work_local_only"]
        record(work / "localize.out", data["native"]["transcript_sha256"])
        peak = data["top_five"][0]
        xyz = ", ".join(f"{value:.3f}" for value in peak["xyz_mm"])
        lines += ["", f"The [{artifact.name}]({LINKS}{artifact.name}) localizes {peak['element']} / node {peak['node']} "
                  f"to ({xyz}) mm in `{peak['body']}` at {peak['node_von_mises_pa']/1e6:.3f} MPa."]
    lines += ["", "The MAPDL screen uses signed 30 g static equivalents, gravity, and inherited pod drag and bolt prestrain. "
                  "The six load directions at each of the medium and fine densities give 24 comparisons across the two assemblies. "
                  "Native contact warnings include overlapping pairs and redundant constraints eliminated by MAPDL. "
                  "The tether-lug stresses reflect the modeled assembly loads. Tether arrest and fatigue require separate qualification. "
                  "Full structural acceptance stays `OPEN_MODEL_SCOPE / BLOCKED_MISSING_INPUT`.", "",
              "The model uses a 240 MPa reference yield for the proposed 6061-T6 key and standoffs. It retains the "
              "160 MPa AZ91D, 40 MPa TR90 and 25 MPa housing screening values. Supplier literature reports 60 MPa for "
              "TR90 and 54 MPa for one PC/ABS grade. These are reference values pending material certificates and temperature-dependent tests. "
              "[Hydro 6061-T6](https://www.hydro.com/globalassets/01-products--services/extruded-profiles/americas/ena-resources/alloy-data-sheets/hydro_2019_data_sheet_6061.pdf#page=2) · "
              "[NADCA AZ91D reference](https://kineticdiecasting.com/NADCA-Product-Standards-for-Die-Casting.pdf#page=60) · "
              "[EMS Grilamid TR90](https://www.emsgrivory.com/fileadmin/user_upload/EMS-GRIVORY/documents/Brochures/English/Flyer_Grilamid_TR_EN_09-2024_lo.pdf#page=15) · "
              "[Covestro PC/ABS reference](https://www.covestro.com/en/products/bayblend-t65-xf-06563805)", "",
              "## Verification", ""]
    verification = OUT / "r3_verification.json"
    if verification.exists():
        record(verification)
        checks = read(verification)["checks"]
        counts = checks["pytest"]["counts"]
        lines.append(f"Pytest returned {counts['passed']} passed, {counts['failed']} failed, {counts['skipped']} skipped and {counts['errors']} errors.")
        for check in checks.values():
            record(ROOT / check["log_local_only"], check["sha256"])
        lines += ["", "| Check | Exit code |", "|---|---:|"]
        lines.extend(f"| {name} | {check['exit_code']} |" for name, check in checks.items())
    virtual = OUT / "r3_virtual.sha256.json"
    if virtual.exists():
        record(virtual)
        data = read(virtual)
        record(ROOT / data["local_scoreboard"], data["local_scoreboard_sha256"])
        for attempt in data.get("previous_attempts", []):
            record(ROOT / attempt["local_scoreboard"], attempt["local_scoreboard_sha256"])
        lines += ["", f"Standalone virtual suite **{gate(data['passed'])}** with "
                  f"{sum(item['passed'] for item in data.get('gates',{}).values())}/5 gates passed. "
                  f"Scoreboard exceptions: {', '.join(data['failed']) if data['failed'] else 'none'}. "
                  f"The measured loaded timer-to-sink maximum was {data['loaded']['timer_to_sink_max_ms']:.4f} ms.",
                  "Early attempts retained in the ledger recorded a loaded latency miss and a missing PyTorch dependency. "
                  "The final attempt used the installed PyTorch environment."]
    lines += ["", f"[R3 SHA-256 ledger]({LINKS}r3_artifacts.sha256.json). Native solver databases, meshes and logs are preserved under the ignored build directory.", "",
              MARKER, "", "## Archived Run 10E-R2 report", ""]
    write(OUT / "r3_artifacts.sha256.json", dict(sorted(ledger.items())))
    old = DOC.read_text("utf8")
    if MARKER in old:
        old = old.split("## Archived Run 10E-R2 report\n\n", 1)[1]
    DOC.write_text("\n".join(lines) + "\n" + old, encoding="utf8", newline="\n")


if __name__ == "__main__":
    run()
