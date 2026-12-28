# RoadVision · College desktop Run 9B

**PENDING_COLLEGE_DESKTOP_EXECUTION** · **PHYSICAL_GATE_OPEN**

Copy this entire directory to a writable local folder. Keep its tree intact. Use the college's licensed Windows installation with Fluent 3ddp and its built-in C compiler, MAPDL, HFSS with embedded IronPython, and Fusion 360. The scripts neither install packages nor submit files. Keep the machine awake and review each solver transcript. No repository, Git checkout or separate Python environment is required on the desktop.

## Procedure

1. Open PowerShell in this directory. Verify the input manifest before running any solver.

~~~powershell
(Get-Content .\manifest.json -Raw | ConvertFrom-Json).files.PSObject.Properties | ForEach-Object {
    if ((Get-FileHash -LiteralPath $_.Name -Algorithm SHA256).Hash -ne $_.Value) {throw $_.Name}
}
.\run_ansys_fluent_thermal.ps1
.\run_ansys_mapdl_fea.ps1
.\run_ansys_hfss_radome.ps1
~~~

Each launcher resolves the application on PATH or under standard installation roots. A nonstandard location can be supplied with -Exe followed by the quoted path. Never overwrite earlier results. Archive the corresponding result subfolder before a repeat.

2. Fluent reads the included SI hexahedral mesh, defines AZ91D and TR90, loads thermal_profiles.c and uses the expanded journal. This is a reduced coupled coupon at 311.15 K with 0.5625 W across 4.2e-6 m³, 0.5 m/s assumed inlet velocity and insulating exterior walls. Verify the interface shadows and coupling, energy source, inlet profile, mesh check, residuals and energy balance. Compare the skin-contact maximum in K with 41 °C after adding 0.30 °C uncertainty. Fluent prompt sequences and compiler selections can differ by release. Stop on prompts, missing hooks or incomplete convergence. Keep console.log, the case/data and skin-38C_5625.txt.

3. MAPDL writes fit_metrics.csv (head width in mm, clamp N, estimated pressure Pa, peak stress Pa, displacement m), fit_modal.csv (unloaded beam Hz) and mount_metrics.csv (case 1 aerodynamic, 2 equivalent vibration, 3 equivalent drop, path 1 key or 2 lug, peak stress Pa, maximum displacement m, drag N, axial N). Preserve the complete tables. The linear beam and isolated lugs cannot establish assembly yield, retention safety factor or permanent set.

4. Confirm `wall_mm`, `gap_mm` and `plane_mm` in `rf/radome.py` against `rf/hfss_radome_params.yaml` before solving. Preserve the bundle manifest with the results. A 2 mm reference run and a tuned window are different geometries. HFSS creates four TEM guide models, exports scattering values in dB at 77, 78, 79, 80 and 81 GHz and compares them with the available laptop table. Check pass convergence, mode polarization, mesh, material properties and reference planes in RoadVision.aedt. The reference filename in comparison.csv identifies native openEMS or an independent 1-D Yee fallback. Review dry S11 ≤ −10 dB and two-way loss ≤ 1.5 dB. Preserve out-of-limit results.

5. In Fusion 360 use Utilities → Scripts and Add-Ins → Scripts → Add from local device. Select each subfolder under fusion360 containing a matching script and manifest. Run build_glasses_arch_c_fusion360 then build_exterior_pod_fusion360. The supplied wrappers export glasses.step, pod.step and their JSON body volumes and budget-weighted masses automatically into results_from_college_desktop/fusion360. For a manual cross-check use File → Export → STEP and Inspect → Properties for each body. Record volume in cm³, multiply by the material density in budget.json and add allocated payloads once. Default document materials do not encode the mass budget. The reference totals are 38.50 g and 302.83 g.

6. Copy the entire results_from_college_desktop directory to the laptop repository at build/college_desktop_run9b/results_from_college_desktop. From the repository root run the following.

~~~powershell
python -m validation.virtual_lab.ingest_college_desktop_results build/college_desktop_run9b/results_from_college_desktop
~~~

The importer rejects missing files, incompatible tables, nonfinite values, duplicate cases and mass inconsistencies. It retains design misses and hashes for independent review. It does not execute any returned file. A complete import cannot close a physical gate.
