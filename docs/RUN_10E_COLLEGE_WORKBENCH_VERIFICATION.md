# Run 10E-R5 college ANSYS Workbench verification

Draft PR #47 includes `origin/main` `ebb73b8`. Architecture C, D1–D6 and IP-011 apply. HFSS remains `BLOCKED_SOLVER_UNAVAILABLE`. All physical gates remain `PHYSICAL_GATE_OPEN`.

## D5 insert and housing bearing seat

ANSYS SpaceClaim 2026.1.0.0 / file 2026.1.53248.53377 / API V261 verified **339.901 g** and **115.000 × 66.421 × 41.200 mm**. The insert uses Al 6061-T6 at 68.9 GPa, ν 0.33, 2,700 kg/m³ and a specified 276 MPa yield for this screen. The R4 CAD and MAPDL model already represented an aluminum key with a 240 MPa screening yield. The R5 housing includes four integral polymer bearing collars and the key retains the 2.75 mm keyway relief. Stock yield after molding, insert bonding and the physical mating fit remain unqualified. [SpaceClaim report](../mechanical/ansys/run10e/outputs/r5_cad.sha256.json) · [R5 STEP](../mechanical/cad/spaceclaim/outputs/run10e_r5_pod_d5_metal_key.step) · [6061 stock reference](https://www.hydro.com/globalassets/01-products--services/extruded-profiles/americas/ena-resources/alloy-data-sheets/hydro_2019_data_sheet_6061.pdf#page=2)

The fixture uses full native bearing-face node sets, distributed RBE3 pilots and remote elastic pads. The insert-to-housing flange uses a finite penalty bond across its mating plane. The static-equivalent loads retain gravity, the inherited 120 km/h drag envelope and the six signed 30 g directions. [MAPDL RBE3](https://ansyshelp.ansys.com/public/views/secured/corp/v251/en/ans_cmd/Hlp_C_RBE3.html)

Native MAPDL status `NATIVE_SCREEN_COMPLETED`. [Per-case MAPDL results](../mechanical/ansys/run10e/outputs/r5_pod_mapdl.sha256.json)

| MAPDL mesh | Solids | Nodes | Native release | Errors | Warnings |
|---|---:|---:|---|---:|---:|
| medium | 53027 | 128661 | 2026 R1            Build: 26.1       Update: UP20260202 | 0 | 18 |
| fine | 165210 | 307126 | 2026 R1            Build: 26.1       Update: UP20260202 | 0 | 18 |

Native contact overlap or constraint warnings were recorded on the medium, fine mesh level(s). See the solver logs in the SHA-256 index.

The table compares the worst stress over the six signed load cases on each mesh. Forces and allowable stresses are screening inputs.

| Region | Medium FoS | Fine FoS | Medium peak MPa | Fine peak MPa | Peak change % | FoS / mesh |
|---|---:|---:|---:|---:|---:|---|
| key | 2.3433 | 2.2925 | 117.78 | 120.39 | 2.2177 | PASS / PASS |
| bearing_seat | 1.1773 | 0.6906 | 21.235 | 36.2 | 70.473 | FAIL / FAIL |
| whole_housing | 1.1773 | 0.6906 | 21.235 | 36.2 | 70.473 | FAIL / FAIL |

Full structural release remains `OPEN_MODEL_SCOPE / BLOCKED_MISSING_INPUT`. Plasticity, production contact properties, physical retention, the 1–2 kHz vibration input and BGA fatigue remain open.

## Preserved native thermal results

Fluent 26.1.0 completed 500 S2S continuation iterations on the R4 thermal model. Energy imbalance was **0.791%** and energy residual was 3.84e-09. Continuity was 0.001474 and mass imbalance was 5.9155e-05%. The alternative stable mass-flux comparison **PASS**. Maximum package monitor drift over the last 100 iterations was 0.025 °C. [Preserved S2S report](../mechanical/ansys/run10e/outputs/r4_pod_s2s.sha256.json)

| Pod package envelope | Native peak °C | Screening limit °C | Comparison |
|---|---:|---:|---|
| `awr2944_2p2w_bga_envelope` | 96.748 | 140.0 | **PASS** |
| `imx8mp_3p5w` | 122.106 | 105.0 | **FAIL** |
| `hailo8l_2p0w_envelope` | 110.171 | 85.0 | **FAIL** |

Pod thermal acceptance remains open. The package envelopes give screening values. Junction-to-case correlation, external housing surface qualification, ICM-42688-P/RPi5 coverage and R5 thermal equivalence remain open.

The archived glasses screens were 25.95 °C at 25 °C ambient, 40.97 °C at 40 °C ambient with 0.189% energy imbalance, and FoS 2.56 for the reinforced nose pads. [25 °C Fluent](../mechanical/ansys/run10e/outputs/r3_glasses_25_fluent.sha256.json) · [40 °C Fluent](../mechanical/ansys/run10e/outputs/r4_glasses_40_contact.sha256.json) · [Nose-pad MAPDL](../mechanical/ansys/run10e/outputs/r3_glasses_mapdl.sha256.json)

## Drive evidence analysis

The supplied Drive folder contained eight items. The catalog review read the ZIP indexes of 6 of 6 candidate archives and counted 17,856 image entries and 21 video entries, before deduplication. The supplied evidence did not establish an approved, synchronized road stream or compatible model provenance for a real-time benchmark. The archived native Fluent monitor windows document solver convergence.

[Drive evidence summary](../mechanical/ansys/run10e/outputs/r5_drive_analysis.sha256.json)

## Local verification

Pytest returned 1421 passed, 3 failed, 9 skipped and 0 errors. [Verification JSON](../mechanical/ansys/run10e/outputs/r5_verification.json)

The hosted suite checks the committed MAPDL attestation and published hashes. Full workstation pytest also verifies the original native solver files and their hashes.

| Check | Exit code |
|---|---:|
| pytest | 1 |
| ctest | 0 |
| ruff | 0 |
| mypy | 0 |
| license_firewall | 0 |
| staged_artifacts | 0 |
| protected_sources | 0 |
| git_diff_check | 0 |
| git_staged_diff_check | 0 |

Release tests with failed checks are `validation.virtual_lab.test_release_acceptance::test_native_architecture_c_acceptance[fluent]`, `validation.virtual_lab.test_release_acceptance::test_native_architecture_c_acceptance[mapdl]`, `validation.virtual_lab.test_release_acceptance::test_native_architecture_c_acceptance[hfss]`.

Standalone virtual suite **FAIL**, 5/5 numbered stages. Loaded timer-to-sink maximum 122.84 ms. Watchdog expirations 1. [Scoreboard](../mechanical/ansys/run10e/outputs/r5_virtual.sha256.json)

Standalone virtual suite repeat **PASS**, 5/5 numbered stages. Loaded timer-to-sink maximum 0.6561 ms. Watchdog expirations 0. [Scoreboard](../mechanical/ansys/run10e/outputs/r5_virtual_retry.sha256.json)

Standalone virtual suite after PR #55 **PASS**, 5/5 numbered stages. Loaded timer-to-sink maximum 0.6265 ms. Watchdog expirations 0. [Scoreboard](../mechanical/ansys/run10e/outputs/r5_virtual_post55.sha256.json)

[R5 artifact SHA-256 index](../mechanical/ansys/run10e/outputs/r5_artifacts.sha256.json)

<!-- end-native-run10e-r5 -->

# Run 10E-R4 college ANSYS Workbench verification

Draft PR #47 includes `origin/main` `621ad99`. Architecture C, D1–D6 and IP-011 remain in force. HFSS is `BLOCKED_SOLVER_UNAVAILABLE` and all physical gates are `PHYSICAL_GATE_OPEN`.

## SpaceClaim and D5 structural screening

Native SpaceClaim 2026.1.0.0 / file 2026.1.53248.53377 / API V261 verified the pod at **339.892 g** and **115.000 × 66.421 × 41.200 mm**. The previously measured D5 stress peak at (36.000, 49.732, 4.000) mm was 198.312 MPa in element 149735 / node 269709. The R4 shoulder adds 1.5 mm of local section depth, a 2.75 mm hotspot round and 0.5 mm entry blends. The nominal bearing and top face datums are retained. A mating fit check is open.

[cad](../mechanical/ansys/run10e/outputs/r4_cad.sha256.json) · [STEP](../mechanical/cad/spaceclaim/outputs/run10e_r4_pod_d5_candidate.step)

The Parasolid import lost a named CAD body required for bonding. The verified study uses the native SpaceClaim document. [parasolid_import](../mechanical/ansys/run10e/outputs/r4_parasolid_import.sha256.json)

In the first R4 medium model, the D5 `screen_z_p` peak was at (35.000, 29.500, 4.000) mm. Element 45935 / node 104507 recorded 189.227 MPa. [keyway_hotspot](../mechanical/ansys/run10e/outputs/r4_keyway_hotspot.sha256.json)

In the first R4 fine model, the D5 `screen_z_p` peak was at (35.000, 29.364, 3.451) mm. Element 148707 / node 271517 recorded 395.828 MPa. [keyway_fine_hotspot](../mechanical/ansys/run10e/outputs/r4_keyway_fine_hotspot.sha256.json)

The second R4 revision rounds both convex keyway-mouth edges to 2.75 mm. SpaceClaim verified geometry and envelope at 339.877 g. [keyway_mouth_cad](../mechanical/ansys/run10e/outputs/r4_keyway_mouth_cad.sha256.json) · [STEP](../mechanical/cad/spaceclaim/outputs/run10e_r4_pod_d5_mouth_candidate.step)

Native MAPDL status `NATIVE_SCREEN_COMPLETED`. [pod_mapdl](../mechanical/ansys/run10e/outputs/r4_pod_mapdl.sha256.json)

| Mesh | Elements | Minimum D5 FoS | Minimum whole-pod FoS |
|---|---:|---:|---:|
| medium | 52963 | 1.2683 | 0.9304 |
| fine | 165453 | 0.60632 | 0.60632 |

D5 FoS ≥2 comparison **FAIL**. Peak refinement change was 109.18% and the maximum change across paired load cases was 112.24%. The <5% peak comparison **FAIL**.

Native MAPDL status `FAILED_MEDIUM_FOS`. [keyway_mouth_mapdl](../mechanical/ansys/run10e/outputs/r4_keyway_mouth_mapdl.sha256.json)

| Mesh | Elements | Minimum D5 FoS | Minimum whole-pod FoS |
|---|---:|---:|---:|
| medium | 53074 | 1.08 | 0.94258 |

The keyway-mouth variant screened at FoS 1.08 on the medium mesh. The medium result fails the required two-mesh comparison, so the fine case remains unrun. [keyway_mouth_stop](../mechanical/ansys/run10e/outputs/r4_keyway_mouth_stop.sha256.json)

[All R4 D5 load cases](../mechanical/ansys/run10e/outputs/r4_mapdl_key_cases.csv)

The R3 nose-pad minimum is 2.56 and clears the local 2.5 comparison. Whole-assembly structural acceptance remains `OPEN_MODEL_SCOPE / BLOCKED_MISSING_INPUT`.

## Native Fluent 26.1.0

| Run | Iteration | Continuity | Energy residual | Energy imbalance % | Skin proxy upper °C | Status |
|---|---:|---:|---:|---:|---:|---|
| [glasses_40_contact](../mechanical/ansys/run10e/outputs/r4_glasses_40_contact.sha256.json) | 680 | 8.3127e-05 | 2.7192e-09 | 0.18948 | 40.967 | `NATIVE_SCREEN_CONVERGED` |
| [pod_s2s_setup_attempt](../mechanical/ansys/run10e/outputs/r4_pod_s2s_setup_attempt.sha256.json) | OPEN | OPEN | OPEN | OPEN | OPEN | `NATIVE_SOLVER_FAIL` |
| [pod_s2s](../mechanical/ansys/run10e/outputs/r4_pod_s2s.sha256.json) | 900 | 0.0014743 | 3.8376e-09 | 0.79139 | OPEN | `NATIVE_SCREEN_CONVERGED` |

The 40 °C contact proxy ≤43 °C comparison **PASS**. The field readback covers the two pad undersides and rear temples. Skin coupling and physical qualification remain open.

`pod_s2s_setup_attempt`. ValueError: Fluent did not expose an energy relaxation factor for the coupled pseudo-transient solve

Pod envelope maxima were `awr2944_2p2w_bga_envelope` 96.75 °C, `imx8mp_3p5w` 122.11 °C, `hailo8l_2p0w_envelope` 110.17 °C, `main_pcb_envelope` 117.38 °C. The 85 °C Hailo and 105 °C i.MX8MP comparisons apply to envelope screening values. Junction calibration, ICM-42688-P and RPi5 coverage remain open.

`pod_s2s` read back Coupled coupling, body-force-weighted pressure, fluid and solid time-scale factors of 0.2 and 1.0, and energy relaxation 0.95. [Fluent 2026 R1 energy controls](https://ansyshelp.ansys.com/public/Views/Secured/corp/v261/en/flu_ug/flu_ug_sec_hxfer.html)

The pod retry read back fluid/solid pseudo scales 0.2 / 1.0 and the temperature relaxation factor 0.95. Fluent started S2S ray tracing with 269,509 native surface clusters. [pod_s2s_setup](../mechanical/ansys/run10e/outputs/r4_pod_s2s_setup.sha256.json)

The native transcript verified that Fluent computed and read the S2S view factors. [pod_s2s_view_factor_readback](../mechanical/ansys/run10e/outputs/r4_pod_s2s_view_factor_readback.sha256.json)

The 25 °C glasses contact result of 25.95 °C and the R3 shared-topology meshes remain the prior verified screens. The R4 glasses comparison uses the 43 °C project screening limit. Product safety qualification requires the physical touch-temperature test. [IEC 62368-1](https://webstore.iec.ch/en/publication/69308) · [TI AWR2944 datasheet](https://www.ti.com/lit/ds/symlink/awr2944.pdf) · [Fluent S2S mesh limitations](https://ansyshelp.ansys.com/public/Views/Secured/corp/v242/en/flu_ug/flu_ug_sec_radiation.html)

## Repository verification

Pytest returned 1373 passed, 3 failed, 9 skipped and 0 errors.

| Check | Exit code |
|---|---:|
| pytest | 1 |
| ctest | 0 |
| ruff | 0 |
| mypy | 0 |
| license_firewall | 0 |
| staged_artifacts | 0 |
| protected_sources | 0 |
| git_diff_check | 0 |
| git_staged_diff_check | 0 |

Standalone virtual suite **PASS**, 5/5 stages. [virtual](../mechanical/ansys/run10e/outputs/r4_virtual.sha256.json)

[R4 artifact SHA-256 ledger](../mechanical/ansys/run10e/outputs/r4_artifacts.sha256.json)

<!-- end-native-run10e-r4 -->

# Run 10E-R3 college ANSYS Workbench verification

Draft PR #47 was rebased onto `origin/main` `69dabb8` after PR #50 merged. The post-rebase checks use its Windows symlink handling and firmware changes. HFSS remains `BLOCKED_SOLVER_UNAVAILABLE`. Physical gates remain `PHYSICAL_GATE_OPEN`.

The R2 mass and convergence evidence is preserved below. Its 0.832% energy imbalance was measured on the pod continuation. The separately modeled glasses pads met their screening comparisons at 25°C and 40°C.

## Download the result data

The published tables contain 4,170 per-body MAPDL case rows from the R2 and R3 static studies, 173 Fluent monitor samples, and 80 Fluent component-envelope readings. The SHA-256 index lists the published files and the source result digests. It also covers four sets of compact SpaceClaim geometry and views. The 40 °C cold-restart snapshot records 340 iterations and 9.881% energy imbalance with convergence still open. [MAPDL case data](../mechanical/ansys/run10e/outputs/publication/mapdl_static_cases.csv) · [Fluent monitors](../mechanical/ansys/run10e/outputs/publication/fluent_monitors.csv) · [Component temperatures](../mechanical/ansys/run10e/outputs/publication/fluent_component_temperatures.csv) · [40 °C snapshot](../mechanical/ansys/run10e/outputs/publication/fluent_glasses_40c_retry.json) · [SHA-256 index](../mechanical/ansys/run10e/outputs/publication/index.sha256.json)

The lab retains the native solver databases, computational meshes, case and data files, and full transcripts. [CUDA training and dataset summaries](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/pull/49)

## R2 stress locations read back in MAPDL

| Assembly | Element | Node | X / Y / Z, mm | von Mises, MPa | Body |
|---|---:|---:|---|---:|---|
| glasses | 27256 | 55637 | -5.2500 / 0.5000 / -2.5714 | 394.630 | `TR90_NOSE_PAD_-5` |
| glasses | 27256 | 55623 | -4.7500 / 0.0000 / -1.2857 | 385.748 | `TR90_NOSE_PAD_-5` |
| glasses | 27563 | 56345 | 4.7500 / 0.5000 / -2.5714 | 372.117 | `TR90_NOSE_PAD_5` |
| glasses | 27563 | 56331 | 5.2500 / 0.0000 / -1.2857 | 367.278 | `TR90_NOSE_PAD_5` |
| glasses | 27247 | 55618 | -4.7500 / 0.0000 / -7.7143 | 318.096 | `TR90_NOSE_PAD_-5` |
| pod | 152910 | 293356 | 85.6000 / 50.0000 / 5.5000 | 94.461 | `M2P5_STANDOFF_88_50` |
| pod | 152910 | 293355 | 85.6000 / 50.0000 / 6.3333 | 72.022 | `M2P5_STANDOFF_88_50` |
| pod | 152850 | 292926 | 85.9215 / 26.2000 / 5.5000 | 68.885 | `M2P5_STANDOFF_88_25` |
| pod | 152850 | 292912 | 85.9215 / 26.2000 / 6.3333 | 61.117 | `M2P5_STANDOFF_88_25` |
| pod | 152832 | 292918 | 88.0000 / 22.6000 / 5.5000 | 52.901 | `M2P5_STANDOFF_88_25` |

The glasses peaks localize to the thin TR90 stems near the brow attachment. The pod peaks localize to PCB standoff sidewalls and roots. The D5 key governs the R2 pod FoS because its assigned yield is lower.
[Native hotspot evidence](../mechanical/ansys/run10e/outputs/r3_r2_hotspots.sha256.json)

## Native CAD and Fluent mesh

| CAD revision | Assembly | Mass, g | Envelope, mm | Native round faces | CAD gate |
|---|---|---:|---|---:|---|
| r3_cad_01 | pod | 339.177 | 115.000 × 66.421 × 41.200 | 8 | PASS |
| r3_cad_01 | glasses | 38.870 | 144.000 × 147.584 × 37.000 | 4 | PASS |
| r3_cad_02 | pod | 339.177 | 115.000 × 66.421 × 41.200 | 8 | PASS |
| r3_cad_02 | glasses | 39.090 | 144.000 × 147.584 × 37.000 | 4 | PASS |
| r3_cad_03 | pod | 339.177 | 115.000 × 66.421 × 41.200 | 8 | PASS |
| r3_cad_03 | glasses | 39.096 | 144.000 × 147.584 × 37.000 | 7 | PASS |
| r3_cad_04 | pod | 339.741 | 115.000 × 66.421 × 41.200 | 11 | PASS |
| r3_cad_04 | glasses | 38.870 | 144.000 × 147.584 × 37.000 | 4 | PASS |

SpaceClaim V261 used native B-rep rounds at the nose-pad and temple shoulders and at the pod boss roots. Repair and share results are recorded per operation. The selected load paths retain qualification gates for actual pad compliance, joint preload and manufactured material.

[R3 glasses STEP](../mechanical/cad/spaceclaim/outputs/run10e_r3_glasses.step) · [R3 pod STEP](../mechanical/cad/spaceclaim/outputs/run10e_r3_pod.step) · [Revised D5 candidate STEP](../mechanical/cad/spaceclaim/outputs/run10e_r3_pod_d5_candidate.step)

![R3 glasses front view](../mechanical/cad/spaceclaim/outputs/run10e_r3_glasses_front.png)

![R3 D5 pod front view](../mechanical/cad/spaceclaim/outputs/run10e_r3_pod_d5_front.png)

| Fluent CAD mesh attempt | Topology route | Volume mesh saved | Native prism control layers | Min. orthogonal quality |
|---|---|---|---:|---:|
| r3_mesh_glasses_01 | spaceclaim | FAIL | OPEN | 0.18 |
| r3_mesh_glasses_03 | spaceclaim | PASS | OPEN | 0.15 |
| r3_mesh_pod_01 | spaceclaim | FAIL | OPEN | 0.18 |
| r3_mesh_pod_02 | spaceclaim | PASS | OPEN | 0.18 |
| r3_mesh_pod_prism_01 | spaceclaim | PASS | 6 | 0.08 |

Native volume improvement `r3_mesh_pod_prism_quality_01` requested 0.16. Mesh write PASS. Minimum Orthogonal Quality =  7.99987e-02; ---------------- Volume Quality improvement of run10e_pod_cht complete in :  0.95 minutes. The final minimum Orthogonal Quality is 0.160; Minimum Orthogonal Quality =  1.60029e-01.

Mesher quality is the minimum reported by Fluent. Layer controls and achieved wall resolution need separate verification. This run retains the sealed pod. Its architecture uses i.MX8MP, with no RPi5 or open vents.

## Thermal results

Native solver versions were Fluent `26.1.0`, MAPDL `26.1` build `UP20260202`, and SpaceClaim `2026.1.0.0`.

Fluent caps polyhedral S2S clustering at one face per cluster. Radiation setup attempts and any separate convection/conduction diagnostics are recorded individually. [Fluent radiation guide](https://ansyshelp.ansys.com/public/Views/Secured/corp/v271/en/flu_ug/flu_ug_sec_radiation.html)

| Study | Status | S2S | Iteration | Continuity | Energy residual | Mass imbalance % | Energy imbalance % | Contact / max envelope °C |
|---|---|---|---:|---:|---:|---:|---:|---:|
| [r3_glasses_25_fluent.sha256.json](../mechanical/ansys/run10e/outputs/r3_glasses_25_fluent.sha256.json) | NATIVE_SCREEN_CONVERGED | Off | 700 | 8.5033e-05 | 4.6318e-10 | OPEN | 0.034871 | 25.951 |
| [r3_glasses_40_fluent.sha256.json](../mechanical/ansys/run10e/outputs/r3_glasses_40_fluent.sha256.json) | NATIVE_SOLVER_FAIL | Off | 840 | 0.32386 | 2.0719e-06 | OPEN | 166.11 | 156.85 |
| [r3_glasses_40_fresh_fluent.sha256.json](../mechanical/ansys/run10e/outputs/r3_glasses_40_fresh_fluent.sha256.json) | NATIVE_SOLVER_FAIL | Off | OPEN | OPEN | OPEN | OPEN | OPEN | OPEN |
| [r3_glasses_initial_fluent.sha256.json](../mechanical/ansys/run10e/outputs/r3_glasses_initial_fluent.sha256.json) | NATIVE_SOLVER_FAIL | OPEN | OPEN | OPEN | OPEN | OPEN | OPEN | OPEN |
| [r3_glasses_poly_s2s_fluent.sha256.json](../mechanical/ansys/run10e/outputs/r3_glasses_poly_s2s_fluent.sha256.json) | NATIVE_SOLVER_FAIL | OPEN | OPEN | OPEN | OPEN | OPEN | OPEN | OPEN |
| [r3_pod_cad_fluent.sha256.json](../mechanical/ansys/run10e/outputs/r3_pod_cad_fluent.sha256.json) | NATIVE_SOLVER_FAIL | OPEN | OPEN | OPEN | OPEN | OPEN | OPEN | OPEN |
| [r3_pod_fluent.sha256.json](../mechanical/ansys/run10e/outputs/r3_pod_fluent.sha256.json) | NATIVE_SOLVER_FAIL | OPEN | OPEN | OPEN | OPEN | OPEN | OPEN | OPEN |
| [r3_pod_prism_fluent.sha256.json](../mechanical/ansys/run10e/outputs/r3_pod_prism_fluent.sha256.json) | NATIVE_SOLVER_FAIL | Off | 400 | 0.0041113 | 1.6103e-08 | 8.2677e-05 | 1.7898 | 129.79 |
| [r3_pod_prism_initial_fluent.sha256.json](../mechanical/ansys/run10e/outputs/r3_pod_prism_initial_fluent.sha256.json) | NATIVE_SOLVER_FAIL | OPEN | OPEN | OPEN | OPEN | OPEN | OPEN | OPEN |

`r3_glasses_40_fluent.sha256.json`. Diagnostic ended after a complete native monitor block


`r3_glasses_40_fresh_fluent.sha256.json`. The 40 °C fresh-start diagnostic hit native AMG out-of-memory during its first iteration block while the fine MAPDL solve was running. The two Fluent compute ranks reported memory allocation failure before a completed monitor sample.


`r3_glasses_initial_fluent.sha256.json`. Stopped during default S2S view-factor calculation after the native mesh reported 121,019 clusters. Retried using explicit cluster-to-cluster settings. No completed thermal iterations in this attempt.


`r3_glasses_poly_s2s_fluent.sha256.json`. Native Fluent limited this polyhedral mesh to one face per surface cluster. The cluster-to-cluster view-factor calculation was stopped before thermal iteration. Continued with a separately labeled convection/conduction diagnostic.


`r3_pod_cad_fluent.sha256.json`. RuntimeError: wta(1st) to string->symbol
Error Object: #[free (3 cells)]


`r3_pod_fluent.sha256.json`. RuntimeError: ASSQ: invalid argument [2]: improper list
Error Object: 30


`r3_pod_prism_fluent.sha256.json` last pod component envelopes in °C are `awr2944_2p2w_bga_envelope` 100.584, `imx8mp_3p5w` 129.790, `hailo8l_2p0w_envelope` 121.801, `main_pcb_envelope` 126.104.


Fluid-side maximum wall y+ was OPEN. The <5 comparison was OPEN.


`r3_pod_prism_fluent.sha256.json`. Stopped the non-radiating diagnostic after a verified 400-iteration checkpoint. The next block had not produced a monitor update under shared-desktop memory pressure. Continuity remained above target, mass balance met the alternative criterion, and final energy balance and package envelopes did not meet acceptance.


`r3_pod_prism_initial_fluent.sha256.json`. The six-layer mesh failed the minimum orthogonal quality gate (mesher reported 0.08). Stopped the solver load and routed the preserved mesh through native quality improvement. No completed thermal iterations.


The 25 °C glasses run cleared the nominal contact proxy screening limit. The 40 °C warm start did not converge, and its reported maximum is the envelope temperature. Contact coupling, S2S and wall y+ remain open. Pod package envelopes are screening temperatures. The junction-to-case path and D6 IMU limit require component-level evidence. Pod energy closure requires <1% and steady temperature monitors. The Fluent release gate remains open.

A separate 40 °C cold restart launched after the fine MAPDL job released its memory. It has produced monitor samples and remains a local diagnostic. No release result has been assigned. The fresh-start memory failure and the warm-start checkpoint are both preserved.

## Structural results

| Study | Coarse / medium / fine elements | Minimum candidate FoS | Maximum medium-to-fine stress change % | FoS / mesh gates |
|---|---:|---:|---:|---|
| [r3_glasses_bilateral_mapdl.sha256.json](../mechanical/ansys/run10e/outputs/r3_glasses_bilateral_mapdl.sha256.json) | 8339 / 14218 / 30129 | 0.8562 | 10.477 | FAIL / FAIL |
| [r3_glasses_collar_mapdl.sha256.json](../mechanical/ansys/run10e/outputs/r3_glasses_collar_mapdl.sha256.json) | 7854 / 13847 / 29960 | 0.84342 | 22.991 | FAIL / FAIL |
| [r3_glasses_mapdl.sha256.json](../mechanical/ansys/run10e/outputs/r3_glasses_mapdl.sha256.json) | 7705 / 13527 / 29225 | 0.84039 | 21.02 | FAIL / FAIL |
| [r3_pod_edge_mapdl.sha256.json](../mechanical/ansys/run10e/outputs/r3_pod_edge_mapdl.sha256.json) | 29867 / 51796 / 164504 | 0.81238 | 58.293 | FAIL / FAIL |
| [r3_pod_mapdl.sha256.json](../mechanical/ansys/run10e/outputs/r3_pod_mapdl.sha256.json) | 29549 / 51049 / 163906 | 0.82394 | 44.87 | FAIL / FAIL |

| Study | Target load path | Coarse / medium / fine minimum FoS | Medium and fine ≥2 |
|---|---|---:|---|
| r3_glasses_bilateral_mapdl.sha256.json | `TR90_NOSE_PAD_` | 3.4691 / 2.5632 / 2.6108 | PASS |
| r3_glasses_collar_mapdl.sha256.json | `TR90_NOSE_PAD_` | 3.4633 / 2.5628 / 2.6066 | PASS |
| r3_glasses_mapdl.sha256.json | `TR90_NOSE_PAD_` | 3.4139 / 2.5587 / 2.5958 | PASS |
| r3_pod_edge_mapdl.sha256.json | `D5_KEYED_QUICK_RELEASE` | 3.0438 / 2.4099 / 1.2102 | FAIL |
| r3_pod_edge_mapdl.sha256.json | `REAR_316SS_SAFETY_TETHER_LUG` | 30.75 / 26.459 / 39.938 | PASS |
| r3_pod_edge_mapdl.sha256.json | `IP67_HOUSING_PROPOSAL` | 1.2806 / 0.81238 / 0.99007 | FAIL |
| r3_pod_mapdl.sha256.json | `D5_KEYED_QUICK_RELEASE` | 1.9944 / 1.7953 / 1.4026 | FAIL |
| r3_pod_mapdl.sha256.json | `REAR_316SS_SAFETY_TETHER_LUG` | 30.453 / 25.687 / 40.581 | PASS |
| r3_pod_mapdl.sha256.json | `IP67_HOUSING_PROPOSAL` | 1.257 / 0.82394 / 0.99763 | FAIL |


The [r3_glasses_candidate_hotspots.sha256.json](../mechanical/ansys/run10e/outputs/r3_glasses_candidate_hotspots.sha256.json) localizes 5096 / node 13724 to (68.000, 15.000, 2.000) mm in `TR90_CURVED_TEMPLE_1` at 31.065 MPa.

The [r3_glasses_fine_hotspots.sha256.json](../mechanical/ansys/run10e/outputs/r3_glasses_fine_hotspots.sha256.json) localizes 11059 / node 5054 to (-68.000, 122.000, 2.000) mm in `TR90_CURVED_TEMPLE_-1` at 47.597 MPa.

The [r3_pod_edge_fine_d5_keyed_quick_release_hotspots.sha256.json](../mechanical/ansys/run10e/outputs/r3_pod_edge_fine_d5_keyed_quick_release_hotspots.sha256.json) localizes 149735 / node 269709 to (36.000, 49.732, 4.000) mm in `D5_KEYED_QUICK_RELEASE` at 198.312 MPa.

The [r3_pod_medium_d5_keyed_quick_release_hotspots.sha256.json](../mechanical/ansys/run10e/outputs/r3_pod_medium_d5_keyed_quick_release_hotspots.sha256.json) localizes 43566 / node 104717 to (80.000, 50.000, 4.000) mm in `D5_KEYED_QUICK_RELEASE` at 133.682 MPa.

The MAPDL screen uses signed 30 g static equivalents, gravity, and inherited pod drag and bolt prestrain. The six load directions at each of the medium and fine densities give 24 comparisons across the two assemblies. Native contact warnings include overlapping pairs and redundant constraints eliminated by MAPDL. The tether-lug stresses reflect the modeled assembly loads. Tether arrest and fatigue require separate qualification. Full structural acceptance stays `OPEN_MODEL_SCOPE / BLOCKED_MISSING_INPUT`.

The model uses a 240 MPa reference yield for the proposed 6061-T6 key and standoffs. It retains the 160 MPa AZ91D, 40 MPa TR90 and 25 MPa housing screening values. Supplier literature reports 60 MPa for TR90 and 54 MPa for one PC/ABS grade. These are reference values pending material certificates and temperature-dependent tests. [Hydro 6061-T6](https://www.hydro.com/globalassets/01-products--services/extruded-profiles/americas/ena-resources/alloy-data-sheets/hydro_2019_data_sheet_6061.pdf#page=2) · [NADCA AZ91D reference](https://kineticdiecasting.com/NADCA-Product-Standards-for-Die-Casting.pdf#page=60) · [EMS Grilamid TR90](https://www.emsgrivory.com/fileadmin/user_upload/EMS-GRIVORY/documents/Brochures/English/Flyer_Grilamid_TR_EN_09-2024_lo.pdf#page=15) · [Covestro PC/ABS reference](https://www.covestro.com/en/products/bayblend-t65-xf-06563805)

## Verification

Pytest returned 1358 passed, 3 failed, 7 skipped and 0 errors.

| Check | Exit code |
|---|---:|
| pytest | 1 |
| ctest | 0 |
| ruff | 0 |
| mypy | 0 |
| license_firewall | 0 |
| staged_artifacts | 0 |
| protected_sources | 0 |
| git_diff_check | 0 |
| git_staged_diff_check | 0 |

Standalone virtual suite **PASS** with 5/5 gates passed. Scoreboard exceptions: none. The measured loaded timer-to-sink maximum was 0.5195 ms.
Early attempts retained in the ledger recorded a loaded latency miss and a missing PyTorch dependency. The final attempt used the installed PyTorch environment.

[R3 SHA-256 ledger](../mechanical/ansys/run10e/outputs/r3_artifacts.sha256.json). Native solver databases, meshes and logs are preserved under the ignored build directory.

<!-- end-native-run10e-r3 -->

## Archived Run 10E-R2 report

# Run 10E-R2 college ANSYS Workbench verification

Draft PR #47 targets main `e784559`. SpaceClaim verified the revised geometry. The Fluent and MAPDL release gates remain open. HFSS remains `BLOCKED_SOLVER_UNAVAILABLE`.

Before the new ANSYS runs, pytest returned 1331 passed, 5 failed and 5 skipped. The five failures were three release gates and two Windows symlink fixtures (WinError 1314).

## Revised CAD

Native version: ANSYS SpaceClaim 2026.1.0.0 / file 2026.1.53248.53377 / API V261. The AZ91D brow and TR90 temples remain. The temple roots use integral 1.5 mm-radius shoulders, and the source envelopes move forward within the cavities. The pod uses integral crossed ribs over four mount reaction points. SpaceClaim built the ribs after cutting the cavity.

| Assembly | Closed bodies | Mass estimate, g | Bounds, mm | CAD gate |
|---|---:|---:|---|---|
| pod | 58 | 338.2753 | 115.000 × 66.421 × 41.200 | PASS |
| glasses | 21 | 38.5853 | 144.000 × 147.584 × 36.000 | PASS |

[Native CAD evidence](../mechanical/ansys/run10e/outputs/r2_cad.sha256.json) · [Glasses STEP](../mechanical/cad/spaceclaim/outputs/run10e_r2_glasses.step) · [Pod STEP](../mechanical/cad/spaceclaim/outputs/run10e_r2_pod.step)

## Thermal screening

The STEP and native SCDOCX imports both failed at Apply Share Topology. The native import logs a mesh topology corruption and unmatched overlap boundaries. The fallback is a conformal rectilinear conjugate heat-transfer model with wall-clustered spacing and a simplified frame. A first pair uses a bare brow nose proxy. The next pair includes the separate TR90 pads and thin stems (85,956 hexahedra). The full-geometry prism-layer and actual skin-contact requirements remain open. The 0.65 W load is split 0.325 W per side. The AZ91D path uses 72 W/m·K and the TR90 sleeve 0.22 W/m·K. The 5 W/m²·K mixed convection condition is on the air enclosure. S2S uses 0.90 internal and 0.80 external emissivity. Published reductions in ear temperature rise informed the configuration. [Matsuhashi et al.](https://doi.org/10.3390/s20051446)

Fluent 26.1.0 ran in double precision. The pod rerun starts from the archived 55°C, 9.5 W, 120 km/h case and data. It retains that geometry and package-envelope model. Junction limits, mass balance, and updated aerodynamic loads need separate evidence.

| Native case | Iteration | Continuity | Momentum X / Y / Z | Energy residual | Energy imbalance % | Max surface +0.30°C | Last 100 drift °C | Convergence |
|---|---:|---:|---|---:|---:|---:|---:|---|
| [Proxy 25°C](../mechanical/ansys/run10e/outputs/r2_glasses_25_fluent.sha256.json) | 520 | 8.96525e-05 | 9.01379e-08 / 1.48246e-07 / 1.42499e-07 | 4.53642e-10 | 0.332309 | 60.437 | 0.0005 | NATIVE_SCREEN_CONVERGED |
| [Proxy 40°C](../mechanical/ansys/run10e/outputs/r2_glasses_40_fluent.sha256.json) | 540 | 9.40843e-05 | 4.28997e-07 / 6.94454e-07 / 6.3276e-07 | 1.69126e-09 | 0.578838 | 74.546 | 0.0022 | NATIVE_SCREEN_CONVERGED |
| [Pads 25°C](../mechanical/ansys/run10e/outputs/r2_glasses_25_pads_fluent.sha256.json) | 520 | 8.59226e-05 | 7.80672e-08 / 1.26502e-07 / 1.21206e-07 | 3.18743e-10 | 0.24925 | 60.419 | 0.0006 | NATIVE_SCREEN_CONVERGED |
| [Pads 40°C](../mechanical/ansys/run10e/outputs/r2_glasses_40_pads_fluent.sha256.json) | 540 | 8.48021e-05 | 3.46315e-07 / 5.55091e-07 / 5.06694e-07 | 1.15366e-09 | 0.127208 | 74.532 | 0.0020 | NATIVE_SCREEN_CONVERGED |
| [Pod 55°C](../mechanical/ansys/run10e/outputs/r2_pod_fluent.sha256.json) | 1100 | 0.0434916 | 7.98206e-07 / 2.69669e-06 / 9.84469e-07 | 5.3727e-08 | 0.832291 | Unavailable | Unavailable | NATIVE_SOLVER_FAIL |

Pod 55°C blocker: Stopped after completed native monitor blocks to release memory for refined MAPDL. Continuity remained above tolerance on the archived pod geometry. A new case/data checkpoint was not written.


| Glasses | Rear-ear/nose upper maximum, °C | Screening limit, °C | Margin below limit, °C | Comparison | Min. orthogonal quality |
|---|---:|---:|---:|---|---:|
| Proxy 25°C | 33.519 | 41 | 7.481 | PASS | 1.000000 |
| Proxy 40°C | 48.011 | 43 | -5.011 | FAIL | 1.000000 |
| Pads 25°C | 26.306 | 41 | 14.694 | PASS | 1.000000 |
| Pads 40°C | 41.266 | 43 | 1.734 | PASS | 1.000000 |

Glasses temperatures are surrogate surface diagnostics. The nominal target is 41.0°C including uncertainty, and 43.0°C is the stress comparison. Convergence requires all residual thresholds, verified input heat, <1% net energy imbalance and ≤0.05°C monitor range across 100 iterations. Whole-surface maxima still exceed those comparison limits near the heat sources.

| Pod component | Native envelope maximum, °C |
|---|---:|
| awr2944_2p2w_bga_envelope | 104.534 |
| imx8mp_3p5w | 133.170 |
| hailo8l_2p0w_envelope | 128.327 |
| main_pcb_envelope | 129.434 |

The i.MX8MP and Hailo envelope readings exceed the 105°C and 85°C project comparisons. Junction-to-case models are unqualified. AWR2944 (140°C operating junction ceiling), ICM-42688-P and Hailo (85°C project comparisons) remain open. The archived pod lacks a modeled RPi5. [TI AWR2944 datasheet](https://www.ti.com/lit/ds/symlink/awr2944.pdf)

## Structural screening

[Five archived hotspot elements per assembly](../mechanical/ansys/run10e/outputs/r2_hotspots.sha256.json) were recovered from the original modal stress tensors and coordinates at peak time. The glasses hotspots cluster at the rigid nose-pad boundary. Pod hotspots cluster at the PCB standoffs while the housing governs FoS.

MAPDL 2026 R1 (Build 26.1, UP20260202) ran the linear model with distributed provisional head springs and 30 g equivalent static loads on the signed axes. Pulse duration and the ISO PSD response remain outside this rerun. The pod includes gravity and the 3.9445 N analytical drag envelope. Candidate yield values are provisional.

| Model | Coarse/refined elements | Min candidate FoS, coarse/refined | Refined governing body | Largest peak stress change % | Mesh / FoS gates |
|---|---:|---:|---|---:|---|
| [glasses](../mechanical/ansys/run10e/outputs/r2_glasses_mapdl.sha256.json) | 7070 / 27687 | 0.0937 / 0.0909 | `TR90_NOSE_PAD_-5` | 24.791 | FAIL / FAIL |
| [pod](../mechanical/ansys/run10e/outputs/r2_pod_mapdl.sha256.json) | 25487 / 153239 | 0.6365 / 0.8422 | `D5_KEYED_QUICK_RELEASE` | 50.127 | FAIL / FAIL |

Full-assembly MAPDL acceptance remains `OPEN_MODEL_SCOPE / BLOCKED_MISSING_INPUT`. The >1,000 Hz PSD extension, exact BGA inputs and physical retention remain open.

## Verification and preserved evidence

Final pytest returned **1331 passed, 5 failed, 5 skipped and 0 errors**. The unfiltered log retains any Windows symlink privilege failures. The Linux tests remain intact.

| Check | Exit code |
|---|---:|
| pytest | 1 |
| ctest | 0 |
| ruff | 0 |
| mypy | 0 |
| license_firewall | 0 |
| staged_artifacts | 0 |
| protected_sources | 0 |
| git_diff_check | 0 |
| git_staged_diff_check | 0 |

The standalone suite returned 5/5 virtual gates. Overall scoreboard: PASS. Virtual gate badge: `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)`. Physical acceptance remains open for every stage. D4 registries and the IP-011 firewall match main.

Shielded RL p95 was 0.0544 ms on the retry against a <0.2 ms target. The earlier measured p95 was 0.3037 ms.

The R2 source entry points are `mechanical.cad.spaceclaim.run10e --r2`, `mechanical.ansys.run10e.r2_thermal_mesh`, `r2_fluent`, `r2_thermal_fields` and `r2_structural`. Each launcher creates a separate local work directory.

Native transcripts, binaries and project files are under ignored build directories. [SHA-256 ledger](../mechanical/ansys/run10e/outputs/r2_artifacts.sha256.json). Source reports link to additional native artifact hashes.

<!-- end-native-run10e-r2 -->

## Archived Run 10E-R1 report

# Run 10E - College native ANSYS Workbench verification

**RELEASE BLOCKED.** SpaceClaim CAD checks pass. Native Fluent screening failed thermal/convergence acceptance. Native full-geometry MAPDL screening executed; full-assembly acceptance stays **OPEN_MODEL_SCOPE / BLOCKED_MISSING_INPUT**. HFSS stays **BLOCKED_SOLVER_UNAVAILABLE**. HFSS is not the only failing virtual release gate.

Feature branch `feat/run10e-college-ansys-spaceclaim`. Native execution baseline main `74f82cc89dd44daae6b9200baa5c4a62ac4ea0ac`; integrated main `e11593caf9af7030317896e33b972f57e1cbc4af`. Draft PR for Vasanth's review; auto-merge OFF; no direct push to main.

## Gate dispositions

| Gate | Native execution | Requirements | Strict release test |
|---|---|---|---|
| spaceclaim | `NATIVE_SOLVER_PASS` | `PASS` | **PASS** |
| fluent | `NATIVE_SOLVER_FAIL` | `OPEN_MODEL_SCOPE` | **FAIL** |
| mapdl | `NATIVE_SOLVER_PASS` | `OPEN_MODEL_SCOPE` | **FAIL** |
| hfss | `BLOCKED_SOLVER_UNAVAILABLE` | `OPEN` | **FAIL** |

`NATIVE_SOLVER_PASS` identifies verified native execution. MAPDL execution success does not override open qualification or failed candidate safety factors. All physical gates remain open.

## Installed software

| Application | Exact executable | Version evidence |
|---|---|---|
| spaceclaim | `C:\Program Files\ANSYS Inc\v261\scdm\SpaceClaim.exe` | product 2026.1.0.0; file 2026.1.53248.53377; API V261 |
| workbench | `C:\Program Files\ANSYS Inc\v261\Framework\bin\Win64\RunWB2.exe` | product 26.1; file 26,01,00,2026020218 |
| fluent | `C:\Program Files\ANSYS Inc\v261\fluent\ntbin\win64\fluent.exe` | native 26.1.0; installed Build Id 10262 / 2026 R1 |
| mapdl | `C:\Program Files\ANSYS Inc\v261\ansys\bin\winx64\ANSYS261.exe` | 2026 R1            Build: 26.1       Update: UP20260202 |

SpaceClaim and Workbench executed without Fusion authentication. Fusion is retired from the active CAD validator; Run 9 authentication evidence remains historical via `legacy_run9b_reports.py`. No native HFSS executable was found. The inherited 210/210 converged native openEMS solves and all `openems_*` files are unchanged.

Initial glasses Fluent startup predates transcript capture. Native readback with the same installed executable independently verified 26.1.0; the later pod session captures its version directly. This limitation is explicit in the JSON.

## Inputs and frozen governance

Inspected `origin/feat/run10b-realtime-training` at `1935ffeb774149194699e8d08b7adc6890991ed8` and its college handoff. The original 17-file manifest is unavailable: **0/17 / BLOCKED_MISSING_INPUT**. The repository generator actually produces **14 files**, including the 6,528-cell mesh. All **14/14** matched independent regeneration after LF normalization. This is separate from verification of the missing original bundle.

See [input hashes](../mechanical/ansys/run10e/outputs/inputs.sha256.json), [original baselines](../mechanical/ansys/run10e/baselines.json) and [authorized screening inputs](../mechanical/ansys/run10e/screening_inputs.json). Architecture C and D1-D6 source documents are unchanged by this PR relative to integrated main. Upstream policy amendments are retained verbatim. Both IP-011 quarantined datasets remain blocked from commercial paths; this change does not relax the firewall. Native mechanical inputs and solver artifacts retain their original recorded hashes; software verification was rerun after integration.

| Unchanged protected source | SHA-256 of checked-out bytes |
|---|---|
| `docs/SRS_ARCHITECTURE_C.md` | `9d790101b05591e87350908a6d206abdca6abb2659b403f906029fee6ab4be4a` |
| `docs/ROADVISION_AI_PRO_MASTER_PLAN_V2.0.md` | `e7197116e1f7724e5862a4f9ec5ccccf68c96ea54bc51d534cc2793f1987c360` |
| `scripts/check_license_firewall.py` | `58969958aabfa98c2a4118730cd5cd8e76714a9bd141bce7385ba0bb9e9ffcb4` |

## Native SpaceClaim geometry

The V261 interpreter executed `build_run10e.scscript` through its bootstrap. Native 2026 files are `.scdocx`, kept locally. Compact STEP exports and orthographic PNGs are committed. Per-body Named Groups are available. Kernel checks show closed manifold solids, zero naked edges and zero detected solid interference above the 1e-4 mm^3 reporting floor.

| Product | Bodies | Conservative mass estimate g | Bounding box mm | Mass headroom g |
|---|---|---|---|---|
| pod | 58 | 338.013385 | 115.000000 x 66.420897 x 41.200000 | 1.986615 |
| glasses | 21 | 38.767346 | 144.000000 x 147.584073 x 36.000000 | 5.232654 |

Volume/centroid-derived radome: ASA 0.900000 mm, PTFE 0.350000 mm, gap 1.900000 mm, tilt 15.000000 deg; four drip-frame edges. Four disjoint air regions separate the exterior, sealed cavity and two pad pockets.

Masses combine native volumes, assigned screening densities and conservative 20 g / 226 g payload allowances. They are not weighed production masses. VLT/haze, optical performance in use, IP67/IP68 and magnet/suction retention remain physical gates. [CAD evidence](../mechanical/cad/spaceclaim/outputs/run10e_cad_report.json) includes native/export hashes.

## Fluent: failed thermal and convergence checks

The repository 6,528-cell glasses U-frame surrogate ran with the compiled UDF, seven coupled interfaces and three contact patches. Each case ran 2,000 iterations at 38 C. These are unconverged diagnostics; accepted root skin temperature remains null.

| Power W | Raw skin C | Skin +0.30 C | Continuity residual | Energy residual | Energy imbalance |
|---|---|---|---|---|---|
| 0.6500 | 57.00683 | 57.30683 | 0.0164815094 | 8.03583081e-08 | 0.117214% |
| 0.5625 | 54.48980 | 54.78980 | 0.0107366446 | 6.05734265e-08 | 0.094283% |
| 0.5000 | 52.64938 | 52.94938 | 0.00675655562 | 3.41456334e-08 | 0.124664% |

At 0.65 W the diagnostic upper skin value is **57.30683 C**, 16.30683 C above frozen C-03 (41.0 C); margin to the project's 43 C comparison is -14.30683 C. Neither unchanged 41.0 C nor requested 41.1 C is met. Continuity fails <1e-4. The project 43 C comparison is not a universal IEC certification determination.

The sealed pod mesh has **1,359,611 cells**, minimum orthogonal quality **0.20003157**, 55 solid/4 fluid zones and a successful native grid check. It uses CAD revision 09; final revision 10 adds three drip-frame pieces and is not aerodynamically validated by this run.

Native pod SST screening applies 9.5 W (AWR2944 2.2, i.MX8MP 3.5, Hailo 2.0, remaining 1.8 W), 55 C roof/ambient and 120 km/h dry airflow. The remaining 1.8 W is distributed in the PCB envelope, not resolved camera/GNSS/DC-DC packages. No liquid monsoon film is resolved.

After 1000 iterations: continuity **0.00651633517** (FAIL <1e-4), energy residual 2.20485457e-08, net energy imbalance **52.544085%** (FAIL <1%), normalized mass imbalance 9.94837475e-08. Diagnostic drag **2.3681301 N**; 70,174 pressure facets exported locally. Low energy residual alone does not establish conservation.

| Package envelope | Unconverged diagnostic C |
|---|---|
| `awr2944_2p2w_bga_envelope` | 101.39459 |
| `imx8mp_3p5w` | 129.97040 |
| `hailo8l_2p0w_envelope` | 125.45024 |
| `main_pcb_envelope` | 126.30635 |

Envelope maxima are not qualified Tj/Tc. i.MX/Hailo diagnostics exceed 105/85 C comparisons; IMX585 acceptance is unavailable. TI's verified AWR2944 operating Tj ceiling is 140 C; the prior 125 C project comparison is retained separately. Neither is verified by this unqualified envelope model. See [Fluent evidence](../mechanical/ansys/run10e/outputs/fluent_summary.json), residual CSV and pod hashes.

## Native full-geometry MAPDL screening

Final SpaceClaim revision 10 was imported by Workbench/Mechanical, meshed at 2.5 mm global size and exported as native MKS quadratic solids with bonded MPC contacts. Pod and glasses are separately fixtured subassemblies; electronics are bonded equivalents, not detailed solder-ball models.

| Product | Bodies | Solid elements / nodes | First / 60th mode Hz |
|---|---|---|---|
| glasses | 21 | 6,795 / 20,283 | 37.301982417 / 4042.140086503 |
| pod | 58 | 25,155 / 78,402 | 129.653634476 / 4181.337080683 |

Selected native preparation/static/modal/thermal/field/PSD/shock phases: **30**, fatal errors **0**, warnings **169**. Native shape and MPC/fixture overconstraint warnings remain in the logs; this is not a qualified mesh/contact model. Failed setup attempts and rejected earlier PSD exports are preserved locally. The earlier pod model also misclassified a camera seal as the metal barrel; its dynamics are rejected. Selected pod screening reruns the corrected compliant-seal material mapping. A later -X shock attempt failed with an incomplete ESAV cache while concurrent phases were active; source/copy hashes differed. Two linked retry launches also failed: incorrect MODDIR/TRNOPT ordering, then the native runtime's rejection of OS read-only file handles. These were corrected, with separate serial inputs and source hashes checked after all runs. All six selected shock cases were rerun serially from a separate hash-verified input basis preserved from the successful corrected +X case. The failed attempt is retained, not counted as a pass.

### Authorized assumptions

- ISO 16750-3:2012 Test IV sprung-mass profile: 10/400/1000 Hz at 30/0.2/0.2 (m/s^2)^2/Hz, independent XYZ, 2% damping (`SCREENING_ASSUMPTION`). Eight hours per axis is a reference exposure, not physical testing or simulated fatigue-life proof.
- 30 g / 11 ms half-sine in all six signed directions. Native MSUP includes the first mode above 2000 Hz, >=20 integration steps per highest modal period, and a 0.2 s response window. This does not close the prior 50 g qualification envelope.
- Equivalent 1.6 mm hybrid FR-4/RO3003 carrier and ALT0266 12 x 12 mm / 0.65 mm pitch AWR2944 package. No unverified BGA solder law or >1000 Hz PSD extension was invented.
- Four equivalent M3 chassis fixings, provisional 5.03 mm^2 area / 6 mm grip, nominal 100 N thermal prestrain and 1e8 N/m XYZ bearings. Four M2.5 PCB standoffs remain separate geometry. Bonded gasket/joints, 0.75 mm pinball and 20 mm remote antenna-board support remain provisional.
- Rigid worn glasses nose/rear-temple fixture; distributed MASS21 payload; inherited 3.9445 N analytical aero envelope, not the unconverged CFD force.
- Unprestressed linear modal basis. Separate uniform 38/55 C thermal strain against 20 C reference, not an imported qualified CFD temperature field.

### Native statistical PSD results

Corrected export reads `SET,3,1`, `RSYS,SOLU`, with an explicit constrained-node `SED` component. Missing-component/incorrect-MCOM attempts are rejected. Only component displacement sigma is reported; no USUM confidence claim or von Mises reconstruction from independent sigma components. Native PSD equivalent stress follows the solver's statistical formulation and is not Gaussian signed stress.

Intermediate points refine the same approved piecewise log-log profile entirely within 10-1000 Hz. Earlier sparse-curve negative-covariance warnings are rejected, not treated as valid RMS evidence.

| Product / base axis | Native PSD equivalent stress MPa | Max UX / UY / UZ sigma mm | Covariance valid |
|---|---|---|---|
| glasses / X | 52.82061600 | 1.84516845 / 0.12014998 / 0.08082158 | YES |
| glasses / Y | 4.39544800 | 0.03906037 / 0.09343899 / 0.04032101 | YES |
| glasses / Z | 11.52639500 | 0.05665755 / 0.30564626 / 0.20957286 | YES |
| pod / X | 36.07956000 | 0.03809317 / 0.04278539 / 0.07663389 | YES |
| pod / Y | 44.42854400 | 0.04482238 / 0.07119917 / 0.11436579 | YES |
| pod / Z | 56.11338000 | 0.04667307 / 0.05708852 / 0.10385293 | YES |

### Half-sine shock results

Actual native six-component modal stress tensors are superposed using native `.mcf` coordinates and the ambient static tensor baseline. Von Mises follows tensor addition. The maximum below is over element-average tensors and sampled time, not an integration-point maximum. Candidate yields are provisional and exclude brittle/unspecified materials and beam-fastener qualification; qualified FoS remains null.

| Product / shock | Peak element-average VM MPa | Global deflection mm | Candidate minimum FoS | >=2 |
|---|---|---|---|---|
| glasses / -X | 100.680798 | 8.447512 | 0.397295 | **FAIL** |
| glasses / +X | 104.097822 | 8.588245 | 0.384254 | **FAIL** |
| glasses / -Y | 6.985787 | 0.458553 | 5.059925 | candidate only |
| glasses / +Y | 6.728380 | 0.835983 | 5.047911 | candidate only |
| glasses / -Z | 17.807957 | 1.451699 | 2.246187 | candidate only |
| glasses / +Z | 14.696692 | 1.410311 | 2.721701 | candidate only |
| pod / -X | 68.597238 | 0.736514 | 2.122047 | candidate only |
| pod / +X | 73.361687 | 0.707098 | 2.063442 | candidate only |
| pod / -Y | 74.811084 | 0.793083 | 2.122591 | candidate only |
| pod / +Y | 67.464010 | 0.788799 | 1.590314 | **FAIL** |
| pod / -Z | 69.513967 | 0.870071 | 2.118980 | candidate only |
| pod / +Z | 66.244742 | 0.639960 | 1.461932 | **FAIL** |

Large lateral glasses response and candidate stress above provisional TR90 yield exceed linear small-deflection qualification validity. They identify risk, not a validated fracture or permanent-set prediction. Global displacement does not verify the +/-0.05 mm coupler relative datum.

| Uniform ambient thermal-strain screen | Native element-max VM MPa | Global deflection mm | Candidate FoS |
|---|---|---|---|
| glasses | 55.606203 | 0.262137 | 2.339431 |
| pod | 412.078628 | 0.303484 | 0.388275 |

Solved equivalent pod bolt axial forces N: **-177.83737183, -182.99562073, -188.18681335, -182.57156372**; not replaced with nominal target values.

The inherited limited pod/mount/strap diagnostic remains separate: minimum FoS **1.01635952 <2**, governing released-base ASA path. Full-model independent secondary-tether qualification remains open.

**Full-assembly acceptance stays OPEN** for >1000 Hz PSD extension, exact hybrid PCB/BGA stackup and fatigue acceptance, qualified materials/joints/mesh, coupler datum, 50 g and independent retention. No zero-yield, solder-life, fracture or healing claim. [MAPDL evidence](../mechanical/ansys/run10e/outputs/mapdl_summary.json) lists every selected native phase.

## Verification

Unfiltered pytest: **1248 passed, 5 failed, 0 errors, 4 skipped** (1257 total). Blocked gates are real failures, never skips/xfails. Nonrelease failures: **2**.

| Check | Exit code | Result |
|---|---|---|
| pytest | 1 | **FAIL** |
| ctest | 0 | PASS |
| ruff | 0 | PASS |
| mypy | 0 | PASS |
| license_firewall | 0 | PASS |
| staged_artifacts | 0 | PASS |
| protected_sources | 0 | PASS |
| git_diff_check | 0 | PASS |
| git_staged_diff_check | 0 | PASS |

Fresh strict C build uses `-Wall -Wextra -Werror -pedantic -UNDEBUG`; CTest 3/3. Pytest uses that C executable through `ROADVISION_C_TEST_EXE`. Mypy excludes generated solver outputs/build copies only. Strict license/IP-011 firewall: 0 findings. [Verification JSON](../mechanical/ansys/run10e/outputs/verification.json) retains command/log hashes.

Failed tests:

- `tests.test_road_conversion::test_bad_inputs[symlink]`
- `tests.test_run10g::test_no_implicit_permission[symlink]`
- `validation.virtual_lab.test_release_acceptance::test_native_architecture_c_acceptance[fluent]`
- `validation.virtual_lab.test_release_acceptance::test_native_architecture_c_acceptance[mapdl]`
- `validation.virtual_lab.test_release_acceptance::test_native_architecture_c_acceptance[hfss]`

Upstream nonrelease platform skips (no native release gate is skipped):

- `tests.test_arch_c_stack::test_kernel_edges`: Linux kernel ioctl ABI
- `tests.test_arch_c_stack::test_v4l2_controls_and_erase`: Linux kernel ioctl ABI
- `tests.test_day1::test_process_slot`: Linux service ABI
- `tests.test_day1::test_scheduler_setup_restores_affinity_on_fault`: Linux affinity

The Windows account lacks SeCreateSymbolicLinkPrivilege; two upstream symlink rejection fixtures fail with WinError 1314 before reaching their validators. This is an environment blocker, retained as a failure. The reviewed notebook hash was preserved by restoring exact committed bytes after Windows line-ending conversion; its review pin was unchanged.

Strict SpaceClaim proof verifies original local native execution/export hashes. A machine/CI without those ignored files will fail native-proof checks; summaries alone do not recreate proof.

## SHA-256 and retained artifacts

Native databases, meshes, projects, case/data and solver results remain ignored under `build/run10e/`. Raw logs remain local; summaries publish hashes without workstation/license identifiers. Only scripts, lightweight JSON/CSV/PNG and compact STEP are committed. [Complete ledger](../mechanical/ansys/run10e/outputs/native_artifacts.sha256.json) includes selected results and unsuccessful setup logs.

| Key artifact | SHA-256 |
|---|---|
| `mechanical/ansys/run10e/outputs/inventory.json` | `e1d0507082a404a1da4e057ee59f82cd0adaabb057dde88b71542d34ab333e4c` |
| `mechanical/ansys/run10e/outputs/inputs.sha256.json` | `78fb7cab9e3ea9ecd423efe5f42cf894d564e7680659d67fdd620968d1282449` |
| `mechanical/ansys/run10e/outputs/mapdl_summary.json` | `0f68a612d00241c0bc9143b0ac645cc80b43574aa06b5cab5193ff183034cb29` |
| `mechanical/ansys/run10e/outputs/fluent_summary.json` | `c91e862d41bd15c4906fc50afa8a56308bd2daa7ac26adf3b1c6cafdd05e52fc` |
| `mechanical/ansys/run10e/outputs/verification.json` | `5c3ff3888d2f0070393ac8eb5c447e0c39d039e23b4ed3d7954b01dc96f6a81e` |
| `mechanical/ansys/run10e/outputs/full_glasses_screening.sha256.json` | `1c5e3707b5bca6485e16b52b323fa9355c79207544b2e23bdc297d858a863353` |
| `mechanical/ansys/run10e/outputs/full_pod_screening.sha256.json` | `0bb89e1dd047951e2c77aca6a3f3dae667dbc1716baf20686cf7ba66007156ec` |
| `mechanical/ansys/run10e/outputs/native_artifacts.sha256.json` | `56c8156220ac0f5413fe12c29ecf828d64d45703d47d4b14c3dedaada83e72e7` |
| `build/run10e/spaceclaim_10/run10e_glasses.scdocx` | `e71e9798d7b2ba0421567ef90eee21b36aa1f16ad85bed01485242365da867e8` |
| `build/run10e/spaceclaim_10/run10e_glasses.step` | `0dc32e3ddd0f56319f3b676b5f95c445b37c7d08ae01061de117a0e9a780bb68` |
| `build/run10e/spaceclaim_10/run10e_glasses_cht.scdocx` | `1a94d57187d5bfd5b1398202741ae9597f01927a79adda48d950a48e1212ac03` |
| `build/run10e/spaceclaim_10/run10e_glasses_cht.step` | `05051a31c3271701158303f403e761601e8bc60fa2c335ce0a9782176df1eb1b` |
| `build/run10e/spaceclaim_10/run10e_pod.scdocx` | `a09cb78af0980fc8950d888c7846d32956e01852028eb7635def8023a6c1e5f2` |
| `build/run10e/spaceclaim_10/run10e_pod.step` | `4f91e4ac16e7a9ccc8819d8e5b00b49371617c4a0d603696e53c00ed7f409cd5` |
| `build/run10e/spaceclaim_10/run10e_pod_cht.scdocx` | `c527b2e1a01cedd35d2f8b4504ca1dc414e0535d2c1c8b03704083880552b8b4` |
| `build/run10e/spaceclaim_10/run10e_pod_cht.step` | `180c9ff9b2f08a64872fa45d7cf50afd3b17889ec796c8efb1de96fd7b10eaac` |
| `build/run10e/dynamics_glasses_01/modal.mode` | `3e99168860c0d60cbf26c0ce69f399f8a32a69e844a85b24964a725d70fcb3c6` |
| `build/run10e/dynamics_glasses_01/modal.out` | `380e2de76332e25e831c62d7fb87a2b8dd3497e8d6aa7a2ffb3fb473178823a7` |
| `build/run10e/dynamics_pod_01/modal.out` | `88ba63784d4c787fe9eb0cc1300b01371dd4095a5f5e0eaa5c37d02f459603d1` |
| `build/run10e/dynamics_pod_02/modal.mode` | `7008f41590631e53803bb89a7018a3a9ab074a13d497500f5c9e1312c88c7d14` |
| `build/run10e/dynamics_pod_02/modal.out` | `e713050de32053f386bc7ee59510c19c926e84e54d96f36955a3a0b00eaa729a` |
| `build/run10e/dynamics_pod_shock_03/modal.mode` | `1b4b5f0c92fa7fa0c4149a4b5652471d37b119e986849d07b89d908222e4da79` |
| `build/run10e/pod_screen_04/pod.cas.h5` | `df74cbe31ff4692246bce5ced858bd7800518bc47228f62ecee74a035247d3db` |
| `build/run10e/pod_screen_04/pod.dat.h5` | `b4c1d1c2aeba4daf139ac3c5ca6fab15ff5ae2bb45bc0d81dc6ca02b5690e6c6` |
| `build/run10e/thermal_glasses_01/thermal.out` | `dbd5874c0ffc78cd68f834b19fe60a0579e3471eb3b7cb2b7ec4199753ce17ef` |
| `build/run10e/thermal_glasses_01/thermal.rst` | `923a7b9f706bd0274d89d0c2f1e728b501b433f35a52b4b03f8fe58aace55f3d` |
| `build/run10e/thermal_pod_01/thermal.out` | `96730af4750930fa6c4152e6920d45bda9b7379b8dd62b01e0119a3d6fce0dc9` |
| `build/run10e/thermal_pod_02/thermal.out` | `984018c0272eb59628032e3b235807b3acc85d6b29eea05d05d8601ca7499d58` |
| `build/run10e/thermal_pod_02/thermal.rst` | `db7eb24ba9123a7da4ab054ed5398a3763f0fd05818566bcebb4aa1c9add4490` |

## Physical gates

- Stage 1.5: `PHYSICAL_GATE_OPEN`
- Stage 4.5: `PHYSICAL_GATE_OPEN`
- Stage 7.5: `PHYSICAL_GATE_OPEN`
- Stage 8/8.5: `PHYSICAL_GATE_OPEN`
- Stage 9: `PHYSICAL_GATE_OPEN`
- G1-G5: `PHYSICAL_GATE_OPEN`
- GOV-01: `PHYSICAL_GATE_OPEN`
- Stage 8: `PHYSICAL_GATE_OPEN`
- Stage 8.5: `PHYSICAL_GATE_OPEN`
- G1: `PHYSICAL_GATE_OPEN`
- G2: `PHYSICAL_GATE_OPEN`
- G3: `PHYSICAL_GATE_OPEN`
- G4: `PHYSICAL_GATE_OPEN`
- G5: `PHYSICAL_GATE_OPEN`
- Stage 12 BIS/WPC: `PHYSICAL_GATE_OPEN`
- hardware: `PHYSICAL_GATE_OPEN`
- EMC: `PHYSICAL_GATE_OPEN`
- optical_lab: `PHYSICAL_GATE_OPEN`
- BIS_WPC: `PHYSICAL_GATE_OPEN`

## Reproduction and review

Use new isolated work directories and the recorded v261 executables. The supplied `prepare_inputs`, SpaceClaim `run10e`, `run_fluent`, `mesh_cad`, `pod_screen`, `export_screening_mesh`, `full_screening`, `dynamics` and `post_screening` modules expose CLI arguments. Selected directory names are recorded in MAPDL JSON and `screening_report.SELECTED`. After native runs:

```powershell
python -m mechanical.ansys.run10e.screening_report
python -m mechanical.ansys.run10e.collect_native --cad-work build/run10e/spaceclaim_10
python -m mechanical.ansys.run10e.verify --work build/run10e/verification_NEW --firmware build/run10e/firmware_03
python -m mechanical.ansys.run10e.write_report
python -m mechanical.ansys.run10e.audit
```

Collectors require actual native files and do not synthesize missing results. Verification exits nonzero while release gates fail. Source snapshots/decks are hashed in the local ledger.

References: [ISO 16750-3:2012 preview, Table 7](https://cdn.standards.iteh.ai/samples/58049/7b18ead72b7f4b4e97f72f4b8fd8d185/ISO-16750-3-2012.pdf), [TI AWR2944 datasheet](https://www.ti.com/lit/ds/symlink/awr2944.pdf), [ANSYS 2026 R1 PSD statistics/result organization](https://ansyshelp.ansys.com/public/Views/Secured/corp/v261/en/ans_str/Hlp_G_STR6_8.html), [SED component requirement](https://ansyshelp.ansys.com/public/Views/Secured/corp/v261/en/ans_cmd/Hlp_C_SED.html).

Sign out of GitHub on this shared college PC after reviewing the draft PR.
