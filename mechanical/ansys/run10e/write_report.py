"""Render Run 10E documentation from actual native evidence and verification."""

from __future__ import annotations

import json
import subprocess
from typing import Any

from mechanical.ansys.run10e.common import OUT, PHYSICAL, ROOT, sha
from validation.virtual_lab.test_release_acceptance import REPORTS, report


def read(name: str) -> dict[str, Any]:
    value: dict[str, Any] = json.loads((OUT / name).read_text("utf8"))
    return value


def main() -> None:
    cad, fluent, mapdl = (report(name) for name in ("spaceclaim", "fluent", "mapdl"))
    inventory, verification = read("inventory.json"), read("verification.json")
    native, gates = read("native_artifacts.sha256.json"), read("gate_status.json")["gates"]
    pod, counts = fluent["pod_screening"], verification["checks"]["pytest"]["counts"]
    ctest = verification["checks"]["ctest"]["counts"]
    lines = ["# Run 10E - College native ANSYS Workbench verification", "",
             "**RELEASE BLOCKED.** SpaceClaim CAD checks pass. Native Fluent screening failed thermal/convergence "
             "acceptance. Native full-geometry MAPDL screening executed; full-assembly acceptance stays "
             "**OPEN_MODEL_SCOPE / BLOCKED_MISSING_INPUT**. HFSS stays **BLOCKED_SOLVER_UNAVAILABLE**. "
             "HFSS is not the only failing virtual release gate.", "",
             f"Feature branch `feat/run10e-college-ansys-spaceclaim`. Native execution baseline main "
             f"`{inventory.get('native_execution_base_origin_main', inventory['base_origin_main'])}`; integrated main "
             f"`{inventory.get('integration_origin_main', inventory['base_origin_main'])}`. "
             "Draft PR for Vasanth's review; auto-merge OFF; no direct push to main.", "",
             "## Gate dispositions", "", "| Gate | Native execution | Requirements | Strict release test |",
             "|---|---|---|---|"]
    lines += [f"| {name} | `{g['native_execution']}` | `{g['requirements_status']}` | **{g['release_gate']}** |"
              for name, g in gates.items()]
    lines += ["", "`NATIVE_SOLVER_PASS` identifies verified native execution. MAPDL execution success does not "
              "override open qualification or failed candidate safety factors. All physical gates remain open.", "",
              "## Installed software", "", "| Application | Exact executable | Version evidence |", "|---|---|---|"]
    for name, item in inventory["software"].items():
        version = item.get("native_banner") or item.get("ProductVersion")
        if name == "fluent":
            version = f"native {item['native_query']}; installed Build Id 10262 / 2026 R1"
        elif name == "spaceclaim":
            version = f"product {item['ProductVersion']}; file {item['FileVersion']}; API V261"
        elif name == "workbench":
            version = f"product {item['ProductVersion']}; file {item['FileVersion']}"
        lines.append(f"| {name} | `{item['executable']}` | {version} |")
    lines += ["", "SpaceClaim and Workbench executed without Fusion authentication. Fusion is retired from the "
              "active CAD validator; Run 9 authentication evidence remains historical via `legacy_run9b_reports.py`. "
              "No native HFSS executable was found. The inherited 210/210 converged native openEMS solves and "
              "all `openems_*` files are unchanged.", "",
              "Initial glasses Fluent startup predates transcript capture. Native readback with the same installed "
              "executable independently verified 26.1.0; the later pod session captures its version directly. "
              "This limitation is explicit in the JSON.", "",
              "## Inputs and frozen governance", "",
              "Inspected `origin/feat/run10b-realtime-training` at `1935ffeb774149194699e8d08b7adc6890991ed8` "
              "and its college handoff. The original 17-file manifest is unavailable: **0/17 / BLOCKED_MISSING_INPUT**. "
              "The repository generator actually produces **14 files**, including the 6,528-cell mesh. "
              "All **14/14** matched independent regeneration after LF normalization. This is separate from "
              "verification of the missing original bundle.", "",
              "See [input hashes](../mechanical/ansys/run10e/outputs/inputs.sha256.json), "
              "[original baselines](../mechanical/ansys/run10e/baselines.json) and "
              "[authorized screening inputs](../mechanical/ansys/run10e/screening_inputs.json). "
              "Architecture C and D1-D6 source documents are unchanged by this PR relative to integrated main. "
              "Upstream policy amendments are retained verbatim. Both IP-011 quarantined datasets remain blocked "
              "from commercial paths; this change does not relax the firewall. Native mechanical inputs and "
              "solver artifacts retain their original recorded hashes; software verification was rerun after integration.", "",
              "| Unchanged protected source | SHA-256 of checked-out bytes |", "|---|---|"]
    for name in ("docs/SRS_ARCHITECTURE_C.md", "docs/ROADVISION_AI_PRO_MASTER_PLAN_V2.0.md", "scripts/check_license_firewall.py"):
        assert subprocess.check_output(["git", "diff", "origin/main", "--", name], cwd=ROOT) == b""
        lines.append(f"| `{name}` | `{sha(ROOT / name)}` |")
    lines += ["", "## Native SpaceClaim geometry", "",
              "The V261 interpreter executed `build_run10e.scscript` through its bootstrap. Native 2026 files "
              "are `.scdocx`, kept locally. Compact STEP exports and orthographic PNGs are committed. Per-body "
              "Named Groups are available. Kernel checks show closed manifold solids, zero naked edges and "
              "zero detected solid interference above the 1e-4 mm^3 reporting floor.", "",
              "| Product | Bodies | Conservative mass estimate g | Bounding box mm | Mass headroom g |",
              "|---|---|---|---|---|"]
    for name, product in cad["products"].items():
        mass = product["conservative_total_mass_g"]
        box = " x ".join(f"{x:.6f}" for x in product["bounding_box_mm"])
        lines.append(f"| {name} | {len(product['parts'])} | {mass:.6f} | {box} | {(44 if name == 'glasses' else 340)-mass:.6f} |")
    dimensions = cad["verified_radome_geometry"]
    lines += ["", f"Volume/centroid-derived radome: ASA {dimensions['asa_mm']:.6f} mm, "
              f"PTFE {dimensions['ptfe_mm']:.6f} mm, gap {dimensions['gap_mm']:.6f} mm, "
              f"tilt {dimensions['tilt_deg']:.6f} deg; four drip-frame edges. Four disjoint air regions "
              "separate the exterior, sealed cavity and two pad pockets.", "",
              "Masses combine native volumes, assigned screening densities and conservative 20 g / 226 g payload "
              "allowances. They are not weighed production masses. VLT/haze, optical performance in use, IP67/IP68 "
              "and magnet/suction retention remain physical gates. "
              f"[CAD evidence](../{REPORTS['spaceclaim']}) includes native/export hashes.", "",
              "## Fluent: failed thermal and convergence checks", "",
              "The repository 6,528-cell glasses U-frame surrogate ran with the compiled UDF, seven coupled "
              "interfaces and three contact patches. Each case ran 2,000 iterations at 38 C. These are "
              "unconverged diagnostics; accepted root skin temperature remains null.", "",
              "| Power W | Raw skin C | Skin +0.30 C | Continuity residual | Energy residual | Energy imbalance |",
              "|---|---|---|---|---|---|"]
    for case in fluent["cases"]:
        r = case["last_residuals"]
        lines.append(f"| {case['power_w']:.4f} | {case['T_skin_raw_max_c']:.5f} | {case['T_skin_max_c']:.5f} | "
                     f"{r['continuity']:.9g} | {r['energy']:.9g} | {100*case['energy_imbalance_fraction']:.6f}% |")
    skin = fluent["cases"][0]["T_skin_max_c"]
    lines += ["", f"At 0.65 W the diagnostic upper skin value is **{skin:.5f} C**, "
              f"{skin-41:.5f} C above frozen C-03 (41.0 C); margin to the project's 43 C comparison is "
              f"{43-skin:.5f} C. Neither unchanged 41.0 C nor requested 41.1 C is met. Continuity fails <1e-4. "
              "The project 43 C comparison is not a universal IEC certification determination.", "",
              f"The sealed pod mesh has **{native['revised_sealed_pod_mesh']['cells']:,} cells**, minimum orthogonal "
              f"quality **{native['revised_sealed_pod_mesh']['minimum_orthogonal_quality']:.8f}**, 55 solid/4 fluid "
              "zones and a successful native grid check. It uses CAD revision 09; final revision 10 adds three "
              "drip-frame pieces and is not aerodynamically validated by this run.", "",
              "Native pod SST screening applies 9.5 W (AWR2944 2.2, i.MX8MP 3.5, Hailo 2.0, remaining 1.8 W), "
              "55 C roof/ambient and 120 km/h dry airflow. The remaining 1.8 W is distributed in the PCB envelope, "
              "not resolved camera/GNSS/DC-DC packages. No liquid monsoon film is resolved.", "",
              f"After {pod['iteration']} iterations: continuity **{pod['last_residuals']['continuity']:.9g}** "
              f"(FAIL <1e-4), energy residual {pod['last_residuals']['energy']:.9g}, net energy imbalance "
              f"**{100*pod['energy_imbalance_fraction']:.6f}%** (FAIL <1%), normalized mass imbalance "
              f"{pod['mass_imbalance_fraction']:.9g}. Diagnostic drag **{pod['drag_n_diagnostic_only']:.7f} N**; "
              f"{pod['pressure_facet_count']:,} pressure facets exported locally. Low energy residual alone "
              "does not establish conservation.", "", "| Package envelope | Unconverged diagnostic C |", "|---|---|"]
    lines += [f"| `{name}` | {value:.5f} |" for name, value in pod["package_envelope_temperatures_c_diagnostic_only"].items()]
    lines += ["", "Envelope maxima are not qualified Tj/Tc. i.MX/Hailo diagnostics exceed 105/85 C comparisons; "
              "IMX585 acceptance is unavailable. TI's verified AWR2944 operating Tj ceiling is 140 C; the prior "
              "125 C project comparison is retained separately. Neither is verified by this unqualified envelope model. "
              "See [Fluent evidence](../mechanical/ansys/run10e/outputs/fluent_summary.json), residual CSV and pod hashes.", "",
              "## Native full-geometry MAPDL screening", "",
              "Final SpaceClaim revision 10 was imported by Workbench/Mechanical, meshed at 2.5 mm global size "
              "and exported as native MKS quadratic solids with bonded MPC contacts. Pod and glasses are separately "
              "fixtured subassemblies; electronics are bonded equivalents, not detailed solder-ball models.", "",
              "| Product | Bodies | Solid elements / nodes | First / 60th mode Hz |", "|---|---|---|---|"]
    for name, product in mapdl["products"].items():
        f = product["frequencies_hz"]
        lines.append(f"| {name} | {product['bodies']} | {product['solid_elements']:,} / {product['solid_nodes']:,} | {f[0]:.9f} / {f[-1]:.9f} |")
    lines += ["", f"Selected native preparation/static/modal/thermal/field/PSD/shock phases: **30**, fatal errors "
              f"**{mapdl['error_count']}**, warnings **{mapdl['warning_count']}**. Native shape and MPC/fixture "
              "overconstraint warnings remain in the logs; this is not a qualified mesh/contact model. Failed "
              "setup attempts and rejected earlier PSD exports are preserved locally. The earlier pod model "
              "also misclassified a camera seal as the metal barrel; its dynamics are rejected. Selected pod "
              "screening reruns the corrected compliant-seal material mapping. A later -X shock attempt failed "
              "with an incomplete ESAV cache while concurrent phases were active; source/copy hashes differed. "
              "Two linked retry launches also failed: incorrect MODDIR/TRNOPT ordering, then the native runtime's "
              "rejection of OS read-only file handles. These were corrected, with separate serial inputs and "
              "source hashes checked after all runs. "
              "All six selected shock cases were rerun serially from a separate hash-verified input basis "
              "preserved from the successful corrected +X case. The failed attempt is retained, not counted as a pass.", "",
              "### Authorized assumptions", "",
              "- ISO 16750-3:2012 Test IV sprung-mass profile: 10/400/1000 Hz at 30/0.2/0.2 (m/s^2)^2/Hz, "
              "independent XYZ, 2% damping (`SCREENING_ASSUMPTION`). Eight hours per axis is a reference exposure, "
              "not physical testing or simulated fatigue-life proof.",
              "- 30 g / 11 ms half-sine in all six signed directions. Native MSUP includes the first mode above "
              "2000 Hz, >=20 integration steps per highest modal period, and a 0.2 s response window. This does "
              "not close the prior 50 g qualification envelope.",
              "- Equivalent 1.6 mm hybrid FR-4/RO3003 carrier and ALT0266 12 x 12 mm / 0.65 mm pitch AWR2944 package. "
              "No unverified BGA solder law or >1000 Hz PSD extension was invented.",
              "- Four equivalent M3 chassis fixings, provisional 5.03 mm^2 area / 6 mm grip, nominal 100 N thermal "
              "prestrain and 1e8 N/m XYZ bearings. Four M2.5 PCB standoffs remain separate geometry. Bonded "
              "gasket/joints, 0.75 mm pinball and 20 mm remote antenna-board support remain provisional.",
              "- Rigid worn glasses nose/rear-temple fixture; distributed MASS21 payload; inherited 3.9445 N "
              "analytical aero envelope, not the unconverged CFD force.",
              "- Unprestressed linear modal basis. Separate uniform 38/55 C thermal strain against 20 C reference, "
              "not an imported qualified CFD temperature field.", "",
              "### Native statistical PSD results", "",
              "Corrected export reads `SET,3,1`, `RSYS,SOLU`, with an explicit constrained-node `SED` component. "
              "Missing-component/incorrect-MCOM attempts are rejected. Only component displacement sigma is "
              "reported; no USUM confidence claim or von Mises reconstruction from independent sigma components. "
              "Native PSD equivalent stress follows the solver's statistical formulation and is not Gaussian signed stress.", "",
              "Intermediate points refine the same approved piecewise log-log profile entirely within 10-1000 Hz. "
              "Earlier sparse-curve negative-covariance warnings are rejected, not treated as valid RMS evidence.", "",
              "| Product / base axis | Native PSD equivalent stress MPa | Max UX / UY / UZ sigma mm | Covariance valid |", "|---|---|---|---|"]
    for name, product in mapdl["products"].items():
        for case in product["psd"]:
            disp = " / ".join(f"{1000*case['max_component_displacement_sigma_m'][a]:.8f}" for a in "XYZ")
            lines.append(f"| {name} / {case['base_axis']} | {case['peak_native_psd_equivalent_stress_pa']/1e6:.8f} | {disp} | "
                         f"{'YES' if case['statistical_results_valid'] else '**NO - diagnostic only**'} |")
    lines += ["", "### Half-sine shock results", "",
              "Actual native six-component modal stress tensors are superposed using native `.mcf` coordinates "
              "and the ambient static tensor baseline. Von Mises follows tensor addition. The maximum below is "
              "over element-average tensors and sampled time, not an integration-point maximum. Candidate yields "
              "are provisional and exclude brittle/unspecified materials and beam-fastener qualification; "
              "qualified FoS remains null.", "",
              "| Product / shock | Peak element-average VM MPa | Global deflection mm | Candidate minimum FoS | >=2 |",
              "|---|---|---|---|---|"]
    for name, product in mapdl["products"].items():
        for case in product["shock"]:
            fos = case["candidate_factor_of_safety_min"]
            lines.append(f"| {name} / {case['direction']} | {case['peak_element_average_von_mises_pa']/1e6:.6f} | "
                         f"{1000*case['peak_global_displacement_m']:.6f} | {fos:.6f} | {'candidate only' if fos >= 2 else '**FAIL**'} |")
    lines += ["", "Large lateral glasses response and candidate stress above provisional TR90 yield exceed "
              "linear small-deflection qualification validity. They identify risk, not a validated fracture or "
              "permanent-set prediction. Global displacement does not verify the +/-0.05 mm coupler relative datum.", "",
              "| Uniform ambient thermal-strain screen | Native element-max VM MPa | Global deflection mm | Candidate FoS |",
              "|---|---|---|---|"]
    for name, product in mapdl["products"].items():
        s = product["ambient_static"]
        lines.append(f"| {name} | {s['peak_native_element_max_vm_pa']/1e6:.6f} | {1000*s['peak_global_displacement_m']:.6f} | {s['candidate_factor_of_safety_min']:.6f} |")
    forces = ", ".join(f"{value:.8f}" for value in mapdl["products"]["pod"]["bolt_axial_force_n"])
    lines += ["", f"Solved equivalent pod bolt axial forces N: **{forces}**; not replaced with nominal target values.", "",
              f"The inherited limited pod/mount/strap diagnostic remains separate: minimum FoS "
              f"**{mapdl['legacy_diagnostic']['factor_of_safety_min']:.8f} <2**, governing released-base ASA path. "
              "Full-model independent secondary-tether qualification remains open.", "",
              "**Full-assembly acceptance stays OPEN** for >1000 Hz PSD extension, exact hybrid PCB/BGA stackup "
              "and fatigue acceptance, qualified materials/joints/mesh, coupler datum, 50 g and independent retention. "
              "No zero-yield, solder-life, fracture or healing claim. "
              "[MAPDL evidence](../mechanical/ansys/run10e/outputs/mapdl_summary.json) lists every selected native phase.", "",
              "## Verification", "",
              f"Unfiltered pytest: **{counts['passed']} passed, {counts['failed']} failed, {counts['errors']} errors, "
              f"{counts['skipped']} skipped** ({counts['total']} total). Blocked gates are real failures, never "
              f"skips/xfails. Nonrelease failures: **{len(verification['nonrelease_test_failures'])}**.", "",
              "| Check | Exit code | Result |", "|---|---|---|"]
    lines += [f"| {name} | {c['exit_code']} | {'PASS' if c['exit_code'] == 0 else '**FAIL**'} |"
              for name, c in verification["checks"].items()]
    lines += ["", f"Fresh strict C build uses `-Wall -Wextra -Werror -pedantic -UNDEBUG`; CTest {ctest['passed']}/{ctest['total']}. "
              "Pytest uses that C executable through `ROADVISION_C_TEST_EXE`. Mypy excludes generated solver "
              "outputs/build copies only. Strict license/IP-011 firewall: 0 findings. "
              "[Verification JSON](../mechanical/ansys/run10e/outputs/verification.json) retains command/log hashes.", "",
              "Failed tests:", ""]
    lines += [f"- `{name}`" for name in verification["checks"]["pytest"]["failed_test_ids"]]
    if verification["checks"]["pytest"].get("skipped_tests"):
        lines += ["", "Upstream nonrelease platform skips (no native release gate is skipped):", ""]
        lines += [f"- `{entry['test_id']}`: {entry['reason']}"
                  for entry in verification["checks"]["pytest"]["skipped_tests"]]
    if verification["nonrelease_test_failures"]:
        lines += ["", "The Windows account lacks SeCreateSymbolicLinkPrivilege; two upstream symlink "
                  "rejection fixtures fail with WinError 1314 before reaching their validators. This is an "
                  "environment blocker, retained as a failure. The reviewed notebook hash was preserved by "
                  "restoring exact committed bytes after Windows line-ending conversion; its review pin was unchanged."]
    lines += ["", "Strict SpaceClaim proof verifies original local native execution/export hashes. A machine/CI "
              "without those ignored files will fail native-proof checks; summaries alone do not recreate proof.", "",
              "## SHA-256 and retained artifacts", "",
              "Native databases, meshes, projects, case/data and solver results remain ignored under `build/run10e/`. "
              "Raw logs remain local; summaries publish hashes without workstation/license identifiers. "
              "Only scripts, lightweight JSON/CSV/PNG and compact STEP are committed. "
              "[Complete ledger](../mechanical/ansys/run10e/outputs/native_artifacts.sha256.json) includes selected "
              "results and unsuccessful setup logs.", "", "| Key artifact | SHA-256 |", "|---|---|"]
    for name in ("inventory.json", "inputs.sha256.json", "mapdl_summary.json", "fluent_summary.json", "verification.json",
                 "full_glasses_screening.sha256.json", "full_pod_screening.sha256.json", "native_artifacts.sha256.json"):
        lines.append(f"| `mechanical/ansys/run10e/outputs/{name}` | `{sha(OUT / name)}` |")
    for name, digest in cad["local_native_exports_sha256"].items():
        if name.endswith((".scdocx", ".step")):
            lines.append(f"| `{cad['native_work_local_only']}/{name}` | `{digest}` |")
    for name, entry in native["artifacts"].items():
        if name.endswith(("modal.out", "modal.mode", "thermal.out", "thermal.rst", "pod.cas.h5", "pod.dat.h5")):
            lines.append(f"| `{name}` | `{entry['sha256']}` |")
    lines += ["", "## Physical gates", ""]
    lines += [f"- {name}: `{value}`" for name, value in PHYSICAL.items()]
    lines += ["", "## Reproduction and review", "", "Use new isolated work directories and the recorded v261 executables. "
              "The supplied `prepare_inputs`, SpaceClaim `run10e`, `run_fluent`, `mesh_cad`, `pod_screen`, "
              "`export_screening_mesh`, `full_screening`, `dynamics` and `post_screening` modules expose CLI arguments. "
              "Selected directory names are recorded in MAPDL JSON and `screening_report.SELECTED`. After native runs:", "",
              "```powershell", "python -m mechanical.ansys.run10e.screening_report",
              "python -m mechanical.ansys.run10e.collect_native --cad-work build/run10e/spaceclaim_10",
              f"python -m mechanical.ansys.run10e.verify --work build/run10e/verification_NEW --firmware {verification['firmware']['build_directory_local_only']}",
              "python -m mechanical.ansys.run10e.write_report", "python -m mechanical.ansys.run10e.audit", "```", "",
              "Collectors require actual native files and do not synthesize missing results. Verification exits "
              "nonzero while release gates fail. Source snapshots/decks are hashed in the local ledger.", "",
              "References: [ISO 16750-3:2012 preview, Table 7](https://cdn.standards.iteh.ai/samples/58049/7b18ead72b7f4b4e97f72f4b8fd8d185/ISO-16750-3-2012.pdf), "
              "[TI AWR2944 datasheet](https://www.ti.com/lit/ds/symlink/awr2944.pdf), "
              "[ANSYS 2026 R1 PSD statistics/result organization](https://ansyshelp.ansys.com/public/Views/Secured/corp/v261/en/ans_str/Hlp_G_STR6_8.html), "
              "[SED component requirement](https://ansyshelp.ansys.com/public/Views/Secured/corp/v261/en/ans_cmd/Hlp_C_SED.html).", "",
              "Sign out of GitHub on this shared college PC after reviewing the draft PR.", ""]
    path = ROOT / "docs/RUN_10E_COLLEGE_WORKBENCH_VERIFICATION.md"
    path.write_text("\n".join(lines), encoding="utf8", newline="\n")
    print(path)


if __name__ == "__main__":
    main()
