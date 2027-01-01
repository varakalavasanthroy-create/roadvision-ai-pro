"""Render R2 evidence ahead of the archived R1 verification in the same report."""

import json
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import OUT, ROOT, sha, write

WORK = ROOT / "build/run10e"
REPORT = ROOT / "docs/RUN_10E_COLLEGE_WORKBENCH_VERIFICATION.md"
MARKER = "<!-- end-native-run10e-r2 -->"
EVIDENCE = "../mechanical/ansys/run10e/outputs/"


def read(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = json.loads(path.read_text("utf8"))
    return result


def metric(value: float | None, precision: str = ".6g") -> str:
    return format(value, precision) if value is not None else "Unavailable"


def gate(value: bool | None) -> str:
    if value is None:
        return "OPEN"
    return "PASS" if value else "FAIL"


def verify_artifact(directory: Path, name: str, expected: str, verified: dict[Path, str]) -> None:
    path = directory / name
    digest = verified.get(path) or sha(path)
    if digest != expected:
        raise ValueError(f"Native evidence changed after collection: {path}")
    verified[path] = digest


def main() -> None:
    artifacts: list[Path] = []
    verified: dict[Path, str] = {}
    cad_work = WORK / "r2_cad_02"
    cad_report_path = cad_work / "verified-exports/run10e_cad_report.json"
    cad = read(cad_report_path)
    for artifact, expected in cad["input_sha256"].items():
        verify_artifact(cad_work, artifact, expected, verified)
    for artifact, key in (("native-result.json", "native_result_sha256"), ("launch.log", "transcript_sha256")):
        verify_artifact(cad_work, artifact, cad[key], verified)
    for artifact, expected in cad["local_native_exports_sha256"].items():
        verify_artifact(cad_work, artifact, expected, verified)
    sources = [cad_report_path, cad_work / "run10e_r2_design.py",
               WORK / "r2_rectilinear_mesh_01/mesh-input.json", WORK / "r2_rectilinear_mesh_01/glasses-screen.msh",
               WORK / "r2_rectilinear_mesh_02/mesh-input.json", WORK / "r2_rectilinear_mesh_02/glasses-screen.msh",
               WORK / "r2-baseline.xml", WORK / "r2-baseline.log"]
    for study in ("r2_fl_mesh_glasses_01", "r2_fl_mesh_glasses_02"):
        attempt = WORK / study / "mesh-result.json"
        mesh = read(attempt)
        verify_artifact(attempt.parent, "meshing.log", mesh["transcript_sha256"], verified)
        verify_artifact(ROOT, mesh["geometry"], mesh["geometry_sha256"], verified)
        artifacts.append(attempt)
        assert mesh["mesh_written"] is False, "A successful native mesh requires the revised report narrative"
    cad_out = OUT / "r2_cad.sha256.json"
    for product in ("glasses", "pod"):
        for suffix in (".step", "_front.png"):
            filename = f"run10e_{product}{suffix}"
            source = cad_work / "verified-exports" / filename
            target = ROOT / "mechanical/cad/spaceclaim/outputs" / f"run10e_r2_{product}{suffix}"
            assert sha(source) == cad["artifacts_sha256"][filename]
            assert source.stat().st_size < 10_000_000
            shutil.copyfile(source, target)
            artifacts.append(target)
    write(cad_out, cad)
    verification = read(OUT / "verification.json")
    counts = verification["checks"]["pytest"]["counts"]
    for entry in verification["checks"].values():
        verify_artifact(ROOT, entry["log_local_only"], entry["sha256"], verified)
    virtual = read(OUT / "r2_virtual.sha256.json")
    prior_virtual = virtual.get("prior_measured_attempt", {})
    for scoreboard in (virtual, prior_virtual):
        if scoreboard.get("local_scoreboard"):
            verify_artifact(ROOT, scoreboard["local_scoreboard"], scoreboard["local_scoreboard_sha256"], verified)
    baseline = ET.parse(WORK / "r2-baseline.xml").getroot().find("testsuite")
    assert baseline is not None, "Pre-solver pytest baseline missing"
    base = {key: int(baseline.attrib[key]) for key in ("tests", "failures", "skipped", "errors")}
    baseline_passed = base["tests"] - base["failures"] - base["skipped"] - base["errors"]
    lines = [
        "# Run 10E-R2 college ANSYS Workbench verification", "",
        "Draft PR #47 targets main `e784559`. SpaceClaim verified the revised geometry. The Fluent and MAPDL "
        "release gates remain open. HFSS remains `BLOCKED_SOLVER_UNAVAILABLE`.", "",
        f"Before the new ANSYS runs, pytest returned {baseline_passed} passed, {base['failures']} failed and {base['skipped']} skipped. "
        "The five failures were three release gates and two Windows symlink fixtures (WinError 1314).", "",
        "## Revised CAD", "",
        f"Native version: {cad['software_version']}. The AZ91D brow and TR90 temples remain. "
        "The temple roots use integral 1.5 mm-radius shoulders, and the source envelopes move forward within the cavities. "
        "The pod uses integral crossed ribs over four mount reaction points. SpaceClaim built the ribs after cutting the cavity.", "",
        "| Assembly | Closed bodies | Mass estimate, g | Bounds, mm | CAD gate |",
        "|---|---:|---:|---|---|",
    ]
    for name, data in cad["products"].items():
        box = " × ".join(f"{a:.3f}" for a in data["bounding_box_mm"])
        accepted = all(data[k] for k in ("geometry_checks_pass", "mass_pass", "envelope_pass"))
        lines.append(f"| {name} | {len(data['parts'])} | {data['conservative_total_mass_g']:.4f} | {box} | {'PASS' if accepted else 'FAIL'} |")
    lines += ["", f"[Native CAD evidence]({EVIDENCE}{cad_out.name}) · "
              "[Glasses STEP](../mechanical/cad/spaceclaim/outputs/run10e_r2_glasses.step) · "
              "[Pod STEP](../mechanical/cad/spaceclaim/outputs/run10e_r2_pod.step)", "",
              "## Thermal screening", "",
              "The STEP and native SCDOCX imports both failed at Apply Share Topology. The native import logs a "
              "mesh topology corruption and unmatched overlap boundaries. The fallback is a conformal rectilinear conjugate "
              "heat-transfer model with wall-clustered spacing and a simplified frame. A first pair uses a bare brow nose proxy. "
              "The next pair includes the separate TR90 pads and thin stems (85,956 hexahedra). The full-geometry "
              "prism-layer and actual skin-contact requirements remain open. The 0.65 W load is split 0.325 W per side. "
              "The AZ91D path uses 72 W/m·K and the TR90 sleeve 0.22 W/m·K. The 5 W/m²·K mixed convection condition "
              "is on the air enclosure. S2S uses 0.90 internal and 0.80 external emissivity. Published reductions "
              "in ear temperature rise informed the configuration. [Matsuhashi et al.](https://doi.org/10.3390/s20051446)", "",
              "Fluent 26.1.0 ran in double precision. The pod rerun starts from the archived 55°C, 9.5 W, 120 km/h "
              "case and data. It retains that geometry and package-envelope model. Junction limits, mass balance, "
              "and updated aerodynamic loads need separate evidence.", "",
              "| Native case | Iteration | Continuity | Momentum X / Y / Z | Energy residual | Energy imbalance % | Max surface +0.30°C | Last 100 drift °C | Convergence |",
              "|---|---:|---:|---|---:|---:|---:|---:|---|"]
    glasses_cases = (("glasses_25", "Proxy 25°C"), ("glasses_40", "Proxy 40°C"),
                     ("glasses_25_pads", "Pads 25°C"), ("glasses_40_pads", "Pads 40°C"))
    for name, label in (*glasses_cases, ("pod", "Pod 55°C")):
        path = OUT / f"r2_{name}_fluent.sha256.json"
        data = read(path)
        artifacts.append(path)
        for artifact, expected in data["artifacts_sha256"].items():
            verify_artifact(ROOT / data["work_local_only"], artifact, expected, verified)
        for artifact, expected in data.get("source_case_data_sha256", {}).items():
            verify_artifact(ROOT, artifact, expected, verified)
        sample = (data.get("monitor_samples") or [{}])[-1]
        residual = data.get("last_residuals", {})
        momentum = " / ".join(metric(residual.get(f"{a}-velocity")) for a in "xyz")
        lines.append(f"| [{label}]({EVIDENCE}{path.name}) | {sample.get('iteration', 'Unavailable')} | "
                     f"{metric(residual.get('continuity'))} | {momentum} | {metric(residual.get('energy'))} | "
                     f"{metric(data.get('energy_imbalance_pct'))} | {metric(data.get('skin_envelope_upper_c'), '.3f')} | "
                     f"{metric(data.get('last_100_monitor_span_c'), '.4f')} | {data['status']} |")
        if data.get("blocker"):
            lines += ["", f"{label} blocker: {data['blocker']}", ""]
    lines += ["", "| Glasses | Rear-ear/nose upper maximum, °C | Screening limit, °C | Margin below limit, °C | Comparison | Min. orthogonal quality |",
              "|---|---:|---:|---:|---|---:|"]
    for name, label in glasses_cases:
        data = read(OUT / f"r2_{name}_fluent.sha256.json")
        quality = data.get("mesh_minimum_orthogonal_quality")
        if data.get("contact_readback_log_local_only"):
            log = ROOT / data["contact_readback_log_local_only"]
            verify_artifact(log.parent, log.name, data["contact_readback_log_sha256"], verified)
            if quality is None:
                recorded = re.search(r"minimum orthogonal quality\s*=\s*([0-9.eE+-]+)", log.read_text(errors="replace"), re.I)
                quality = float(recorded[1]) if recorded else None
        maximum = data.get("contact_proxy_upper_c")
        margin = data["skin_limit_c"] - maximum if maximum is not None else None
        lines.append(f"| {label} | {metric(maximum, '.3f')} | {data['skin_limit_c']} | {metric(margin, '.3f')} | "
                     f"{gate(data.get('contact_proxy_limit_comparison_pass'))} | "
                     f"{metric(quality, '.6f')} |")
    pod = read(OUT / "r2_pod_fluent.sha256.json")
    lines += ["", "Glasses temperatures are surrogate surface diagnostics. The nominal target is 41.0°C "
              "including uncertainty, and 43.0°C is the stress comparison. Convergence requires all residual thresholds, "
              "verified input heat, <1% net energy imbalance and ≤0.05°C monitor range across 100 iterations. "
              "Whole-surface maxima still exceed those comparison limits near the heat sources.", "",
              "| Pod component | Native envelope maximum, °C |", "|---|---:|"]
    lines.extend(f"| {name} | {temp:.3f} |" for name, temp in pod.get("component_temperature_c_diagnostic", {}).items())
    if not pod.get("component_temperature_c_diagnostic"):
        lines.append("| All package envelopes | Unavailable |")
    lines += ["", "The i.MX8MP and Hailo envelope readings exceed the 105°C and 85°C project comparisons. "
              "Junction-to-case models are unqualified. AWR2944 (140°C operating junction ceiling), "
              "ICM-42688-P and Hailo (85°C project comparisons) remain open. The archived pod lacks a modeled RPi5. "
              "[TI AWR2944 datasheet](https://www.ti.com/lit/ds/symlink/awr2944.pdf)", "",
              "## Structural screening", "",
              f"[Five archived hotspot elements per assembly]({EVIDENCE}r2_hotspots.sha256.json) were "
              "recovered from the original modal stress tensors and coordinates at peak time. The glasses hotspots "
              "cluster at the rigid nose-pad boundary. Pod hotspots cluster at the PCB standoffs while the housing governs FoS.", "",
              "MAPDL 2026 R1 (Build 26.1, UP20260202) ran the linear model with distributed provisional head springs "
              "and 30 g equivalent static loads on the signed axes. Pulse duration and the ISO PSD response remain outside "
              "this rerun. The pod includes gravity and the 3.9445 N analytical drag envelope. Candidate yield values are provisional.", "",
              "| Model | Coarse/refined elements | Min candidate FoS, coarse/refined | Refined governing body | Largest peak stress change % | Mesh / FoS gates |",
              "|---|---:|---:|---|---:|---|"]
    for name in ("glasses", "pod"):
        path = OUT / f"r2_{name}_mapdl.sha256.json"
        data = read(path)
        artifacts.append(path)
        densities = data.get("densities", {})
        meshes = [densities.get(key, {}) for key in ("coarse", "locally_refined")]
        for mesh in meshes:
            for job, case in mesh.get("cases", {}).items():
                work = ROOT / case["work_local_only"]
                for ext, key in (("mac", "input_sha256"), ("out", "transcript_sha256"),
                                 ("csv", "csv_sha256"), ("rst", "result_sha256")):
                    verify_artifact(work, f"{job}.{ext}", case[key], verified)
        elements = " / ".join(str(mesh.get("solid_elements", "Unavailable")) for mesh in meshes)
        governing: list[dict[str, Any]] = [
            min(mesh.get("cases", {}).values(), key=lambda c: c["candidate_fos"], default={})
            for mesh in meshes
        ]
        fos = " / ".join(metric(case.get("candidate_fos"), ".4f") for case in governing)
        change = max(data.get("peak_stress_change_pct", {}).values(), default=None)
        body = governing[-1].get("governing_body")
        lines.append(f"| [{name}]({EVIDENCE}{path.name}) | {elements} | {fos} | "
                     f"{f'`{body}`' if body else 'Unavailable'} | {metric(change, '.3f')} | "
                     f"{gate(data.get('mesh_independence_pass'))} / {gate(data.get('candidate_fos_pass'))} |")
        if data.get("blocker"):
            lines += ["", f"{name.capitalize()} blocker: {data['blocker']}", ""]
    lines += ["", "Full-assembly MAPDL acceptance remains `OPEN_MODEL_SCOPE / BLOCKED_MISSING_INPUT`. "
              "The >1,000 Hz PSD extension, exact BGA inputs and physical retention remain open.", "",
              "## Verification and preserved evidence", "",
              f"Final pytest returned **{counts['passed']} passed, {counts['failed']} failed, "
              f"{counts['skipped']} skipped and {counts['errors']} errors**. "
              "The unfiltered log retains any Windows symlink privilege failures. The Linux tests remain intact.", "",
              "| Check | Exit code |", "|---|---:|"]
    lines.extend(f"| {name} | {entry['exit_code']} |" for name, entry in verification["checks"].items())
    lines += ["", f"The standalone suite returned {sum(item['passed'] for item in virtual['gates'].values())}/5 virtual gates. "
              f"Overall scoreboard: {'PASS' if virtual['passed'] else 'FAIL, ' + ', '.join(virtual['failed'])}. "
              "Virtual gate badge: `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)`. Physical acceptance remains "
              "open for every stage. D4 registries and the IP-011 firewall match main.", "",
              f"Shielded RL p95 was {metric(virtual['rl'].get('latency_p95_ms'), '.4f')} ms on the retry "
              f"against a <0.2 ms target. The earlier measured p95 was {metric(prior_virtual.get('shielded_rl_p95_ms'), '.4f')} ms.", "",
              "The R2 source entry points are `mechanical.cad.spaceclaim.run10e --r2`, "
              "`mechanical.ansys.run10e.r2_thermal_mesh`, `r2_fluent`, `r2_thermal_fields` and `r2_structural`. "
              "Each launcher creates a separate local work directory.", "",
              "Native transcripts, binaries and project files are under ignored build directories. "
              f"[SHA-256 ledger]({EVIDENCE}r2_artifacts.sha256.json). Source reports link to additional native artifact hashes.", "",
              MARKER, "", "## Archived Run 10E-R1 report", ""]
    artifacts += [cad_out, OUT / "r2_hotspots.sha256.json", OUT / "verification.json", OUT / "r2_virtual.sha256.json"]
    ledger = {p.relative_to(ROOT).as_posix(): {"bytes": p.stat().st_size, "sha256": verified.get(p) or sha(p)}
              for p in sorted(set(artifacts + sources) | verified.keys())}
    write(OUT / "r2_artifacts.sha256.json", ledger)
    old = REPORT.read_text("utf8")
    if MARKER in old:
        old = old.split("## Archived Run 10E-R1 report\n\n", 1)[1]
    REPORT.write_text("\n".join(lines)+"\n"+old, encoding="utf8", newline="\n")


if __name__ == "__main__":
    main()
