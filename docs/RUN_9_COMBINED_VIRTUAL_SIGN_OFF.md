# Run 9 combined virtual digital-twin sign-off

**Virtual comparison complete. Product release is blocked.** The recorded laptop evidence is now correlated with the ten converged college Fluent cases, revised nonlinear MAPDL retention screening and native SpaceClaim CAD. SpaceClaim replaces Fusion 360 in active validation; historical Fusion evidence is retained separately. Regression checks validate the evidence and its limits. The strict release command still exits blocked for the four scopes below. This report does not grant road-use clearance, regulatory approval or physical qualification.

## Cross-solver results

| Subsystem | Reference | Laptop | College or outstanding check |
| --- | --- | --- | --- |
| D2 blanking, <15 ms | Analytical 6.548 ms, C model 8.0 ms | ngspice 47 current tail 6.541 ms, Zephyr 4.5.1 native_sim gate 5 ms and modeled extinction 8 ms | Photodiode extinction and independent hardware fault injection remain open |
| Radar window, 77–81 GHz | MATLAB R2025a pre-window average 35.23 dBm, project cap 50 dBm | openEMS 0.37.0, original 1.10 mm ASA, 1.90 mm gap. Worst dry S11 -25.449 dB, round-trip 0.408 dB, effective average 35.041 dBm | HFSS `BLOCKED_SOLVER_UNAVAILABLE`. No antenna pattern or native S-parameters |
| Skin contact at 38 °C | Analytical screen 41.00 °C at 0.5625 W, 41.42 °C at 0.65 W; 0.30 °C uncertainty | ngspice thermal transitions 41.50, 42.30, 43.00 °C | ANSYS Fluent 2026 R1 / 26.1.0 / Build Id 10262 `NATIVE_SOLVER_PASS`. Explicit-pad surrogate: worst upper **40.57221 °C**, margin **2.42779 °C**, ten cases at 0.05/0.5 m/s. Matched-power native upper 40.26636 °C; complete product qualification remains `OPEN_MODEL_SCOPE` |
| Mass and balance | Glasses 38.50 g, 51.19% rear. Pod 302.83 g | OpenSCAD 2026.11-RC1 mesh plus payload 38.505 g and 302.829 g | ANSYS SpaceClaim 2026.1.0.0 / file 2026.1.53248.53377 / API V261 `NATIVE_SOLVER_PASS`. Revised glasses **38.62018 g**, **51.0484% rear**; pod **333.5462 g**, 115 × 68 × 42 mm. `PASS_MASS_BALANCE_ENVELOPE`; gasket, clearances and handling qualification remain open |
| Frame and retention | 120 km/h equivalent, required assembly FoS ≥2.0 | Exact executed macro retained with raw and LF-normalized source hashes | MAPDL 2026 R1            Build: 26.1       Update: UP20260202 `NATIVE_SOLVER_PASS`: both independent paths, five materials each, governing FoS **3.311886**. Elastic ideal-bonded surrogate; full-glasses yield/modal and permanent-set acceptance remain `OPEN_MODEL_SCOPE` |
| D6, perception and HUD | MATLAB synthetic yaw error 0.023921°. The planning reference was 0.0241° | CARLA 0.9.16 host first warnings 40.59–57.84 ms across three scenarios and 108 driving frames. Rerun 70.14–77.28 ms. Both show 4 Hz and zero foveal pixels | Zephyr received 64 bytes and reported 0 central pixels. Host timing and a rigid brow proxy cannot qualify human response or light output |
| PCB and rails | Protected input ceiling 40 V | ngspice peak 38.634 V. KiCad 10.0.9 found zero ERC/DRC violations or unconnected items on both templates | Component tolerances, physical boards and EMC remain open |

## Wet window experiment

The minimum worst-case loss at 0.20 mm among 72 dry-qualified candidates came from **1.50 mm ASA with a 0.65 mm PTFE inner matching sheet**. The air clearance stays at 1.90 mm to the first surface. Both faces are planar. The 2.15 mm dielectric stack needs a separate packaging, seal and mass review before CAD adoption.

The analytical ranking checks independent ±0.05 mm thickness corners. Worst matched corner loss was 20.864 dB against 22.648 dB for the best bare wall (1.20 mm). Native verification covers nominal geometries. The table reports maximum two-way insertion loss in dB at 81 frequencies, spaced 50 MHz. Positive differences mean reduced loss.

| Film (mm) | Original | Matched | Original minus matched |
| ---: | ---: | ---: | ---: |
| 0.0 | 0.408 | 1.060 | -0.652 |
| 0.025 | 5.697 | 5.098 | +0.599 |
| 0.05 | 9.756 | 8.600 | +1.156 |
| 0.1 | 15.574 | 13.906 | +1.668 |
| 0.2 | 22.779 | 20.763 | +2.016 |
| 0.5 | 40.015 | 38.610 | +1.405 |
| 1.0 | 72.366 | 70.948 | +1.418 |

The 0.20 mm film improved by at least 1.772 dB at every frequency. Dry performance has less headroom. Worst S11 was -12.445 dB (limit −10), loss 1.060 dB (limit 1.5), effective average EIRP 34.821 dBm (cap 50). EIRP adds one-way S21 to the rounded MATLAB reference. Peak and installed radiation remain unverified.

Both designs use the same uniform water, material conductivity fixed at 79 GHz and normal-incidence TEM fixture. The inner sheet assumes relative permittivity 2.1, loss tangent 0.001 and perfect contact. All 30 native solves (two grids, each with one empty guide and 14 window/film combinations) reached the −100 dB energy stop in the recorded run. No reduction in water thickness is credited. The 12.5 and 6.25 µm meshes differed by at most 0.0216 dB. The largest fine-mesh difference from the transfer matrix was 0.0270 dB.

**Wet operation remains unqualified.** Preserve blockage detection and inhibition. Measure material dispersion, adhesive thickness and voids, wetting, drainage, incidence angle and installed antenna loading. The dry baseline remains unchanged pending these checks. See the [plot](../mechanical/ansys/rf_hfss_openems/outputs/openems_wet.png) and [per-frequency results](../mechanical/ansys/rf_hfss_openems/outputs/openems_wet.csv).

## Four open release checks

| Check | Result | Evidence needed |
| --- | --- | --- |
| Fluent | BLOCKED · OPEN_MODEL_SCOPE | Complete manufactured geometry and unqualified thermal physics, airflow and grid independence |
| HFSS | FAIL · BLOCKED_SOLVER_UNAVAILABLE | Installed solver, antenna and feed geometry, verified materials and native dry and wet sweep |
| SpaceClaim | BLOCKED · PASS_MASS_BALANCE_ENVELOPE | Gasket compression, sealing, payload and D5 clearances, handling strength and physical mass qualification |
| MAPDL | FAIL · OPEN_MODEL_SCOPE | Complete frame, mating joint, fasteners, tether, contact and nonlinear material data for yield, permanent set and safety factor |

The [TR90 beam](../mechanical/ansys/structural_fea/outputs/glasses_von_mises.png) reached 8.193 MPa with maximum clamp force 1.218 N per temple. The older [isolated lugs](../mechanical/ansys/structural_fea/outputs/pod_mount_120kmh_stress.png) reached 340.107 MPa in the equivalent drop case. Those six coupon cases remain separate from the ten revised assembly results. The revised steel strap/load spreader passes its stated aero/vibration screening; drop, joint failure, slack, plasticity and permanent-set qualification remain open.

**PHYSICAL_GATE_OPEN** applies to hardware, thermal, EMC, RF chamber, optics, human factors, G1–G5, BIS CRS and WPC ETA. IP-011 and Architecture C decisions D1–D6 remain in force.

## Evidence index

| ID and source | Solver disposition | Requirement scope |
| --- | --- | --- |
| [R9-NGSPICE](../hardware/spice/outputs/ngspice_correlation_report.json) | NATIVE_SOLVER_PASS | VIRTUAL_SCOPE_ONLY |
| [R9-OPENEMS](../mechanical/ansys/rf_hfss_openems/outputs/openems_correlation.json) | NATIVE_SOLVER_PASS | VIRTUAL_SCOPE_ONLY |
| [R9-WET](../mechanical/ansys/rf_hfss_openems/outputs/openems_wet.json) | NATIVE_SOLVER_PASS | VIRTUAL_SCOPE_ONLY |
| [R9-MATLAB](../simulation/matlab/outputs/summary.json) | NATIVE_SOLVER_PASS | VIRTUAL_SCOPE_ONLY |
| [R9-OPENSCAD](../mechanical/cad/opensource/outputs/openscad_report.json) | NATIVE_SOLVER_PASS | VIRTUAL_SCOPE_ONLY |
| [R9-CARLA](../simulation/virtual_loop/outputs/carla_live_summary.json) | NATIVE_SOLVER_PASS | VIRTUAL_SCOPE_ONLY |
| [R9-ZEPHYR](../glasses/firmware_zephyr/outputs/zephyr_native_sim_report.json) | NATIVE_SOLVER_PASS | VIRTUAL_SCOPE_ONLY |
| [R9-KICAD](../validation/virtual_lab/run9_kicad.json) | NATIVE_SOLVER_PASS | VIRTUAL_SCOPE_ONLY |
| [R9-MAPDL](../mechanical/ansys/structural_fea/outputs/mapdl_fea_summary.json) | NATIVE_SOLVER_PASS | OPEN_MODEL_SCOPE |
| [R9-FLUENT](../mechanical/ansys/thermal_cfd/outputs/fluent_thermal_summary.json) | NATIVE_SOLVER_PASS | OPEN_MODEL_SCOPE |
| [R9-HFSS](../mechanical/ansys/rf_hfss_openems/outputs/hfss_radome_summary.json) | BLOCKED_SOLVER_UNAVAILABLE | OPEN |
| [R9-SPACECLAIM](../mechanical/cad/fusion360/outputs/spaceclaim_mass_cog_report.json) | NATIVE_SOLVER_PASS | PASS_MASS_BALANCE_ENVELOPE |

The [Run 9A report](RUN_9A_LAPTOP_SOLVERS.md) records the MATLAB batch execution. Its numeric summary retains the original synthetic SIL classification. The [register](evidence_register_v2.json) keeps this virtual evidence separate from the Run 8 source locks.

## Reproduction

The first command regenerates this comparison and its traceability annotations without rerunning or modifying openEMS. The ordinary suite checks evidence consistency and fail-closed release policy. The final command is the product release gate: it reports `BLOCKED` and exits **1** while qualification is open. Green pytest is not product approval.

~~~powershell
python -m validation.virtual_lab.cross_solver_correlation
python -m pytest
python -m validation.virtual_lab.solver_acceptance --check-evidence
python -m validation.virtual_lab.solver_acceptance
~~~
