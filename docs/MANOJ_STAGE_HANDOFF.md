# Manoj’s Architecture C handoff

This index connects the [master plan](ROADVISION_AI_PRO_MASTER_PLAN_V2.0.md) to the shared backlog. The project issues have no individual assignee. Issue numbers here refer to GitHub tasks. The risk register uses a separate numbering system.

Every link is a review input. Exit artifacts still require the stated measurements, approvals or records. All physical gates remain **PHYSICAL_GATE_OPEN**. HEF remains **BLOCKED_SDK_UNAVAILABLE**. Keep field activation and commercial use disabled.

Run `python -m scripts.ci.stage_readiness --check` for the current SHA-256 inventory. Use `--write` to regenerate this index after an approved plan change. Neither command contacts GitHub or changes task states.

| Stage | Required exit artifact | Related issues | Review inputs |
|---|---|---|---|
| 0 | Approved repository baseline | [#3](#task-3) | [GOVERNANCE_REVIEW_CHECKLIST.md](../docs/GOVERNANCE_REVIEW_CHECKLIST.md) |
| 0.25 | Discrepancy register and RTM | [#3](#task-3) | [DISCREPANCY_REGISTER_V2.md](../docs/DISCREPANCY_REGISTER_V2.md), [RTM_V2.csv](../docs/RTM_V2.csv) |
| 0.5 | Twelve versioned ICDs | [#3](#task-3), [#9](#task-9) | [ICD-01_camera_to_perception.md](../docs/icd/ICD-01_camera_to_perception.md), [ICD-02_radar_to_tracker.md](../docs/icd/ICD-02_radar_to_tracker.md), [ICD-03_gnss_to_clock_service.md](../docs/icd/ICD-03_gnss_to_clock_service.md), [ICD-04_dual_imu_pose.md](../docs/icd/ICD-04_dual_imu_pose.md), [ICD-05_perception_to_fusion.md](../docs/icd/ICD-05_perception_to_fusion.md), [ICD-06_fusion_to_safety_supervisor.md](../docs/icd/ICD-06_fusion_to_safety_supervisor.md), [ICD-07_pod_to_glasses_transport.md](../docs/icd/ICD-07_pod_to_glasses_transport.md), [ICD-08_safety_supervisor_to_hud.md](../docs/icd/ICD-08_safety_supervisor_to_hud.md), [ICD-09_thermal_to_power_controller.md](../docs/icd/ICD-09_thermal_to_power_controller.md), [ICD-10_ota_update_service.md](../docs/icd/ICD-10_ota_update_service.md), [ICD-11_logger_to_commercial_registry.md](../docs/icd/ICD-11_logger_to_commercial_registry.md), [ICD-12_mount_to_calibration.md](../docs/icd/ICD-12_mount_to_calibration.md) |
| 0.75 | Hazard and threat register | [#26](#task-26) | [HARA_FMEA_SOTIF.md](../docs/HARA_FMEA_SOTIF.md), [CYBERSECURITY_TARA_21434.md](../docs/CYBERSECURITY_TARA_21434.md) |
| 1 | Evidence register and claim charts | [#1](#task-1), [#15](#task-15), [#21](#task-21) | [PATENT_FTO_MATRIX_V2.md](../docs/ip/PATENT_FTO_MATRIX_V2.md), [evidence_register_v2.json](../docs/evidence_register_v2.json) |
| 1.25 | Reviewed regulatory matrix | [#2](#task-2), [#27](#task-27), [#28](#task-28) | [REGULATORY_INDIA.md](../docs/REGULATORY_INDIA.md), [BIS_CRS_WEARABLE_BATTERY_CHECKLIST.md](../docs/filings/BIS_CRS_WEARABLE_BATTERY_CHECKLIST.md), [ICAT_MANESAR_CTL_TEST_PLAN.md](../docs/filings/ICAT_MANESAR_CTL_TEST_PLAN.md), [NIDHI_PRAYAS_2_0_GRANT_DOSSIER.md](../docs/filings/NIDHI_PRAYAS_2_0_GRANT_DOSSIER.md), [WPC_ETA_77_81GHZ_GSR468E_CHECKLIST.md](../docs/filings/WPC_ETA_77_81GHZ_GSR468E_CHECKLIST.md) |
| 1.5 | Feasibility measurements | [#5](#task-5), [#6](#task-6), [#7](#task-7) | [STAGE_1_5_BENCH_PACKAGE.md](../docs/STAGE_1_5_BENCH_PACKAGE.md), [sheets.md](../validation/bench_stage1_5/sheets.md) |
| 2 | Numerical regression and model comparison report | [#20](#task-20) | [test_stage2_models.py](../tests/test_stage2_models.py), [RUN_9_COMBINED_VIRTUAL_SIGN_OFF.md](../docs/RUN_9_COMBINED_VIRTUAL_SIGN_OFF.md) |
| 2.5 | Signed feasibility review | [#20](#task-20), [#21](#task-21) | [STAGE_2_5_FEASIBILITY_REVIEW.md](../docs/STAGE_2_5_FEASIBILITY_REVIEW.md) |
| 3 | Controlled data environment | [#4](#task-4), [#18](#task-18) | [check_license_firewall.py](../scripts/check_license_firewall.py), [test_dpdp_privacy.py](../tests/test_dpdp_privacy.py) |
| 3.5 | Approved commercial dataset release | [#4](#task-4), [#18](#task-18), [#19](#task-19) | [DATASET_PROVENANCE_AUDIT.md](../docs/DATASET_PROVENANCE_AUDIT.md), [test_mixed_private.py](../tests/test_mixed_private.py) |
| 4 | Candidate model reports | [#11](#task-11), [#19](#task-19) | [R34_MIXED_TRAINING.md](../docs/R34_MIXED_TRAINING.md), [R34_PREFLIGHT.md](../ml/training/R34_PREFLIGHT.md), [mixed.py](../scripts/hardware/mixed.py) |
| 4.5 | Accelerator qualification | [#11](#task-11) | [compile_r34.py](../scripts/hardware/compile_r34.py), [export_hailo_calib_set.py](../scripts/hardware/export_hailo_calib_set.py) |
| 5 | Radar and fusion evidence | [#7](#task-7), [#8](#task-8), [#12](#task-12), [#13](#task-13), [#14](#task-14) | [time_sync.py](../pod/time_sync.py), [fusion.py](../pod/bench/fusion.py), [test_pod_fusion_and_imu.py](../tests/test_pod_fusion_and_imu.py) |
| 5.5 | Calibration and retention evidence | [#10](#task-10), [#12](#task-12), [#14](#task-14) | [ARCH_C_FIELD_READINESS.md](../docs/ARCH_C_FIELD_READINESS.md), [test_field_readiness.py](../tests/test_field_readiness.py) |
| 6 | Cross-language wire evidence | [#9](#task-9) | [hazard_packet.c](../protocol/hazard_packet.c), [hazard_packet.py](../protocol/hazard_packet.py), [test_protocol_and_rf_compliance.py](../tests/test_protocol_and_rf_compliance.py) |
| 6.5 | Transport resilience report | [#9](#task-9) | [loaded.py](../pod/bench/loaded.py), [test_link_portability.py](../tests/test_link_portability.py) |
| 7 | Firmware qualification | [#16](#task-16) | [main.c](../glasses/phase2_reference/src/main.c), [test_glasses_safety.c](../glasses/firmware_c/tests/test_glasses_safety.c) |
| 7.5 | HIL qualification | [#16](#task-16), [#24](#task-24) | [hil_replay_harness.py](../validation/hil/hil_replay_harness.py), [test_hil_replay.py](../tests/test_hil_replay.py) |
| 8 | Electronics validation | [#5](#task-5), [#22](#task-22) | [BOM.csv](../hardware/pcb/carrier/BOM.csv), [pod_carrier.net](../hardware/pcb/carrier/pod_carrier.net), [placement_review.csv](../hardware/pcb/carrier/placement_review.csv) |
| 8.5 | Pre-compliance report | [#23](#task-23), [#24](#task-24) | [POWER_HOLDUP.md](../hardware/pcb/POWER_HOLDUP.md), [ICAT_MANESAR_CTL_TEST_PLAN.md](../docs/filings/ICAT_MANESAR_CTL_TEST_PLAN.md) |
| 9 | Mechanical validation | [#10](#task-10), [#20](#task-20), [#21](#task-21) | [pod_tether_retention_spec.yaml](../hardware/mechanical/pod_tether_retention_spec.yaml), [test_run9b_college_solvers.py](../tests/test_run9b_college_solvers.py) |
| 9.5 | Controlled hardware and firmware baseline | [#5](#task-5), [#22](#task-22), [#26](#task-26) | [DAY1_DEPLOYMENT_CHECKLIST.md](../docs/DAY1_DEPLOYMENT_CHECKLIST.md), [test_day1.py](../tests/test_day1.py) |
| 10A | Scenario coverage report | [#17](#task-17), [#23](#task-23) | [test_stage10a_scenarios.py](../tests/test_stage10a_scenarios.py), [test_hardware_realworld_stress.py](../tests/integration/test_hardware_realworld_stress.py) |
| 10B | Preregistered study protocol | [#17](#task-17) | [G3_HFE_PREREGISTERED_PROTOCOL.md](../docs/G3_HFE_PREREGISTERED_PROTOCOL.md) |
| 11-G1 | Gate 1 evidence and approval | [#6](#task-6), [#20](#task-20), [#21](#task-21) | [gate1v_optics_heat.py](../virtual_gates/gate1v_optics_heat.py) |
| 11-G2 | Gate 2 evidence and approval | [#7](#task-7), [#9](#task-9), [#10](#task-10), [#23](#task-23), [#24](#task-24) | [gate2v_pod_radio.py](../virtual_gates/gate2v_pod_radio.py) |
| 11-G3 | Gate 3 evidence and approval | [#17](#task-17) | [gate3v_human_factors.py](../virtual_gates/gate3v_human_factors.py), [G3_HFE_PREREGISTERED_PROTOCOL.md](../docs/G3_HFE_PREREGISTERED_PROTOCOL.md) |
| 11-G4 | Gate 4 evidence and approval | [#25](#task-25) | [gate4v_arai_track.py](../virtual_gates/gate4v_arai_track.py) |
| 11-G5 | Gate 5 evidence and approval | [#18](#task-18), [#29](#task-29), [#30](#task-30) | [gate5v_shadow_fleet.py](../virtual_gates/gate5v_shadow_fleet.py), [DAY1_FLEET.md](../docs/DAY1_FLEET.md) |
| 11.5 | Signed safety case | [#26](#task-26) | [SIM_TO_REAL_GAP_LEDGER.md](../docs/SIM_TO_REAL_GAP_LEDGER.md), [HARA_FMEA_SOTIF.md](../docs/HARA_FMEA_SOTIF.md) |
| 12 | Production release package | [#27](#task-27), [#28](#task-28), [#30](#task-30) | [india_regulatory_dossier_2026.md](../docs/compliance/india_regulatory_dossier_2026.md), [unit_traceability_bundle.py](../validation/eol/unit_traceability_bundle.py), [test_eol_stations.py](../tests/test_eol_stations.py) |
| 12.5 | Separate deployment authorization | [#29](#task-29), [#30](#task-30) | [VALIDATION_5GATES.md](../docs/VALIDATION_5GATES.md), [test_release_acceptance.py](../validation/virtual_lab/test_release_acceptance.py) |

## Backlog acceptance criteria

| Task | Phase | Scope | Evidence needed |
|---|---|---|---|
| <a id="task-1"></a>[#1](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/1) | 1 | Stage 1 patent FTO search | Record jurisdictions, claims and counsel review. |
| <a id="task-2"></a>[#2](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/2) | 1 | Apply for DST NIDHI-PRAYAS 2.0 | Archive eligibility and application receipt. |
| <a id="task-3"></a>[#3](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/3) | 1 | Freeze Architecture C SRS | Approve limits, exceptions and test traceability. |
| <a id="task-4"></a>[#4](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/4) | 1 | Enforce Commercial License Firewall | CI rejects restricted packages and artifacts. |
| <a id="task-5"></a>[#5](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/5) | 1 | Procure MVP hardware | Record supplier revisions and incoming inspection. |
| <a id="task-6"></a>[#6](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/6) | 1 | Bench-test waveguide straylight and VLT | Demonstrate Gate 1 on reference builds. |
| <a id="task-7"></a>[#7](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/7) | 1 | Validate AWR2944 chirp configuration | Measure occupied band and all EIRP limits. |
| <a id="task-8"></a>[#8](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/8) | 1 | Implement 1 PPS time synchronization | Capture less than 1 ms hardware alignment. |
| <a id="task-9"></a>[#9](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/9) | 1 | Exercise 5 GHz 64-byte link and BLE fallback | Verify on-air profile, CRC and timeout. |
| <a id="task-10"></a>[#10](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/10) | 1 | Load-test 120 km/h dual-lock pod mount | Retain pod and verify independent locks. |
| <a id="task-11"></a>[#11](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/11) | 1 | Port RT-DETR and UFLD to INT8 | Record checkpoint provenance and NPU parity. |
| <a id="task-12"></a>[#12](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/12) | 1 | Calibrate camera-radar extrinsics | Publish residuals and recalibration conditions. |
| <a id="task-13"></a>[#13](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/13) | 1 | Measure optical entropy degradation | Validate threshold over controlled fog and glare. |
| <a id="task-14"></a>[#14](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/14) | 1 | Validate dual-IMU head/chassis decoupling | Pass mirror-check and mount-slip cases. |
| <a id="task-15"></a>[#15](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/15) | 1 | Prepare IPO provisional patent filings | Record counsel approval and filing receipt. |
| <a id="task-16"></a>[#16](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/16) | 1 | Implement minimal HUD firmware | Scope hardware blanking and foveal exclusion. |
| <a id="task-17"></a>[#17](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/17) | 2 | Run CARLA adverse-weather pilot | Archive deterministic fault-injection results. |
| <a id="task-18"></a>[#18](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/18) | 2 | Pilot consented shadow-mode fleet logging | Audit consent, redaction and withdrawal. |
| <a id="task-19"></a>[#19](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/19) | 2 | Run IndiaAI compute training | Track approved datasets, metrics and reproducibility. |
| <a id="task-20"></a>[#20](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/20) | 2 | Run pod and glasses thermal CFD/FEA | Correlate model to thermal chamber data. |
| <a id="task-21"></a>[#21](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/21) | 2 | Qualify photonics suppliers | Measure yield, VLT, uniformity and straylight. |
| <a id="task-22"></a>[#22](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/22) | 2 | Fabricate Rev-A Rogers radar PCB | Record stack-up, bring-up and emissions evidence. |
| <a id="task-23"></a>[#23](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/23) | 2 | Run fog, rain and vibration validation | Pass Gate 2 including blockage detection. |
| <a id="task-24"></a>[#24](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/24) | 2 | Run pre-compliance RF and optical tests | Archive spectra, exposure and optical reports. |
| <a id="task-25"></a>[#25](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/25) | 2 | Complete ARAI Pune closed-track validation | Obtain Gate 4 report and disposition. |
| <a id="task-26"></a>[#26](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/26) | 2 | Sign off DFMEA, PFMEA and SOTIF | Close unacceptable hazards with reviewed evidence. |
| <a id="task-27"></a>[#27](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/27) | 3 | Submit BIS CRS filing | Obtain category decision and submission evidence. |
| <a id="task-28"></a>[#28](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/28) | 3 | Submit WPC ETA filings | Cover radar and approved 5 GHz/BLE equipment. |
| <a id="task-29"></a>[#29](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/29) | 3 | Secure three anchor fleet pilot MOUs | Record three signed MOUs and data terms. |
| <a id="task-30"></a>[#30](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/30) | 3 | Run 1,000-unit PVT and 10,000 km shadow gate | Archive PVT yields and Gate 5 sign-off. |
