# College desktop Codex execution prompt • RoadVision AI Pro

Copy everything below the divider into Codex on the licensed college Windows desktop. The prompt is self-contained and can run from the published main branch without the laptop's ignored build folders.

---

Execute the RoadVision AI Pro college Fluent and full-assembly MAPDL work now. Use PowerShell and the actual licensed local ANSYS installation. Produce reviewable solver evidence and push the results to a new GitHub branch for review. Do not change remote settings, force-push, merge to main, or run HFSS, Fusion, training or dataset downloads. Preserve Architecture C, Master Plan v2.0, D1–D6, IP-011 quarantine, existing laptop evidence and prior MAPDL coupon evidence. Keep all hardware, lab, RF, optical, track, BIS and WPC gates PHYSICAL_GATE_OPEN. Include no time or cost estimates. Do not expose credentials, host identifiers or license server details.

## 1. Start from verified main

Use https://github.com/varakalavasanthroy-create/roadvision-ai-pro.git. In an existing clone confirm the remote and run `git status -sb`. Preserve all unrelated work. If dirty, use a separate clean worktree from the fetched origin/main. If absent, clone the repository to a new directory. Stop on authentication failures and request sign-in. Check every native command's exit code, including commands piped to logs. Use these commands in a clean checkout.

~~~powershell
git remote get-url origin
git fetch origin --prune
git switch main
git pull --ff-only origin main
git merge-base --is-ancestor 579958bc8af776050d1d7abe39513a493492e28c HEAD
if ($LASTEXITCODE) { throw 'Baseline ancestry mismatch' }
$base = git rev-parse HEAD
if ($base -ne (git rev-parse origin/main)) { throw 'Local HEAD differs from remote main' }
git switch -c feat/run10-college-fluent-mapdl
~~~

If that branch already exists, inspect it, preserve its work and create a fresh suffixed branch from origin/main when appropriate. Record the exact base and output branch. Read AGENTS.md if present, docs/RUN_10_FINAL_SYNC.md, docs/RUN_9_COMBINED_VIRTUAL_SIGN_OFF.md, mechanical/ansys/thermal_cfd/README_RUN_FLUENT_26_1.md, thermal_boundary_conditions.yaml, generate_fluent_mesh.py, prepost.py, thermal_profiles.c or its generator, mechanical/ansys/structural_fea/pod_mount_120kmh_full_assembly.mac, validation/virtual_lab/test_release_acceptance.py, cross_solver_correlation.py and associated tests. Use current tracked inputs. Never overwrite build/run10/college or treat a laptop archive as current.

Find the installed Fluent 26.1 and MAPDL 2026 R1 binaries using Get-Command and AWP_ROOT261, including fluent\ntbin\win64\fluent.exe and ansys\bin\winx64\ANSYS261.exe. Set $fluent and $mapdl to the actual absolute paths. Record the version banner and solver precision, available compiler and license checkout success. If a solver is missing or blocked, record the exact blocker, keep its gate failing and continue independent work. No emulated results, invented fields or license bypasses.

Prepare a local Python 3.11+ virtual environment with the repository development dependencies, a working CMake C compiler with -Wall -Wextra -Werror, and CTest. Use the commands below in section 5 for the baseline and final checks. Record pre-existing failures separately. Create an empty unique ignored scratch root under build/college-runs/ and save its absolute path as $scratch. Set $root to the checkout root. Hash each native input with Get-FileHash -Algorithm SHA256. Never reuse output files, case data or solver databases from a prior job.

## 2. Fluent conjugate thermal analysis

~~~powershell
python mechanical/ansys/thermal_cfd/generate_fluent_mesh.py --check
if ($LASTEXITCODE) { throw 'Non-reproducible mesh' }
foreach ($case in '38C_5000','38C_5625','38C_6500') {
    $dir = Join-Path $scratch $case
    python mechanical/ansys/thermal_cfd/generate_fluent_mesh.py $dir
    if ($LASTEXITCODE) { throw 'Mesh generation failed' }
    Push-Location $dir
    try {
        & $fluent 3ddp -g -t1 -i "$case.jou" *> "console-$case.log"
        if ($LASTEXITCODE) { throw "Fluent failed for $case" }
    } finally { Pop-Location }
    # Review this case's native transcript and reports before continuing.
}
~~~

Check the generated 6,528-cell mesh, SI scale, positive volumes, material IDs, laminar air, energy enabled, both separate adiabatic skin patches, coupled wall/shadow pairs, backflow temperature, 311.15 K cabin at 0.5 m/s, and zone properties against YAML. Verify the compiled UDF actually loads and hooks the specified profiles. Confirm the 4.2e-6 m³ spreading volume and integrated heat inputs 0.5000, 0.5625 and 0.6500 W. On TUI prompts, unknown commands, stale files, license problems, compile errors, wrong boundary assignments or unconverged iterations, stop that job. Review the 26.1 transcript, correct only the reproducible journal or generator, document the fix, and rerun in fresh directories. Never assume defaults accepted a profile. Do not run unattended past an unexpected prompt.

Require converged stable maxima, energy residual below 1e-6 and absolute net imbalance below 1% of applied load. Export native residual history, heat balance, brow maximum, left and right contact maxima, contours and source-integral evidence. Check refinement and domain-size sensitivity before relying on the coarse surrogate. Record any unresolved limitations. Never substitute the analytical thermal.csv for native data.

For each case take the hotter contact in K minus 273.15 plus 0.30 °C measurement allowance exactly once. Save raw values and the adjusted maximum. Compare against 41.0 °C and compute margin as 43.0 minus the adjusted value. Report the 0.65 W stress case even if it fails. Keep the 0.5625 W preventive limit separate. Do not hide a failed load by averaging, omitting it, or overriding the test.

Write mechanical/ansys/thermal_cfd/outputs/fluent_thermal_summary.json with software_version, status, requirements_status, converged, temperature_includes_uncertainty, ambient_c, T_skin_max_c, T_brow_max_c, margin_below_43_c, native_minus_run8_bound_c (worst adjusted minus 41.0) and cases containing power_w, converged, T_skin_max_c and traceable input and output evidence for each load. Include the full precision results and units. Report incomplete values as unavailable, never substitute a pass.

## 3. Full-assembly MAPDL

Use a fresh job directory and the current assembly deck. Keep the previously verified glasses and lug macros and evidence in place.

~~~powershell
$dir = Join-Path $scratch 'assembly'
New-Item -ItemType Directory -Path $dir -ErrorAction Stop | Out-Null
Copy-Item "$root\mechanical\ansys\structural_fea\pod_mount_120kmh_full_assembly.mac" $dir
Push-Location $dir
try {
    '/INPUT,pod_mount_120kmh_full_assembly,mac' | Set-Content assembly.inp -Encoding ascii
    & $mapdl -b -j rvassembly -dir $dir -i "$dir\assembly.inp" -o "$dir\assembly.out"
    if ($LASTEXITCODE) { throw 'MAPDL execution failed' }
} finally { Pop-Location }
~~~

Check mesh, dimensions, SI units, applied loads at 120 km/h, vibration assumptions, restraint sets, shared-node interfaces, preload, reaction balance and physical load paths. Review every solver warning and both SOLU/CNVG checks. Require two complete, distinct solutions with primary-only restraint then released base and tether-only restraint. Inspect assembly.out and error file for fatal errors, invalid selections, rigid motion, missing or zero-volume elements, aborted steps and singularities. Discard partial or stale exports.

Require assembly_fos.csv with columns step,mat,peak_vm_pa,yield_pa,ultimate_pa,fos and exactly ten unique rows covering steps 1–2 × material IDs 1–5. Verify finite positive stresses and strengths, recompute every yield_pa/peak_vm_pa ratio independently within CSV precision, reject -1 sentinels, and identify the limiting material and step. Verify both stress contour PNGs and record peak displacement and reactions. The governing minimum FoS must reach 2.0. Assess local mesh sensitivity at critical locations. Describe all ideal bonds, material proxies and unverified fastener, contact or fatigue assumptions.

A linear bonded equivalent assembly cannot by itself verify permanent deformation, tether slack or plastic yielding. For claims of no permanent deformation, require validated material curves, representative contacts, unloaded residuals and a documented acceptance criterion. Only run additional nonlinear cases where the necessary accepted inputs exist. Otherwise preserve OPEN_MODEL_SCOPE. No zero-yield claims from missing properties. Retain prior scoped glasses coupon metrics, with independently verified glasses yield evidence required for release. Write mechanical/ansys/structural_fea/outputs/mapdl_fea_summary.json retaining existing history, exact software_version, status, requirements_status, glasses, mount.speed_kmh, mount.factor_of_safety_min, mount.no_permanent_deformation_verified, case details and evidence paths. Follow the release schema exactly, including glasses metrics. Leave missing claims unverified.

## 4. Correlate without weakening release criteria

Preserve all existing evidence and update the correlation engine, report generator, RTM and evidence registry only where new evidence warrants it. Add parser regression tests for failed convergence, missing or duplicate steps, invalid units, nonfinite measurements, stale results, unsafe temperatures, sentinel FoS and inconsistent claims. A successful process exit alone never earns NATIVE_SOLVER_PASS. Keep solver execution, requirement disposition and physical qualification separate. Re-run the correlation generator and its check mode according to its CLI. Never edit release thresholds, skip failing tests, hardcode measured outputs in tests or promote HFSS or Fusion. Include docs/RUN_10_COLLEGE_DESKTOP_RESULTS.md with the base SHA, input hashes, actual commands, sanitized native output paths, raw values, uncertainties, deltas, failure reasons and remaining work.

## 5. Verify and publish

~~~powershell
python -m pytest -m "not release_gate" -q
cmake -S glasses/firmware_c -B build/college-firmware -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/college-firmware --clean-first --verbose
ctest --test-dir build/college-firmware --output-on-failure
ruff check .
mypy
python scripts/check_license_firewall.py --root . --strict
python mechanical/ansys/thermal_cfd/generate_fluent_mesh.py --check
python -m pytest -m release_gate -v
git diff --check
git status -sb
~~~

Check compiler flags in the build log. Require all virtual gates green and report the release suite separately. Explain each remaining failure by name. The release suite starts with four open gates and must continue to fail for every unresolved requirement. Do not block truthful partial solver evidence solely because those release checks remain open. Stop publication for unexplained failures, unexpected releases or absent useful new evidence.

Stage only deliberately reviewed small reports, sanitized text extracts, CSVs, PNGs, hashes and necessary source/test/doc changes by explicit path. Run git diff --cached --check and git diff --cached --stat. Verify every staged blob is at most 50,000,000 bytes and no binaries, solver caches, raw .cas*, .dat*, .rst, .db, .h5, .aedtresults, archives, secrets, restricted datasets or machine paths are included. Keep native raw results in the local scratch folder. Check the current remote main for intervening changes, reconcile safely and repeat affected verification. Commit on the feature branch only. Run git push -u origin HEAD, compare the remote branch SHA with local HEAD, and return the commit and compare link or PR, both native result tables, all virtual and release counts, remaining physical gates, and exact local raw-output directory. Never force push.
