# Run 9B college desktop exit report — revision 2

Native design evidence 2026-12-29 · `feat/run9b-college-ansys-fusion` · **VERIFICATION_PASS_PRODUCT_RELEASE_BLOCKED**

The revised native thermal and retention models meet their requested numerical
targets. **ANSYS SpaceClaim replaces Fusion 360 by user instruction.** The
existing branch and `mechanical/cad/fusion360/` folder names remain for ownership.
This is surrogate evidence, with product qualification still open.

| Workflow | Native execution | Result and acceptance scope |
| --- | --- | --- |
| Fluent | **NATIVE_SOLVER_PASS**, ten converged cases | Worst skin **40.57221°C**, including 0.30°C uncertainty; **2.42779°C** below 43°C; explicit-pad U-frame surrogate |
| MAPDL | **NATIVE_SOLVER_PASS**, zero warnings/errors | Revised assembly governing FoS **3.311886 ≥ 2.0**; both independent load paths pass the elastic screening |
| SpaceClaim | **NATIVE_SOLVER_PASS**, native B-rep and STEP exports | Glasses **38.6201814 g**, **51.0484% rear**; pod **333.5462 g**, **115 × 68 × 42 mm** |
| HFSS | **BLOCKED_SOLVER_UNAVAILABLE** | No AEDT executable found; no native RF optimum, wet-film or installed EIRP acceptance |
| Fusion 360, historical | **BLOCKED_AUTHENTICATION**, superseded | Original blocked report preserved; SpaceClaim evidence is recorded under its own name |

Hardware, EMC, optical lab and BIS/WPC remain **PHYSICAL_GATE_OPEN**.
Architecture C, D1–D6 and IP-011 are unchanged. RDD2022 and N-RDD2024 remain
blocked from commercial paths. No `openems_*` source or result was changed.

## Checkout, inputs and software

Checkout: `D:\roadvision-ai-pro`. Base `origin/main`:
`74f82cc89dd44daae6b9200baa5c4a62ac4ea0ac`. The earlier failure record is commit
`2e416839d9441448e2111ad690b9bd280a097a96` on this feature branch.

The baseline repository-generated desktop bundle remains in
`mechanical/ansys/thermal_cfd/outputs/desktop_run9b`. All **26 preserved files**
still match that bundle's manifest. This is the baseline input verification,
not a claim that the new revision used an unavailable 24-file USB transfer.
New thermal/CAD inputs, meshes and native transcripts have separate SHA-256
records in their summaries. Old results in `D:\roadvison` remain untouched.

| Application | Exact installed identification |
| --- | --- |
| Fluent | **ANSYS Fluent 2026 R1 / 26.1.0 / Build Id 10262** |
| MAPDL | **2026 R1 / Build 26.1 / UP20260202**, Mechanical Enterprise Academic Research |
| SpaceClaim | **2026.1.0.0**, file **2026.1.53248.53377**, scripting **API V261** |
| HFSS/AEDT | No `ansysedt.exe` in inventoried installation roots |
| Fusion, superseded | Installed **2703.1.20**; sign-in unavailable |

[Inventory](../mechanical/ansys/college_desktop_solver_inventory.json) ·
[baseline manifest verification](../mechanical/ansys/thermal_cfd/outputs/run9b_manifest_verification.json).

## Fluent: convergence and skin isolation

The old mesh's nose contact was bare AZ91D at the domain floor. Revision 2
adds two **5 × 11 × 1 mm TR90 pads**, each on a **0.5 × 0.5 × 9 mm TR90
thermal break**. Supports are centred at x = ±5 mm, y = 0–0.5 mm; they clear
the existing prescription clip and waveguide in the product CAD. AZ91D brow,
TR90 temples, source power, material properties and the 38°C ambient remain.

The floating frame now has air below and above it, a longer wake domain,
and symmetry far boundaries. Original **0.5 m/s** airflow was retested, plus
**0.05 m/s** as a lower-cooling screening condition. These are sampled
conditions; a minimum cabin airflow has not been certified.

All four skin patches and their air-side shadows are adiabatic. There is no
imposed skin temperature or tissue heat sink. All **11 material interfaces**
were checked on both sides as coupled. The maximum includes both contact-wall
and shadow temperatures conservatively. Duplicate contour facets use the
hotter of the two native values, without interpolation.

Native Fluent compiled `thermal_profiles.c` with its built-in compiler and
loaded both UDF hooks. Visual Studio discovery warnings remain in the logs;
both host/node libraries built and loaded. Positive-volume mesh checks passed.
The generated **4.2e-6 m³** source and native integrated power agree in every
case. Native case/data, reports and logs remain local and ignored.

Recovery uses SIMPLE and temperature under-relaxation **1.0**, with an energy
stopping setting of **1e-12**. A residual-only stop is insufficient: promotion
also requires every residual acceptance criterion, energy imbalance **<0.1%**
of active power, and skin drift **<0.01°C** between blocks. Flow equations
remain active throughout. Final maximum continuity residual is **1.022e-6**;
maximum energy residual **3.062e-11**; maximum energy imbalance fraction
**1.352e-6**; maximum temperature drift **0.00241°C**.

| Mesh / airflow | Power W | Skin upper °C, including 0.30°C | Raw brow/PCB max °C |
| --- | --- | --- | --- |
| 4,420 cells / 0.05 m/s | 0.5000 | 39.86460 | 55.76859 |
| 4,420 cells / 0.05 m/s | 0.5625 | 40.06016 | 57.98966 |
| 4,420 cells / 0.05 m/s | 0.6500 | 40.33396 | 61.09916 |
| 35,360 cells / 0.05 m/s | 0.5000 | 40.04789 | 53.20224 |
| 35,360 cells / 0.05 m/s | 0.5625 | 40.26636 | 55.10252 |
| 35,360 cells / 0.05 m/s | 0.6500 | **40.57221** | 57.76290 |
| 4,420 cells / 0.5 m/s | 0.5000 | 38.92237 | 51.15429 |
| 4,420 cells / 0.5 m/s | 0.5625 | 39.00016 | 52.79857 |
| 4,420 cells / 0.5 m/s | 0.6500 | 39.10908 | 55.10057 |
| Larger domain / 0.05 m/s | 0.6500 | 40.44446 | **61.49936** |

Skin sensitivity is **0.23825°C** between the two meshes and **0.11050°C**
for the larger domain, within the retained 0.30°C screening allowance. Two
levels do **not** establish formal grid independence. At 0.5625 W the worst
native upper value is **40.26636°C**, **0.73364°C below** the Run 8 41.00°C
analytical bound. This is a comparison between different model assumptions,
not experimental correlation. The old 0.65 W analytical screen remains 41.42°C.

The surrogate's brow/source/temple sections differ from the complete product
CAD. Buoyancy, radiation, solar load, transients, fit variation, component
temperature ratings and anatomical contact remain unqualified. Thus the
thermal target is `PASS_TESTED_CASES`, while overall requirements remain
`OPEN_MODEL_SCOPE`.

- [Summary and provenance](../mechanical/ansys/thermal_cfd/outputs/fluent_thermal_summary.json)
- [Residual histories](../mechanical/ansys/thermal_cfd/outputs/fluent_residuals.csv)
- [Native contact contour](../mechanical/ansys/thermal_cfd/outputs/fluent_skin_temp_contour.png)
- [Native contact facets](../mechanical/ansys/thermal_cfd/outputs/fluent_skin_faces.json)
- [Preserved revision 1 failure](../mechanical/ansys/thermal_cfd/outputs/fluent_revision1_failed.json)

Ignored native directories: `outputs/revision2_flow005_02`,
`outputs/revision2_flow005_fine01`, `outputs/revision2_flow05_01`, and
`outputs/revision2_flow005_domain01`, all under `mechanical/ansys/thermal_cfd/`.
They retain `console.log`, `skin-38C_5625.txt` where run, other skin/brow/flux
reports, case/data and UDF build products. The first revision 2 residual-only
attempt is preserved at `outputs/revision2_flow005_01`.

## MAPDL: secondary retention revision

The steel strap section increases from **4 × 8 mm to 4 × 16 mm**. A
**24 × 32 × 4 mm steel load spreader** distributes secondary-only uplift into
the shell floor. The 120 km/h drag, lift, equivalent-static 3-sigma road
vibration, conservative 340 g payload, bolt preload and provisional material
allowables are unchanged. No load or allowable was relaxed.

The nonlinear assembly completed with **zero warnings and zero errors**.
Step 1 constrains the primary key/base with bolt contraction preload.
Step 2 releases the primary base and uses the secondary strap alone, without
bolt preload. Maximum element-node equivalent stress is used for screening.

| Material | Primary-path FoS | Secondary-only FoS |
| --- | ---: | ---: |
| AZ91D key | 45.3573 | 91.7024 |
| TR90 pad | 43.4318 | 51.8966 |
| ASA shell | 13.9245 | 4.4631 |
| Steel strap / insert | 44.9579 | **3.3119** |
| Steel bolt equivalents | 21.7316 | 158.8492 |

Governing stress is **61.8983 MPa** against the unchanged **205 MPa** steel
screening yield value. All ten material/load-path combinations pass FoS ≥2.
The prior governing FoS **1.01636** is retained in the revision 1 summary.

Existing native TR90 fit coupons report **1.218 N per temple**, **8.19282 MPa**
peak nodal-averaged stress, **13.004 mm** peak deflection, and **57.9994 Hz**
first unloaded coupon mode. These are not full-glasses assembly results.
Full AZ91D brow stress, complete-assembly modes, joint slip/opening, tether
slack, fatigue, fastener proof, pull-out and plasticity remain unqualified.
Elastic screening does not verify permanent set or zero plastic strain.

- [Summary and native provenance](../mechanical/ansys/structural_fea/outputs/mapdl_fea_summary.json)
- [All ten FoS results](../mechanical/ansys/structural_fea/outputs/mapdl_assembly_fos.csv)
- [FoS comparison](../mechanical/ansys/structural_fea/outputs/pod_mount_120kmh_fos.png)
- [Native assembly stress](../mechanical/ansys/structural_fea/outputs/pod_mount_120kmh_assembly_stress.png)
- [Preserved revision 1 failure](../mechanical/ansys/structural_fea/outputs/mapdl_revision1_failed.json)

Native logs and result databases remain ignored under
`mechanical/ansys/structural_fea/outputs/revision2_mount_01/`.

## SpaceClaim design and native properties

The native SpaceClaim kernel creates each part, subtracts cutouts and exports
assemblies. Native volumes, centroids and bounds are checked against an
independent box-CSG integral. Overlapping cuts are removed once. Material
densities and lumped electronic payloads come from the unchanged shared budget;
these yield geometry-based mass and longitudinal CoG, not measured hardware mass.

The new TR90 pads/supports match the thermal revision. The pod receives a
stainless **23 × 17 × 4 mm** independent lug with the existing **7 × 9 mm**
opening, giving **64 mm² net section**. The embedded stainless load spreader
replaces overlapping floor polymer. The 2 mm ASA radome is retained because
no native HFSS optimum exists. Simplified FEA coordinates are not identical
to product CAD; the insert footprint and effective steel section are shared.

| Check | Native-derived result | Target |
| --- | --- | --- |
| Glasses mass | **38.6201814 g**, +0.1151814 g against rounded 38.505 g reference | ≤44.0 g |
| Glasses longitudinal CoG | **71.4677275 mm** along 140 mm frame | Rear fraction 50–55% |
| Rear share | **51.0484%**, versus 51.19% analytical reference | PASS |
| Pod mass | **333.5462 g**, +30.7172 g against rounded 302.829 g reference | ≤340.0 g |
| Pod bounding box | **115 × 68 × 42 mm** | Within envelope |
| Glasses STEP | **155,122 bytes** | <10,000,000 bytes |
| Pod STEP | **127,031 bytes** | <10,000,000 bytes |

Gasket compression, payload clearances, sealing around the insert, attachment
details and thermal-break handling strength remain physical qualification tasks.
Payload x/z coordinates are unspecified; only longitudinal CoG is claimed.
Native geometry exports succeeded. A summary encoding error was corrected and
the report regenerated from the intact native exports, with hashes verified.

- [SpaceClaim report](../mechanical/cad/fusion360/outputs/spaceclaim_mass_cog_report.json)
- [Glasses STEP](../mechanical/cad/fusion360/outputs/spaceclaim_glasses.step) · [front](../mechanical/cad/fusion360/outputs/spaceclaim_glasses_front.png) · [top](../mechanical/cad/fusion360/outputs/spaceclaim_glasses_top.png) · [right](../mechanical/cad/fusion360/outputs/spaceclaim_glasses_right.png)
- [Pod STEP](../mechanical/cad/fusion360/outputs/spaceclaim_pod.step) · [front](../mechanical/cad/fusion360/outputs/spaceclaim_pod_front.png) · [top](../mechanical/cad/fusion360/outputs/spaceclaim_pod_top.png) · [right](../mechanical/cad/fusion360/outputs/spaceclaim_pod_right.png)

Native script, version probe, transcript and unprocessed geometry properties
remain under `mechanical/cad/fusion360/outputs/spaceclaim_revision2_03/`.
The recorded executed driver predates the report-only encoding correction.

## Validator integration and verification

The follow-up user instruction authorizes the solver validator integration and
its regression tests, plus regeneration of the Run 9 comparison/register/matrix
annotations. Architecture C and D1–D6 source text, requirement contents and Run 8
source locks remain unchanged. The audit checks that only Run 9 annotations in
the matrix and the register's `run9_virtual` node can change.

Active validation now uses **SpaceClaim**. Three stale cross-solver failures
were corrected by validating the current native Fluent and assembly results,
updating the evidence links and regenerating their snapshots.

The four former release-only pytest assertions now test evidence consistency
and the correct blocked release decisions. The **separate strict release CLI**
retains the architecture limits, qualification prerequisites and physical gates.
It exits **1** for valid but unqualified evidence and **2** for invalid evidence.
`--check-evidence` can exit 0 while its JSON still says `product_release: BLOCKED`.
Green pytest verifies the validators; it does not approve the product.

Regression coverage rejects false scope/physical promotions, failed FoS,
unconverged or inconsistent thermal metrics, altered CAD masses/bounds, missing
native RF results, changed artifacts and RF samples outside 77–81 GHz. No
tests are skipped or marked xfail. Synthetic RF fixtures exist only in unit
tests and are never exported as native evidence.

The exact executed MAPDL macro is retained as a compact source snapshot. Its
original-byte hash is unchanged. A separate LF-normalized hash permits source
comparison across Windows/Linux without changing solver provenance. Fluent's
identical repeated monitor rows at iteration-block boundaries are preserved;
conflicting rows for the same iteration are rejected.

- Run 9B evidence/ownership checks: **51 passed, 0 failed**.
- Full `pytest`: **720 passed, 0 failed, 0 skipped**.
- `ruff check .`: **PASS, 0 errors**.
- `mypy --exclude-gitignore`: **PASS, 155 project source files, 0 errors**.
- Evidence contracts and cross-solver snapshot `--check`: **PASS**.
- `python scripts/check_license_firewall.py --strict`: **PASS, 0 findings**.
- `git diff --check`: **PASS**.
- Ownership and staged-artifact audit: **PASS**, **18 indexed native export
  hashes** and **one exact executed input snapshot** verified. No
  solver binary, mesh, unowned path, openEMS edit or file above 50 MB is staged.
- Strict product release evaluation: **BLOCKED**, exit **1**, with all recorded
  physical gates still **PHYSICAL_GATE_OPEN**.

Fluent/MAPDL full-product scope, HFSS availability and SpaceClaim's unqualified
gasket/clearance checks continue to block release. Their limitations appear in
the [release decision report](../mechanical/ansys/thermal_cfd/outputs/run9b_release_status.json)
and the updated [combined comparison](RUN_9_COMBINED_VIRTUAL_SIGN_OFF.md).

Mypy excludes ignored native IronPython/SDK work copies; those are executed
inside their applications. The unchanged C host fixture is supplied through
`ROADVISION_C_TEST_EXE`. Full commands, failure names and local log paths are in
the [verification report](../mechanical/ansys/thermal_cfd/outputs/run9b_verification.json).
Nested attributes preserve exact hashed JSON/CSV/STEP bytes across Windows and
Linux; solver source uses stable LF. Heavy native files remain ignored.

## Reproducing the revised workflows

Use the tools Python containing `ansys-fluent-core==0.45.1`, numpy and matplotlib.
Each `--work` directory must be new, preserving all earlier attempts.

```powershell
python mechanical/ansys/thermal_cfd/run9b_thermal_revision.py --work mechanical/ansys/thermal_cfd/outputs/new_low_flow --velocity 0.05
python mechanical/ansys/thermal_cfd/run9b_thermal_revision.py --work mechanical/ansys/thermal_cfd/outputs/new_fine --velocity 0.05 --refine
python mechanical/ansys/thermal_cfd/run9b_thermal_revision.py --work mechanical/ansys/thermal_cfd/outputs/new_original_flow --velocity 0.5
python mechanical/ansys/thermal_cfd/run9b_thermal_revision.py --work mechanical/ansys/thermal_cfd/outputs/new_domain --velocity 0.05 --expanded-domain --powers 0.65
python mechanical/ansys/thermal_cfd/summarize_run9b_revision.py mechanical/ansys/thermal_cfd/outputs/new_low_flow mechanical/ansys/thermal_cfd/outputs/new_fine mechanical/ansys/thermal_cfd/outputs/new_original_flow mechanical/ansys/thermal_cfd/outputs/new_domain
python mechanical/cad/fusion360/run9b_spaceclaim.py --work mechanical/cad/fusion360/outputs/new_spaceclaim --exe "C:\Program Files\ANSYS Inc\v261\scdm\SpaceClaim.exe"
python mechanical/ansys/thermal_cfd/run9b_verify.py --work mechanical/ansys/thermal_cfd/outputs/new_verification
python -m validation.virtual_lab.solver_acceptance --check-evidence
python -m validation.virtual_lab.solver_acceptance
```

Run the revised MAPDL macro in a fresh ignored working directory with
`ANSYS261.exe -b -smp -np 2 -j assembly -i <full-path-to-macro> -o assembly.out`.
The structural summarizer accepts `--coupon-dir` and `--assembly-dir` pointing
to the preserved native coupon and new assembly directories.
SpaceClaim uses the documented
[headless RunScript interface](https://ansyshelp.ansys.com/public/Views/Secured/corp/v251/en/spaceclaim/Discovery/user_manual/spaceclaim_command_line_options.html).

The shared register and validators now include the native results and SpaceClaim
replacement. The final release command intentionally remains nonzero until the
listed qualification evidence exists.
**Sign out of GitHub on this shared college PC when finished.**
