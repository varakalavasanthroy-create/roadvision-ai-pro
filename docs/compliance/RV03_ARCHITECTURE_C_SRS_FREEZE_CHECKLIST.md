# RV-03 · Architecture C requirements freeze review

**PENDING_FORMAL_FREEZE** · Driver advisory only. No vehicle control, fabrication, energized RF or road release is authorized. Each virtual screen below has scope **VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)**.

Review the [Master Plan v2.0](../ROADVISION_AI_PRO_MASTER_PLAN_V2.0.md), [system requirements](../SRS_ARCHITECTURE_C.md), [RTM](../RTM_V2.csv) and [ICDs](../icd/) together. The baseline is main `5e2c158`, including the [subsequent surge analysis](../reports/twin_v4/rv22_surge.json) from `8e1d4fe` for the power review. For each row attach the candidate commit, report ID, configuration, instrument uncertainty, deviation number if applicable, responsible reviewer, signature and date. Blank evidence and approvals block freeze.

## Requirement review

Numbers 1V–5V refer to [virtual prequalification](../VIRTUAL_5GATE_PREQUALIFICATION.md). A gate link identifies the relevant screen, even where it covers only a model or policy. R1–R4 identify the regulatory checks below. All unchecked fields remain `PENDING_FORMAL_FREEZE`.

| ID | Decision and acceptance limit | Existing evidence and scope | Required evidence and signatory |
|---|---|---|---|
| C-01 | D2 · Complete eyewear ≤44 g and ≤0.65 W active | 1V [heat model](../../virtual_gates/gate1v_optics_heat.py), ICD-09, R4 | [ ] Mechanical and electrical leads attach calibrated mass and peak power traces including chime and radio |
| C-02 | D2 · Clear VLT ≥85%, haze ≤3%, red Q ≥0.80, other signal Q ≥0.60 | 1V [night controls](../../glasses/optics/night.py), ICD-08, R4 | [ ] Optics lead signs full Rx, display and failed-power spectra across the eyebox |
| C-03 | D2 · Hottest worn contact ≤41.0 °C at 38 °C ambient including uncertainty | 1V thermal estimate, [feasibility review](../STAGE_2_5_FEASIBILITY_REVIEW.md), ICD-09 | [ ] Thermal lead signs worst dual-probe soak, lag, solar and preventive derating. The 41.5 °C trip alone is too late |
| C-04 | D5 · Keyed ≤340 g IP67 pod, independent 120 km/h retention, invalidate each removal | 2V [mount controls](../../tests/test_field_readiness.py), ICD-12 | [ ] Mechanical lead supplies measured mass, immersion, vibration, secondary pull and remount residuals |
| C-05 | D2 · Reverse, fuse and transient protection for 12/24 V | 2V [9–32 V audit](../../scripts/hardware/rv22_tvs.py), ICD-09 | [ ] Power lead clears SURGE_HOLD with coordinated ratings, tolerances and hot fault waveforms. Hold assembly |
| C-06 | D1/D3 · First relevant capture to visible alert ≤120 ms including confirmation, target ≤80 ms, ≥60 Hz display | 4V [track scenarios](../../virtual_gates/gate4v_arai_track.py), ICD-01/02/05/06/07/08, R3 | [ ] Systems lead attaches common-clock capture to photodiode traces at full load and refresh extremes |
| C-07 | D1/D6 · Qualified 5 GHz delivery <8 ms and timing error <1 ms | 2V [transport](../../protocol/link_transport.py), [two-process replay](../../pod/bench/process_replay.py), ICD-03/04/07, R2 | [ ] RF and timing leads sign antenna-to-receiver traces and PPS holdover. The 10 ms host deadline cannot qualify the radio |
| C-08 | D2 · Loss or source age >150 ms or critical fault triggers independent disable, extinction <15 ms from trigger | 1V/2V [receiver tests](../../tests/test_virtual_glasses_e2e.py), ICD-07/08/10 | [ ] Safety lead records stalled CPU, replay, outage and brownout GPIO plus photodiode traces |
| C-09 | D2 · Glyph centers 6–10°, strokes ≤1°, zero graphics inside 5°, eligible night display 5–15 nits | 1V/3V [human factors](../../virtual_gates/gate3v_human_factors.py), ICD-08/09, R4 | [ ] Optics and human-factors leads verify pupil offsets, luminance, glare, comprehension and Z100 twilight/night lockout |
| C-10 | D2 · 41.5 °C BLE-only and 50% dim once, blank below night floor, 42.3 °C audio-only <0.20 W, 43 °C latched off | 1V [cutoff model](../../virtual_gates/cutoff.cir), ICD-07/08/09 | [ ] Embedded lead signs sensor fault injection, independent ≤8 ms electrical cutoff and reset evidence |
| C-11 | D1/D3/D5 · In-path target, ≥3 matched closing frames, P(TTC within horizon) >0.90, inhibit beyond qualified range | 4V/5V [fusion](../../pod/bench/fusion.py), ICD-01/02/05/06/12, R1/R3 | [ ] Track lead signs surveyed targets, remounts, vetoes, range envelope, misses and nuisance events |
| C-12 | D3/D6 · LDW off below 45 km/h, non-imminent FCW off below 20, visual potholes off above 45 or in heavy rain or standing water | 3V/4V speed scenarios, ICD-03/04/05/06, R3 | [ ] Human-factors lead witnesses boundary crossings, cue priority and supervised track trials |
| C-13 | D4 · Consented road-facing data only, edge redaction, no raw cabin audio | 5V [passive simulation](../../virtual_gates/gate5v_shadow_fleet.py), [intake](../../scripts/datasets/ingest_proprietary_fleet.py), ICD-11 | [ ] Privacy and licensing reviewers sign consent, revocation, erasure, redaction validation and immutable registry pin before any fleet use |
| C-14 | D1 · Occupied radar spectrum and power within mask, no 6 GHz Wi-Fi | 2V [profile checks](../../scripts/hardware/validate_radar_profiles.py) and [radio tests](../../tests/test_protocol_and_rf_compliance.py), ICD-02/07, R1/R2 | [ ] RF lead submits installed mask, coexistence, band-edge and equipment approvals |

## Decision records

| Decision | Required cross-check | Independent record |
|---|---|---|
| D1 | 40 Hz radar spans 50 ms from first through third independent hit. Use C-06/11 residual budget including missed cycles, never duplicate frames | [ ] Profile hash, qualified range, trigger trace and track reviewer |
| D2 | Independent default-dark path plus software supervision. Reconcile C-03/08/10 at the hottest contact | [ ] Schematic revision, fault traces and safety reviewer |
| D3 | Retain YOLOX deployment baseline. Compare RT-DETR and RF-DETR candidates on identical approved input and device. [R34 FP32 tests](../../tests/test_r34_fp32_replay.py) and [HEF checks](../../ml/hailo/compile_hef_harness.py) are distinct | [ ] Model hashes, 6/6 parity, calibrated board accuracy and throughput. HEF remains BLOCKED_SDK_UNAVAILABLE |
| D4 | Reviewed synthetic sources, authorized redacted fleet and only independently pinned public experiments. IP-011 exclusions and preserved checkpoints stay in force | [ ] Separate image, annotation, weight, privacy and processing grants with named reviewers. No registry change here |
| D5 | Mechanical key, independent tether and automatic alignment after every remount | [ ] Attachment lot, load trace and removal/re-entry witness |
| D6 | Two 200 Hz ICM-42688-P devices on rigid front brow and chassis-fixed pod. Inhibit on stale, misaligned or uncertain clocks | [ ] Axis survey and paired timestamp report against [ICD-04](../icd/ICD-04_dual_imu_pose.md). A pod-only pair cannot validate brow motion |

## Regulatory review

Use the [India dossier and linked primary notices](india_regulatory_dossier_2026.md) for editions and scope. Require an applicability decision for the actual SKU and installation.

| Rule | Engineering boundary | Required approval |
|---|---|---|
| R1 · G.S.R. 468(E), 11 June 2026 | 77–81 GHz, ≤4 GHz bandwidth, mean/peak EIRP ≤50/55 dBm, unwanted ≤−30 dBm/MHz | [ ] WPC reviewer records measured schedule and Rule 4(3) ETA or documented coverage |
| R2 · G.S.R. 47(E), 20 January 2026, Rule 5(2) | Vehicle LPI restriction. Project blocks all 5925–6425 MHz including fallback and updates | [ ] RF reviewer signs channel plan, certified bearers and co-location tests |
| R3 · G.S.R. 834(E), 11 November 2025 as corrected by 862(E) | M2/M3/N2/N3 vehicle requirements. Stability and AIS-162 from Jan/Oct 2027, AIS-188/184/186/187 from Oct 2027/Jan 2028 by model category. This accessory neither actuates braking nor claims homologation | [ ] Vehicle partner and agency confirm category, dates and scope |
| R4 · BIS Reg/2026/G-01 | Review Audio, Smart and AR Glasses separately. XR Sl. 65 IS/IEC 62368-1:2023 and lithium Sl. 20 IS 16046 Part 2:2018 | [ ] Manufacturer records applicable variant, lab, registration, validity and battery evidence |

## Freeze disposition

- [ ] Pin system, firmware, board, optics and model revisions and the full CI result including unsuccessful timing runs.
- [ ] Resolve conflicts through the [discrepancy register](../DISCREPANCY_REGISTER_V2.md) and record independent residual-risk decisions in [RV-26](RV26_DFMEA_PFMEA_SOTIF_TRACEABILITY.md).
- [ ] Record assessor, embedded, security and licensing decisions under [GOV-01](../GOVERNANCE_REVIEW_CHECKLIST.md). Capture change authority, signature, date, conditions and revalidation trigger for each row.

**PENDING_FORMAL_FREEZE**. The system owner must record the frozen revision separately. Leave every physical test and certification at `PHYSICAL_GATE_OPEN`.
