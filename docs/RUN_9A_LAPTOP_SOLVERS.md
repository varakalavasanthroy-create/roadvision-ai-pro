# Run 9A · Laptop solver results and Run 9B handoff

Run 8 baseline `334ced9` was reconciled with GitHub on `main` at `98b32f9`. The clean baseline passed 543 Python tests, both CTest suites, Ruff, mypy and the strict firewall. `feat/run9a-laptop-solvers` builds on that revision. Architecture C, D1–D6 and the IP-011 hold remain in force. The follow-up installation fetched the requested solvers, Ubuntu base image and build dependencies. No model weights, datasets or papers were fetched. No release decision follows from a desktop solver result.

## Evidence and decision

- **Lock the dry coupon candidate for desktop comparison.** The ASA RF window is 1.10 mm thick with 1.90 mm nominal clearance. Normal-incidence simulation meets all three dry limits. Antenna loading, wet performance and manufacturing validation remain open.
- **Both previously blocked engines ran in a local follow-up.** The laptop now has openEMS 0.37.0 with CSXCAD 0.7.0 for Windows Python 3.13 and Zephyr 4.5.1 with west 1.5.0 in the dedicated RoadVisionLab Ubuntu WSL2 environment. The original offline run preceded these installations.
- **PENDING_COLLEGE_DESKTOP_EXECUTION** applies to Fluent, MAPDL, HFSS and Fusion 360. **PHYSICAL_GATE_OPEN** applies to hardware timing, photodiode measurements, thermal and power safety, mechanical qualification, EMC, RF, optics, human factors, track, fleet, BIS and WPC.

[Machine inventory](../validation/virtual_lab/laptop_solver_inventory.json) lists the executable paths, Python environments and WSL results. Python 3.13.14 runs the laptop tests. A local interpreter with Matplotlib 3.10.8 produces the scientific charts. The laptop checks include the MATLAB batch and KiCad ERC/DRC runs below.

| Engine | Disposition | Evidence |
| --- | --- | --- |
| ngspice 47 console | NATIVE_SOLVER_PASS for all three behavioral decks | [Correlation and probes](../hardware/spice/outputs/ngspice_correlation_report.json) |
| OpenSCAD 2026.11-RC1 | NATIVE_SOLVER_PASS for both assembly and separated exports | [Volume and mass](../mechanical/cad/opensource/outputs/openscad_report.json) |
| CARLA 0.9.16 server and matching Python 3.12.16 client | NATIVE_SOLVER_PASS for the preflighted live smoke suite | [Summary](../simulation/virtual_loop/outputs/carla_live_summary.json) · [Live frames](../simulation/virtual_loop/outputs/carla_live_trace.jsonl) · [Offline contract](../simulation/virtual_loop/outputs/carla_contract_summary.json) |
| MATLAB 25.1.0.2973910 R2025a | NATIVE_SOLVER_PASS for the synthetic batch | [Reproduced summary](../simulation/matlab/outputs/summary.json) · 35.2288 dBm pre-wall average, 0.02392° D6 yaw error |
| KiCad 10.0.9 | NATIVE_SOLVER_PASS for ERC and DRC | [Board templates](../hardware/kicad/) · zero violations and zero unconnected items on both boards |
| openEMS 0.37.0 | NATIVE_SOLVER_PASS for solver execution and dry limits | [Native report](../mechanical/ansys/rf_hfss_openems/outputs/openems_correlation.json) · [CSV](../mechanical/ansys/rf_hfss_openems/outputs/openems_s_params.csv) · [Plot](../mechanical/ansys/rf_hfss_openems/outputs/openems_s_params.png) |
| Zephyr 4.5.1 native_sim/native/64 | NATIVE_SOLVER_PASS for the RoadVision x86-64 ELF | [Boot and firmware evidence](../glasses/firmware_zephyr/outputs/zephyr_native_sim_report.json) |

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

### Window selection

The [original 2 mm coupon](../mechanical/ansys/rf_hfss_openems/outputs/baseline_2mm/openems_s_params.csv) missed both dry limits at 77 GHz (−9.479 dB S11 and 1.688 dB two-way loss) and exceeded the loss limit at 78 GHz (1.521 dB). Its independent Yee reference at 77 GHz gave −9.498 dB and 1.690 dB. The tuned window replaces only the RF aperture thickness in the simulation. Structural CAD, seal lands and quoted assembly masses remain at the Run 9A mechanical baseline.

The [native screening grid](../mechanical/ansys/rf_hfss_openems/outputs/openems_tuning.json) covers 29 walls from 0.90 to 2.30 mm at 0.05 mm increments and five gaps from 1.20 to 2.60 mm. Each pair uses the same empty guide reference and 81 frequencies. All 145 geometries and the empty reference reached the −80 dB energy criterion. The 50 µm mesh screens both half-wave and full-wave regions. The ranking minimizes worst dry two-way loss over all five gaps and adjacent wall sizes (±0.05 mm), subject to all limits. The ±0.05 mm variation is a proposed process allowance. The selected window has worst screening loss **0.571 dB** and worst S11 **−17.305 dB** across those 15 cases.

Air standoff changes the phase of the reflection at the probe. This matched, normal-incidence TEM guide has no radiating patch or antenna cavity. Its reflection magnitudes cannot establish a unique RF-optimal gap. Choose 1.90 mm to center the tested mechanical clearance range. The wall and gap are candidates for tooling review. Check minimum section, warpage, thermal distortion, sealing, material dispersion, oblique incidence and the actual antenna before freezing production CAD.

### Native verification

| GHz | S11 dB | Two-way loss dB | Independent Yee loss dB | Effective EIRP dBm |
| ---: | ---: | ---: | ---: | ---: |
| 77 | -28.146 | 0.387 | 0.387 | 35.036 |
| 78 | -34.638 | 0.379 | 0.379 | 35.040 |
| 79 | -37.706 | 0.380 | 0.380 | 35.040 |
| 80 | -29.959 | 0.389 | 0.389 | 35.035 |
| 81 | -25.449 | 0.408 | 0.408 | 35.026 |

All **81 dry samples** from 77.00 through 81.00 GHz at 0.05 GHz spacing met S11 ≤ −10 dB, two-way loss ≤ 1.5 dB and effective average EIRP ≤ 50 dBm. The respective worst values were −25.449 dB, 0.408 dB and 35.041 dBm. Effective EIRP uses 35.23 dBm plus **one** outbound S21 in dB. The transfer-matrix check also covers each MHz at nominal and both proposed thickness extremes.

The initial 25/12.5 µm grids disagreed by 0.628 dB near the reflection minimum at 78.75 GHz, exceeding the 0.25 dB gate. The final run used 12.5/6.25 µm wall-normal grids, 16-cell absorbing layers, a uniform transverse field and a −100 dB energy stop. All ten final simulations reached the stop. Maximum change across both S-parameters and all films was 0.0224 dB. The [independent Yee check](../mechanical/ansys/rf_hfss_openems/outputs/yee_reference_s_params.csv) changed by at most 0.0194 dB. Conductivity is fixed at 79 GHz with provisional material inputs.

| Uniform film mm | Maximum two-way loss dB |
| ---: | ---: |
| 0 | 0.408 |
| 0.2 | 22.779 |
| 0.5 | 40.015 |
| 1.0 | 72.366 |

**Wet-film risk remains open.** These are stress cases. Do not apply the dry envelope to a wet, obstructed or contaminated radome. The desktop generator uses the YAML wall, gap and reference plane and rejects mismatched laptop geometry. Any older 2 mm HFSS results must be identified separately.

| Assembly | STL volume mm³ | Budget g | Separate mesh bodies plus payload g | Rear fraction |
| --- | ---: | ---: | ---: | ---: |
| [Glasses](../mechanical/cad/opensource/outputs/glasses.stl) · [orthographic](../mechanical/cad/opensource/outputs/glasses.png) | 12671.237 | 38.504536 | 38.504605 | 51.19% |
| [Pod](../mechanical/cad/opensource/outputs/pod.stl) · [orthographic](../mechanical/cad/opensource/outputs/pod.png) | 61318.000 | 302.829400 | 302.829400 | 52.07% |

Binary STL triangles were integrated separately for each material before adding assigned payloads. The glasses union differs from the sum of separated volumes by 0.0944 mm³. The material-weighted mass difference is below 0.001 g. The pod fits the 115 × 68 × 42 mm envelope.

## CARLA and firmware

The [final live rerun](../simulation/virtual_loop/outputs/run9_final/carla_live_summary.json) recorded first warnings at 70.14 ms in fog, 70.87 ms in monsoon rain and 77.28 ms at night. Each case passed with 55 ms simulated onset, a 4 Hz flash, zero central pixels and 8 ms modeled cutoff. The [fresh frame trace](../simulation/virtual_loop/outputs/run9_final/carla_live_trace.jsonl) is separate from the earlier control series and original timing table below.

The loop uses a dedicated local Town10HD_Opt world with a 5 ms fixed step. Each 40 Hz update carries ego speed, radar hits, range, closing velocity, bearing and five paired IMU samples through a simulation-only 526-byte UDP datagram on loopback. The receiver checks source, length, sequence and finite measurements before feeding the D6 and radar logic. The production path still uses separate 64-byte ICD-07 v2 hazard packets over loopback to the compiled C supervisor and HUD renderer. The speed rig decelerates in response to a warning. A second rigidly attached IMU represents the brow. It cannot establish independent driver head motion. The known target region selects radar hits. Missing hits never become ground-truth detections. The slow tractor is CARLA’s European HGV tractor unit, used as a proxy without an agricultural trailer. The fog case applies a contrast ratio of `0.05^(range_m/30)` for a 30 m MOR assumption. Optical degradation is synthetic. A real CARLA high-beam actor faces the pedestrian scene, but there is no camera photometry. All 36 rain frames triggered the 32 psi hydroplaning screen. The simulated speeds were 69.03–72.00 km/h. A continuous geometric exclusion test covers every stroke and its width. No emitted light was measured.

The final launcher runs an independent offline contract before it arms a new bridge and tracker per live case. The trace contains **10 stationary boot frames and 36 driving frames per case**. No target is accepted before motion. Across 108 driving frames, 540 paired IMU samples and 73 hazard datagrams reached the loop on the final rerun (72 on the earlier preflighted run). For each case 33 driving frames show warnings. The last frame stalls the renderer while it is active. Every observed glyph stroke stayed outside the 5° cone, including the urgent accent. Each row reports both the elapsed host time from sensor availability to the returned HUD frame and the model delivery offset.

| Live case | Hazard UDP deliveries | Simulated first warning | Host first warning | Peak driving-frame processing | Flash | D2 cutoff |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dense fog and slow tractor unit | 25 | 55 ms | 57.84 ms | 11.10 ms | 4 Hz | 8 ms |
| Heavy rain and early wet-road trigger | 24 | 55 ms | 40.59 ms | 9.24 ms | 4 Hz | 8 ms |
| Night glare and pedestrian | 23 | 55 ms | 43.04 ms | 8.86 ms | 4 Hz | 8 ms |

The [stationary-only control](../simulation/virtual_loop/outputs/carla_stationary_summary.json) still took 232.32 ms to warn in fog. The final preflighted run met the 120 ms first-warning criterion in all three cases. This is a single successful configuration. Keep cold-start readiness and repeatability open. The launcher uses offscreen DirectX, a local version handshake and 20,000 radar points per second. The null renderer failed to return a usable world. The original dynamic brake input removed the urgent target before two complete flash cycles. A bounded scripted velocity response keeps it observable and exercises feedback without claiming vehicle brake dynamics.

The [80k-point/s control](../simulation/virtual_loop/outputs/carla_80k_summary.json) recorded 322.144 ms peak host processing in fog. The [20k-point/s cold control](../simulation/virtual_loop/outputs/carla_cold_summary.json) measured 500.84, 119.02 and 147.93 ms wall time from first sensor availability to the first warning. Neither control establishes consistent real-time operation. The simulation clock uses three 40 Hz closing observations and modeled transport. Wall time includes host stepping and scheduling from sensor availability. Neither clock measures optical output.

The C host exercised nominal fusion, vision loss, radar loss and a critical fault. The requested radar-only label maps to VISION_DEGRADED. Thermal BLE fallback is a local override. The wire contract remains **ICD-07 v2**. ICD-01 is still the camera interface. The silent cutoff occurs after 5 ms of lost progress with 1 ms enable and 2 ms light-decay allowances in the model. The host control also exercises BLE-only dimming, audio-only operation and the 43 °C latch. The follow-up booted the same exercise under Zephyr on native_sim/native/64. It verified 64-byte ingress, all four states, zero central pixels, the three thermal thresholds, a 5 ms gate trip and an 8 ms modeled cutoff. Actual light extinction still requires a photodiode test.

## Reproduction

Use PowerShell at the repository root with the project virtual environment active. The separate installed Python below provides plotting. The launcher uses only loopback and an idle CARLA server. The laptop launchers below are local installation files. The RF launcher selects Windows Python with the matching bindings. The Zephyr launcher verifies the firmware sources by SHA-256 before and after a build in a Linux path without spaces.

~~~powershell
python scripts/check_laptop_solvers.py
$env:MPLBACKEND = 'Agg'
$plot = "$env:LOCALAPPDATA\Microsoft\WindowsApps\python.exe"
& $plot -m hardware.spice.native
$env:CSXCAD_INSTALL_PATH = [Environment]::GetEnvironmentVariable("CSXCAD_INSTALL_PATH","User")
$env:Path = "$env:CSXCAD_INSTALL_PATH;$env:Path"
& $plot -m mechanical.ansys.rf_hfss_openems.awr2944_asa_radome_openems --tune
& $plot -m mechanical.ansys.rf_hfss_openems.awr2944_asa_radome_openems --reference
python -m mechanical.cad.opensource.render
cmake -S glasses/firmware_c -B build/run9a/firmware -G Ninja -DCMAKE_BUILD_TYPE=Release "-DCMAKE_C_COMPILER=$HOME/.local/bin/python-zig.exe" -DCMAKE_C_COMPILER_ARG1=cc
cmake --build build/run9a/firmware --verbose
$env:ROADVISION_C_TEST_EXE = "$PWD\build\run9a\firmware\test_glasses_safety.exe"
& 'D:\tools\roadvision-native\Run-RoadVisionOpenEMS.cmd'
& 'D:\tools\roadvision-native\Run-RoadVisionZephyr.cmd'
.\scripts\run_carla_indian_odd.ps1 -SelfTest
.\scripts\run_carla_indian_odd.ps1
python -m validation.virtual_lab.package_run9b
~~~

Use `openEMS --help` to read the Windows version banner. This release exits abnormally with `--version`. The solver ran through its native Python bindings. The Windows west entry in the inventory refers to the PATH on Windows. The working Linux toolchain appears under `wsl.RoadVisionLab`. Run `wsl.exe -d RoadVisionLab -u roadvision --exec /home/roadvision/run-roadvision.sh` to repeat the firmware check directly.

## Run 9B

The generated `build/college_desktop_run9b/` folder is local and ignored by Git. Copy it as a unit or build it using the generator above. Follow the [desktop guide](../validation/virtual_lab/desktop/README_COLLEGE_DESKTOP_RUN9B.md). The packaging step includes the CSV postprocessor in the copy of the mount deck, leaving the shared solver inputs untouched. Launchers and embedded scripts received static checks, including PowerShell parsing, Python AST parsing, a declaration-only UDF compile and APDL block checks. No desktop solver was invoked. Confirm Fluent release prompts, UDF hooks and interface coupling, MAPDL outputs, HFSS modes and Fusion exports on the licensed desktop. The [return validator](../validation/virtual_lab/ingest_college_desktop_results.py) checks completeness and numerical consistency.

## Local verification

| Gate | Result |
| --- | --- |
| Python | 567 passed, 0 failed, 0 errors, 0 skipped. Run 8 had 543. |
| Firmware | 11 strict C compile commands with `-Wall -Wextra -Werror` and both CTest suites passed. |
| Ruff | 129 files, 0 errors |
| mypy | 128 files, 0 errors |
| Strict license firewall | 0 findings |
| Git | `git diff --check` and the staged whitespace check passed. No tracked or staged file exceeded 50 MB. No restricted archive or sandbox data was staged. |

The bundle has 26 hashed payload files plus its manifest and the empty return directory. SHA-256 verification matched all 26. The generated bundle is under the ignored build tree and must be copied directly. The source generator and launcher templates are in `validation/virtual_lab/`.
