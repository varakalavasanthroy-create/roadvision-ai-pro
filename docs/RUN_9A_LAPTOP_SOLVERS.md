# Run 9A · Laptop solver results and Run 9B handoff

Run 8 baseline `334ced9` was reconciled with GitHub on `main` at `98b32f9`. The clean baseline passed 543 Python tests, both CTest suites, Ruff, mypy and the strict firewall. `feat/run9a-laptop-solvers` builds on that revision. Architecture C, D1–D6 and the IP-011 hold remain in force. No weights, datasets, drivers, packages or papers were fetched. No release decision follows from a desktop solver result.

## Evidence and decision

- **Keep the RF design open.** The independent calculation misses both dry targets at 77 GHz and the loss target at 78 GHz. Recheck dielectric properties, tolerances and wall thickness in HFSS and the instrumented coupon. Do not infer a usable wet range from the dry gain budget.
- **Two native executions remain blocked.** No openEMS executable or importable openEMS/CSXCAD pair was found. The local Windows and WSL search also found no west workspace, Zephyr tree or native board toolchain. No package installation was attempted.
- **PENDING_COLLEGE_DESKTOP_EXECUTION** applies to Fluent, MAPDL, HFSS and Fusion 360. **PHYSICAL_GATE_OPEN** applies to hardware timing, photodiode measurements, thermal and power safety, mechanical qualification, EMC, RF, optics, human factors, track, fleet, BIS and WPC.

[Machine inventory](../validation/virtual_lab/laptop_solver_inventory.json) lists the executable paths, Python environments and WSL results. Python 3.13.14 runs the laptop tests. A local interpreter with Matplotlib 3.10.8 produces the scientific charts. MATLAB 25.1.0.2973910 R2025a and KiCad 10.0.9 were inventoried only. Run 8 measurements remain historical.

| Engine | Disposition | Evidence |
| --- | --- | --- |
| ngspice 47 console | NATIVE_SOLVER_PASS for all three behavioral decks | [Correlation and probes](../hardware/spice/outputs/ngspice_correlation_report.json) |
| OpenSCAD 2026.11-RC1 | NATIVE_SOLVER_PASS for both assembly and separated exports | [Volume and mass](../mechanical/cad/opensource/outputs/openscad_report.json) |
| CARLA 0.9.16 server and matching Python 3.12.16 client | NATIVE_SOLVER_PASS for the preflighted live smoke suite | [Summary](../simulation/virtual_loop/outputs/carla_live_summary.json) · [Live frames](../simulation/virtual_loop/outputs/carla_live_trace.jsonl) · [Offline contract](../simulation/virtual_loop/outputs/carla_contract_summary.json) |
| openEMS | BLOCKED. No native S-parameters reported | [Engine diagnostic](../mechanical/ansys/rf_hfss_openems/outputs/openems_correlation.json) · [Independent comparison](../mechanical/ansys/rf_hfss_openems/outputs/yee_reference_correlation.json) |
| Zephyr native_sim | BLOCKED. CTest host control SIL_HARNESS_PASS | [Host stdout and gate state](../glasses/firmware_zephyr/outputs/zephyr_native_sim_report.json) |

## Electrical and thermal correlation

| Quantity | Analytical or policy reference | ngspice result |
| --- | ---: | ---: |
| Last progress falling edge to current below 1% of modeled on-state | 6.548 ms | 6.541474 ms, Δ −0.006526 ms |
| Same delay relative to firmware model | 8.000 ms | Δ −1.458526 ms |
| Watchdog edge to electrical disable | 0.027 ms | 0.024359 ms |
| Protected buck input maximum | 38.340497 V, limit 40 V | 38.633582 V |
| TVS instantaneous dissipation | No component rating assumed | 2585.506 W |
| Regulated outputs during the active stimulus | 4.98753 V and 3.29003 V | 4.98753–4.98902 V and 3.29003–3.29375 V |
| Half brightness and BLE only | 41.5 °C | 41.50020 °C |
| Display off with audio below 0.20 W | 42.3 °C | 42.30005 °C, modeled load 0.18 W |
| Latched shutdown | 43 °C | 43.00002 °C |

The independent gate includes a modeled current decay. No physical LED or optical tail was measured. Thermal release occurred near 41.30 °C and 42.10 °C. The stimulus crosses each falling threshold and dithers near the upper thresholds. There were zero extra transitions. The independent latch stayed off through cooldown. The 2a, 3a, 3b, 5a and 5b waveforms are engineering surrogates with a lumped source. Reverse input deliberately removes downstream power. Peak dissipation needs TVS pulse-energy, junction temperature and tolerance review before selecting a component.

[Blanking plot](../hardware/spice/outputs/d2_blanking.png) · [Rail plot](../hardware/spice/outputs/iso7637_clamp.png) · [Thermal plot](../hardware/spice/outputs/tmp112_ladder.png). Each plot has an adjacent compressed waveform CSV and solver log with the same stem.

## RF and mechanical correlation

The [five-frequency table](../mechanical/ansys/rf_hfss_openems/outputs/yee_reference_s_params.csv) and [plot](../mechanical/ansys/rf_hfss_openems/outputs/yee_reference_s_params.png) compare a transfer matrix with an **independent one-dimensional Yee simulation** of a 2 mm ASA wall at normal incidence. Both use provisional material data. The Yee run fixes conductivity at 79 GHz. The maximum change between 25 and 12.5 µm meshes was 0.06843 dB. ANALYTICAL_PASS covers the numerical comparison only.

| GHz | Matrix S11 dB | Yee S11 dB | Matrix two-way loss dB | Yee two-way loss dB |
| ---: | ---: | ---: | ---: | ---: |
| 77 | −9.491 | −9.498 | 1.675 | 1.690 |
| 78 | −10.227 | −10.231 | 1.515 | 1.522 |
| 79 | −11.102 | −11.103 | 1.360 | 1.360 |
| 80 | −12.150 | −12.148 | 1.216 | 1.208 |
| 81 | −13.422 | −13.418 | 1.085 | 1.069 |

Thresholds are S11 ≤ −10 dB and dry two-way loss ≤ 1.5 dB. Worst two-way losses were 22.68, 40.48 and 72.86 dB at 0.2, 0.5 and 1.0 mm uniform water film. These are stress cases. The 35.23 dBm pre-wall average has 14.77 dB margin to the project 50 dBm cap. Maximum modeled effective average is 34.696 dBm after **one** outbound pass. Antenna pattern, mounting and chamber evidence remain open.

| Assembly | STL volume mm³ | Budget g | Separate mesh bodies plus payload g | Rear fraction |
| --- | ---: | ---: | ---: | ---: |
| [Glasses](../mechanical/cad/opensource/outputs/glasses.stl) · [orthographic](../mechanical/cad/opensource/outputs/glasses.png) | 12671.237 | 38.504536 | 38.504605 | 51.19% |
| [Pod](../mechanical/cad/opensource/outputs/pod.stl) · [orthographic](../mechanical/cad/opensource/outputs/pod.png) | 61318.000 | 302.829400 | 302.829400 | 52.07% |

Binary STL triangles were integrated separately for each material before adding assigned payloads. The glasses union differs from the sum of separated volumes by 0.0944 mm³. The material-weighted mass difference is below 0.001 g. The pod fits the 115 × 68 × 42 mm envelope.

## CARLA and firmware

The loop uses a dedicated local Town10HD_Opt world with a 5 ms fixed step. Each 40 Hz update carries ego speed, radar hits, range, closing velocity, bearing and five paired IMU samples through a simulation-only 526-byte UDP datagram on loopback. The receiver checks source, length, sequence and finite measurements before feeding the D6 and radar logic. The production path still uses separate 64-byte ICD-07 v2 hazard packets over loopback to the compiled C supervisor and HUD renderer. The speed rig decelerates in response to a warning. A second rigidly attached IMU represents the brow. It cannot establish independent driver head motion. The known target region selects radar hits. Missing hits never become ground-truth detections. The slow tractor is CARLA’s European HGV tractor unit, used as a proxy without an agricultural trailer. The fog case applies a contrast ratio of `0.05^(range_m/30)` for a 30 m MOR assumption. Optical degradation is synthetic. A real CARLA high-beam actor faces the pedestrian scene, but there is no camera photometry. All 36 rain frames triggered the 32 psi hydroplaning screen. The simulated speeds were 69.03–72.00 km/h. A continuous geometric exclusion test covers every stroke and its width. No emitted light was measured.

The final launcher runs an independent offline contract before it arms a new bridge and tracker per live case. The trace contains **10 stationary boot frames and 36 driving frames per case**. No target is accepted before motion. Across 108 driving frames, 540 paired IMU samples and 72 hazard datagrams reached the loop. For each case 33 driving frames show warnings. The last frame stalls the renderer while it is active. Every observed glyph stroke stayed outside the 5° cone, including the urgent accent. Each row reports both the elapsed host time from sensor availability to the returned HUD frame and the model delivery offset.

| Live case | Hazard UDP deliveries | Simulated first warning | Host first warning | Peak driving-frame processing | Flash | D2 cutoff |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dense fog and slow tractor unit | 25 | 55 ms | 57.84 ms | 11.10 ms | 4 Hz | 8 ms |
| Heavy rain and early wet-road trigger | 24 | 55 ms | 40.59 ms | 9.24 ms | 4 Hz | 8 ms |
| Night glare and pedestrian | 23 | 55 ms | 43.04 ms | 8.86 ms | 4 Hz | 8 ms |

The [stationary-only control](../simulation/virtual_loop/outputs/carla_stationary_summary.json) still took 232.32 ms to warn in fog. The final preflighted run met the 120 ms first-warning criterion in all three cases. This is a single successful configuration. Keep cold-start readiness and repeatability open. The launcher uses offscreen DirectX, a local version handshake and 20,000 radar points per second. The null renderer failed to return a usable world. The original dynamic brake input removed the urgent target before two complete flash cycles. A bounded scripted velocity response keeps it observable and exercises feedback without claiming vehicle brake dynamics.

The [80k-point/s control](../simulation/virtual_loop/outputs/carla_80k_summary.json) recorded 322.144 ms peak host processing in fog. The [20k-point/s cold control](../simulation/virtual_loop/outputs/carla_cold_summary.json) measured 500.84, 119.02 and 147.93 ms wall time from first sensor availability to the first warning. Neither control establishes consistent real-time operation. The simulation clock uses three 40 Hz closing observations and modeled transport. Wall time includes host stepping and scheduling from sensor availability. Neither clock measures optical output.

The C host exercised nominal fusion, vision loss, radar loss and a critical fault. The requested radar-only label maps to VISION_DEGRADED. Thermal BLE fallback is a local override. The wire contract remains **ICD-07 v2**. ICD-01 is still the camera interface. The silent cutoff occurs after 5 ms of lost progress with 1 ms enable and 2 ms light-decay allowances in the model. The host control also exercises BLE-only dimming, audio-only operation and the 43 °C latch. It does not produce a Zephyr ELF.

## Reproduction

Use PowerShell at the repository root with the project virtual environment active. The separate installed Python below provides plotting. The launcher uses only loopback and an idle CARLA server. The FDTD native command and Zephyr build require their missing local toolchains.

~~~powershell
python scripts/check_laptop_solvers.py
$env:MPLBACKEND = 'Agg'
$plot = "$env:LOCALAPPDATA\Microsoft\WindowsApps\python.exe"
& $plot -m hardware.spice.native
& $plot -m mechanical.ansys.rf_hfss_openems.awr2944_asa_radome_openems --reference
python -m mechanical.cad.opensource.render
cmake -S glasses/firmware_c -B build/run9a/firmware -G Ninja -DCMAKE_BUILD_TYPE=Release "-DCMAKE_C_COMPILER=$HOME/.local/bin/python-zig.exe" -DCMAKE_C_COMPILER_ARG1=cc
cmake --build build/run9a/firmware --verbose
$env:ROADVISION_C_TEST_EXE = "$PWD\build\run9a\firmware\test_glasses_safety.exe"
python -m validation.virtual_lab.zephyr_runner --host build/run9a/firmware/native_cycle_host.exe
.\scripts\run_carla_indian_odd.ps1 -SelfTest
.\scripts\run_carla_indian_odd.ps1
python -m validation.virtual_lab.package_run9b
~~~

With an interpreter containing openEMS, CSXCAD and plotting support, run `python -m mechanical.ansys.rf_hfss_openems.awr2944_asa_radome_openems --openems` and regenerate the bundle. In a configured Linux or WSL Zephyr workspace run `python -m validation.virtual_lab.zephyr_runner --board native_sim/native/64` from the repository root.

## Run 9B

The generated `build/college_desktop_run9b/` folder is local and ignored by Git. Copy it as a unit or build it using the generator above. Follow the [desktop guide](../validation/virtual_lab/desktop/README_COLLEGE_DESKTOP_RUN9B.md). The packaging step includes the CSV postprocessor in the copy of the mount deck, leaving the shared solver inputs untouched. Launchers and embedded scripts received static checks, including PowerShell parsing, Python AST parsing, a declaration-only UDF compile and APDL block checks. No desktop solver was invoked. Confirm Fluent release prompts, UDF hooks and interface coupling, MAPDL outputs, HFSS modes and Fusion exports on the licensed desktop. The [return validator](../validation/virtual_lab/ingest_college_desktop_results.py) checks completeness and numerical consistency.

## Local verification

| Gate | Result |
| --- | --- |
| Python | 561 passed, 0 failed, 0 errors, 0 skipped. Run 8 had 543. |
| Firmware | 11 strict C compile commands with `-Wall -Wextra -Werror` and both CTest suites passed. |
| Ruff | 129 files, 0 errors |
| mypy | 128 files, 0 errors |
| Strict license firewall | 0 findings |
| Git | `git diff --check` and the staged whitespace check passed. No tracked or staged file exceeded 50 MB. No restricted archive or sandbox data was staged. |

The bundle has 24 hashed payload files plus its manifest and the empty return directory. SHA-256 verification matched all 24. The generated bundle is under the ignored build tree and must be copied directly. The source generator and launcher templates are in `validation/virtual_lab/`.
