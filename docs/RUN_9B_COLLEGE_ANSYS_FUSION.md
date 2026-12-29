# Run 9B college desktop exit report

2026-12-29 · `feat/run9b-college-ansys-fusion` · **DESIGN_ACCEPTANCE_NOT_MET**

The native runs produced useful failure evidence. They do not establish an
Architecture C sign-off. Hardware, EMC, optical laboratory and BIS/WPC gates
remain **PHYSICAL_GATE_OPEN**.

| Workflow | Native execution / availability | Design disposition |
| --- | --- | --- |
| Fluent | **NATIVE_SOLVER_FAIL**: three power cases executed; steady convergence failed | Accepted steady temperatures and Run 8 correlation remain unset |
| MAPDL | **NATIVE_SOLVER_PASS**: both original coupons and the repaired assembly completed with zero solver warnings/errors | Secondary-only assembly FoS **1.01636 < 2.0**; complete glasses yield/modal and permanent-set evidence remain open |
| HFSS | **BLOCKED_SOLVER_UNAVAILABLE** | No HFSS sweep, project, S-parameters, wet attenuation or installed EIRP verification |
| Fusion | **BLOCKED_AUTHENTICATION** | No native CAD mass, CoG, clearance, STEP or render acceptance |

The checkout is `D:\roadvision-ai-pro`, based on `origin/main`
`74f82cc89dd44daae6b9200baa5c4a62ac4ea0ac`. The laptop branch was fetched for
reference. Architecture C, D1–D6, the commercial policy and IP-011 are unchanged.
RDD2022 and N-RDD2024 remain blocked from commercial paths. No openEMS source
or result file was edited.

The older results and raw native records remain in `D:\roadvison`. This run
also preserves the previous tracked thermal/structural summaries in each
subsystem's ignored `outputs/prior_tracked_run9b` folder.

## Inputs and installed software

The current repository's desktop packager generated a fresh local bundle in
`mechanical/ansys/thermal_cfd/outputs/desktop_run9b`. **All 26 current input
files match its SHA-256 manifest**. This is the current GitHub revision's
bundle, rather than a claim that the older 24-file transfer was received.
The immutable manifest and generated mesh remain local; the complete
[verification table](../mechanical/ansys/thermal_cfd/outputs/run9b_manifest_verification.json)
is committed.

| Software | Exact installed identification |
| --- | --- |
| Fluent | ANSYS Fluent 2026 R1, **26.1.0**, Build Id **10262**, build 2026-02-02 |
| MAPDL | ANSYS Mechanical Enterprise Academic Research, **2026 R1 / Build 26.1 / UP20260202** |
| HFSS/AEDT | No `ansysedt.exe` found in the inventoried installation roots |
| Autodesk Fusion | Executable product/file version **2703.1.20** |

The [inventory](../mechanical/ansys/college_desktop_solver_inventory.json)
records executable paths, stale v251 environment entries, search roots and
workflow dispositions. The inventory probe now reads evidence without
overwriting native reports with the earlier missing-input snapshot.

## Fluent thermal CFD

The supplied PowerShell launcher was invoked with the installed executable's
full path. Its process did not produce a usable transcript or progress and was
stopped; its work directory was retained. Recovery used **native Fluent** through
`ansys-fluent-core 0.45.1`, without an analytical substitute.

The repository U-frame mesh imported successfully: **6,528 cells**, **8,085
input nodes**, positive minimum cell volume **5.25e-8 m³**. Fluent created the
wall/shadow pairs. All **seven** interfaces were checked as coupled, including
both sides of each interface. Both split temple contact patches and the nose
patch were included in the maximum-temperature report.

The supplied `thermal_profiles.c` compiled with Fluent's built-in compiler and
loaded `cabin_k::libudf` and `brow_generation::libudf`. The compiler issued
Visual Studio discovery warnings, but both native UDF libraries built and loaded.
Material values match the YAML: AZ91D 72 W/(m K), TR90 0.20 W/(m K), with their
specified density and heat capacity. The inlet was 311.15 K and 0.5 m/s. Native
reports verified the **4.2e-6 m³** source volume and integrated power.

The initial coupled-flow attempt ran 1,000 iterations. The preserved recovery
used SIMPLE, reduced relaxation and first-order upwind momentum, with another
9,000 iterations at 0.5625 W. Each power endpoint then ran 1,000 iterations.
The boundary physics and source distribution were retained.

**The following are unconverged diagnostics, not accepted steady temperatures.**
The upper value includes 0.30 °C uncertainty.

| Power W | Raw skin max °C | Diagnostic upper °C | Raw brow/PCB max °C | Final continuity residual | Energy imbalance |
| --- | --- | --- | --- | --- | --- |
| 0.5000 | 53.00497 | 53.30497 | 53.01168 | 0.009714 | 2.68849% |
| 0.5625 | 54.47463 | 54.77463 | 54.48224 | 0.004632 | 0.03616% |
| 0.6500 | 56.24008 | 56.54008 | 56.24905 | 0.008852 | 4.18879% |

Every case exceeds the continuity criterion of 0.001. All energy residuals
were below 1e-6, but the endpoints also fail the net energy imbalance check of
less than 1% of active power. The canonical accepted `T_skin_max_c`,
`T_brow_max_c`, burn margin and Run 8 correlation therefore remain **null**.
The diagnostic field gives no support for the 41.0 °C target. The analytical
41.00 °C bound is retained separately; its 0.65 W screen remains 41.42 °C.

Committed outputs:

- [Thermal summary](../mechanical/ansys/thermal_cfd/outputs/fluent_thermal_summary.json)
- [Residual samples](../mechanical/ansys/thermal_cfd/outputs/fluent_residuals.csv)
- [Actual native skin facets, marked UNCONVERGED](../mechanical/ansys/thermal_cfd/outputs/fluent_skin_temp_contour.png)
- [Exported facet geometry and temperatures](../mechanical/ansys/thermal_cfd/outputs/fluent_skin_faces.json)

Local raw records are in
`mechanical/ansys/thermal_cfd/outputs/f01`: `console.log`,
`skin-38C_5625.txt`, the corresponding 5000/6500 skin, brow and flux reports,
and `result-38C_*.cas.h5` / `result-38C_*.dat.h5`.
The initial unconverged case/data and iteration-3000 report checkpoint were
preserved. The PNG uses the exported facet values without interpolating over
the noncontact space. The native runner is
[run9b_fluent_native.py](../mechanical/ansys/thermal_cfd/run9b_fluent_native.py);
use a fresh `--work-dir` and pass the installed Fluent path with `--exe`.

This is a coarse surrogate with adiabatic skin patches, assumed airflow and no
mesh/domain convergence, radiation, solar load, tissue coupling or transient
validation. A reviewed flow/domain treatment is required before accepting
steady thermal metrics.

## MAPDL structural FEA

The repository launcher completed both inherited coupon macros with zero solver
warnings and errors. It wrote `fit.csv`, `fit_metrics.csv`, `fit_modal.csv` and
`mount_metrics.csv`. The current macros use the latter three detailed tables;
`mount_metrics.csv` is the current mount-result filename.

The glasses coupon produced **1.21802 N per temple**, **8.19282 MPa peak nodal
averaged TR90 stress**, **13.0041 mm maximum displacement**, and **57.9994 Hz**
first unloaded cantilever mode. These values do not describe a complete glasses
assembly or AZ91D brow stress. The fit coupon is linear despite its large imposed
displacement. No zero-plastic-yielding claim is made.

The additional `pod_mount_120kmh_full_assembly.mac` initially failed: a linear
solve returned CNVG=0, its return did not terminate the top-level input, and the
second load set was unavailable. The reserved-like `MID` parameter also generated
warnings. That run is retained in `outputs/native_assembly_run9b` and rejected.

The owned macro now uses `matid`, geometric nonlinearity, automatic substeps and
a process exit before the fallback return on nonconvergence. The retry completed
both independent load paths with **zero warnings and zero errors**. Its original
geometry, load definitions and provisional strength inputs were retained.

| Assembly load path | Governing material | Native peak stress | Screening yield input | Minimum FoS | Target |
| --- | --- | --- | --- | --- | --- |
| Primary base/key, bolt contraction preload | ASA shell | 2.09921 MPa | 25 MPa | **11.90925** | Passes numerical screen |
| Released primary, secondary strap only | ASA shell | 24.59760 MPa | 25 MPa | **1.01636** | **FAIL: below 2.0** |
| Secondary strap material | 304 steel strap | 123.09192 MPa | 205 MPa | **1.66542** | **FAIL: below 2.0** |

The assembly applies 120 km/h aerodynamics plus the inherited equivalent road
vibration load. It uses ideal shared-node bonding, a taut strap and provisional
material allowables. Slip, opening, proof-qualified fasteners, strap slack,
plastic material response and permanent set remain unverified.

- [Structural summary and provenance](../mechanical/ansys/structural_fea/outputs/mapdl_fea_summary.json)
- [All assembly FoS values](../mechanical/ansys/structural_fea/outputs/mapdl_assembly_fos.csv)
- [FoS plot with failed secondary materials](../mechanical/ansys/structural_fea/outputs/pod_mount_120kmh_fos.png)
- [Native secondary-path stress contour](../mechanical/ansys/structural_fea/outputs/pod_mount_120kmh_assembly_stress.png)
- [Glasses coupon stress contour](../mechanical/ansys/structural_fea/outputs/glasses_von_mises.png)

Local coupon transcripts are under
`mechanical/ansys/thermal_cfd/outputs/desktop_run9b/results_from_college_desktop/mapdl`.
The accepted assembly execution transcript, result/database files and original
FoS table are in
`mechanical/ansys/structural_fea/outputs/native_assembly_run9b_retry1`.
[summarize_resumed_run9b.py](../mechanical/ansys/structural_fea/summarize_resumed_run9b.py)
checks the native transcripts before exporting the compact evidence.

## HFSS and Fusion blockers

HFSS launcher output: **“Missing licensed college installation of ansysedt.exe.
Supply -Exe with the full path.”** No AEDT executable was found in the searched
installation roots. No project, convergence history, `radome.csv` or
`comparison.csv` was produced. The current repository's 1.10 mm wall / 1.90 mm gap
is an inherited TEM candidate, not an HFSS-verified optimum. No HFSS optimum was
propagated to CAD. The dry/wet RF targets and installed EIRP remain unverified.
The 35.23 dBm average baseline alone cannot establish peak or installed EIRP.
The [HFSS summary](../mechanical/ansys/rf_hfss_openems/outputs/hfss_radome_summary.json)
retains null native results; the 289-row sweep CSV is explicitly an unexecuted plan.

Fusion 2703.1.20 requires Autodesk authentication. The user confirmed sign-in
was unavailable. A later launch did not expose a design workspace, so neither
builder was represented as executed. The
[Fusion report](../mechanical/cad/fusion360/outputs/fusion360_mass_cog_report.json)
retains null measured properties and reference masses only. STEP and CAD render
exports remain unavailable.

Manual continuation: open Fusion, click **Sign In**, complete Autodesk
authentication, then choose **Utilities → Scripts and Add-Ins → Scripts → Add
from local device**. Select the matching script subfolders under the verified
bundle's `fusion360` directory. Run `build_glasses_arch_c_fusion360`, then
`build_exterior_pod_fusion360`. Inspect the exported JSON/STEP files and keep only
STEP files strictly below 10 MB. The wrappers calculate CAD-volume-based masses
with budget densities and allocated payloads; default document materials are not
the specified mass budget. Native CoG and clearances still require verification.

## Verification and delivery

| Check | Observed result |
| --- | --- |
| Full `pytest -q` | **659 passed, 7 failed** |
| Run 9B evidence/guard tests | **35 passed, 0 failed** within the full run |
| Native CTest | **2 passed, 0 failed** |
| `ruff check .` | **0 errors** |
| `mypy --exclude-gitignore` | **0 errors, 150 source files** |
| Strict license firewall | **PASS, 0 findings** |
| Whitespace, ownership and staged artifact checks | Recorded in the verification JSON below |

Four failures are the deliberately strict native release gates. Three are the
older cross-solver snapshot tests, which still require Fluent's obsolete
`BLOCKED_MISSING_INPUT` disposition. New native failure evidence is not relabeled
as missing input to satisfy that snapshot. Updating its validator/tests is outside
Run 9B's permitted ownership. No release gate was skipped or weakened.

The source type check excludes Git-ignored generated solver copies. Unfiltered
`mypy` also scans the generated HFSS IronPython script and reports eight SDK/runtime
typing errors there; the checked repository sources pass with
`--exclude-gitignore`.

[Machine-readable exit checks](../mechanical/ansys/thermal_cfd/outputs/run9b_verification.json)
record the commands, counts and final staging audit. Only owned scripts/macros and
compact JSON/CSV/PNG evidence are staged. Native case/data, meshes, result/database
files, UDF binaries and complete solver logs remain Git-ignored. No staged file
may exceed 50 MB; STEP exports must be strictly below 10 MB.

Delivery is an evidence branch, not a successful design release. Sign out of
GitHub on the shared college PC after reviewing the pushed branch.
