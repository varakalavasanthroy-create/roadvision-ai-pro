# Run 10 laptop verification and college handoff

**Virtual scope only. Wet operation and product release remain open.** This merge integrates PR #32 at `566deaa` with the Run 9 baseline `6b7cb88`. Architecture C, D1–D6 and IP-011 remain in force.

## Wet window decision

Build the [drainage coupon](../mechanical/cad/opensource/run10_drainage_coupon.scad) for controlled comparison. Keep production geometry unchanged. The normal-incidence openEMS 0.37.0 experiment found a small reduction at fixed water volume. Water shedding is the larger opportunity, and the physical effect is unknown.

| ASA wall with 0.65 mm PTFE liner | Bare, 0.2 mm water | Coated, 0.2 mm water |
| --- | ---: | ---: |
| [1.50 mm control](../mechanical/ansys/rf_hfss_openems/outputs/openems_coated.json) | 20.763 dB | 20.773 dB |
| [1.4625 mm trial](../mechanical/ansys/rf_hfss_openems/outputs/openems_drainage.json) | 20.687 dB | 20.703 dB |

Values are maximum two-way loss over 81 samples from 77 to 81 GHz at 50 MHz spacing. The coated trial improved by 0.060 dB relative to the Run 9 uncoated window. This small change comes from wall tuning. At fixed geometry the coating increased modeled loss by about 0.01–0.02 dB. That difference is comparable to numerical and material uncertainty. Its intended function is to help water leave the aperture.

The 1.90 mm air gap and liner stay fixed. The provisional insulating siloxane layer is 5 µm with relative permittivity 2.6 and loss tangent 0.02 at 79 GHz. These inputs require supplier and coupon verification. No adhesion layer, surface texture, droplet scattering, antenna loading or phase change due to pooling was measured.

| Prescribed uniform water on the coated trial | Max two-way loss | Worst additional loss relative to dry at the same frequency |
| ---: | ---: | ---: |
| Dry | 1.130 dB | 0.000 dB |
| 5 µm | 1.958 dB | 0.906 dB |
| 10 µm | 2.759 dB | 1.779 dB |
| 25 µm | 5.065 dB | 4.207 dB |
| 50 µm | 8.533 dB | 7.675 dB |
| 100 µm | 13.820 dB | 12.962 dB |
| 200 µm | 20.703 dB | 19.844 dB |

**The 10 µm target requires 95% less retained water per unit area than a 200 µm uniform film.** The fixture must demonstrate this under spray, after ageing and with an obstructed edge control. A simple gravity film calculation for 50 mm/h normal flux and 38 mm travel gives about 55 µm at the lower edge before considering beading, wind or pinning. A 10 µm residual cannot be assumed. Additional loss is a diagnostic comparison only. The supervisor uses calibrated observed SNR and never grants radar availability based on an assumed water thickness.

[Native plot](../mechanical/ansys/rf_hfss_openems/outputs/openems_drainage.png) · [Trial samples](../mechanical/ansys/rf_hfss_openems/outputs/openems_drainage.csv) · [Control samples](../mechanical/ansys/rf_hfss_openems/outputs/openems_coated.csv)

### Fixture, sensitivity and limits

- Forty native solves covered two geometries, two meshes and ten cases per mesh including an empty guide. All reached the −100 dB stop. Surface cells were 5 and 2.5 µm, with 12.5 and 6.25 µm bulk cells. Across both geometries, the maximum mesh difference was 0.0121 dB and the largest fine-mesh difference from the transfer matrix was 0.0141 dB.
- Dry native trial maxima were −11.844 dB S11, 1.130 dB two-way loss and 34.801 dBm effective average EIRP. These meet the normal-incidence dry limits. The EIRP calculation applies one outward traversal to 35.23 dBm. Installed antenna response remains unknown.
- The analytical screen tested 135 thickness pairs and retained 69 at ±25 µm per layer. It minimized nominal 0.2 mm wet loss among dry-feasible designs. Both polarizations at 0° and 15° and the 4–6 µm coating range were checked. Worst dry values at tested corners were −10.039 dB and 1.454 dB. **The older ±50 µm tolerance failed** at −9.342 dB and 1.612 dB. These are discrete screens, with no process capability claim.
- A 15° downward normal and a 150° contact-angle target gave the best gravity-to-pinning ratio (7.08 for a 5 µL bead at 10° hysteresis). Use a 1 mm, 45° lower drip bevel and an unobstructed outlet. The OpenSCAD export checks solid geometry only. Verify tilted clearance, film distribution, both polarizations, coating durability, seal and mass before any enclosure change. A tilted full-height window cannot simply pivot inside the nominal gap.
- The 15° transfer-matrix wet screen gave 20.960 dB TE and 20.323 dB TM. These are analytical results, separate from the normal-incidence openEMS sweep. The TE result exceeds the original normal-incidence reference. See the [witness procedure](WET_RADOME_MITIGATION_SPEC.md) and [bench sheets](../validation/bench_stage1_5/sheets.md#rf).

## Native safety verification

[Zephyr 4.5.1 native_sim/native/64](../glasses/firmware_zephyr/outputs/zephyr_native_sim_report.json) exercised 64-byte ICD-07 v2 packets and a separate SNR input. A 1.99 dB drop stayed nominal. At 2.00 dB, RADAR_WET_DEGRADED inhibited radar FCW. Invalid references suppressed radar. Concurrent vision loss forced critical blanking. A fresh dry sample restored nominal behavior before shutdown. BLE-only mode at 41.5 °C, audio-only at 42.3 °C and latched shutdown at 43 °C retained priority. The trace records zero foveal pixels, a 5 ms progress gate and 8 ms modeled cutoff. Physical optical extinction remains unmeasured.

## College desktop

The [Fluent input generator](../mechanical/ansys/thermal_cfd/generate_fluent_mesh.py) produced identical LF-normalized hashes across two fresh 6,528-cell surrogate builds. The [desktop guide](../mechanical/ansys/thermal_cfd/README_RUN_FLUENT_26_1.md) covers all three 38 °C loads. Use a fresh MAPDL working directory and the [assembly macro](../mechanical/ansys/structural_fea/pod_mount_120kmh_full_assembly.mac). Retain both primary and tether load cases, five material rows per case, contour images, input hashes and logs. Review negative sentinel values and material assumptions. The new input files do not provide solver results.

| Separate release check | Current disposition |
| --- | --- |
| Fluent | FAIL · BLOCKED_MISSING_INPUT in the verified record. New mesh awaits import, UDF binding and convergence. |
| MAPDL | FAIL · OPEN_MODEL_SCOPE. Prior native evidence covers coupons only. |
| HFSS | FAIL · BLOCKED_SOLVER_UNAVAILABLE |
| Fusion 360 | FAIL · BLOCKED_AUTHENTICATION |

PHYSICAL_GATE_OPEN applies to all hardware, EMC, installed RF, optical, road, BIS and WPC verification.

## Reproduce

Use the Python interpreter with native bindings for the two openEMS commands. Run Zephyr with the configured WSL launcher on the laptop. The final pytest command must continue to expose release failures until evidence changes.

~~~powershell
python -m mechanical.ansys.rf_hfss_openems.window_tolerance
python -m mechanical.ansys.rf_hfss_openems.coated_window
python -m mechanical.ansys.rf_hfss_openems.coated_window --refined
& 'D:\tools\roadvision-native\Run-RoadVisionZephyr.cmd'
python mechanical/ansys/thermal_cfd/generate_fluent_mesh.py --check
python -m pytest -m "not release_gate"
python -m pytest -m release_gate
~~~
