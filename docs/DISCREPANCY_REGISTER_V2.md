# RoadVision AI Pro — v2 discrepancy register

This register compares the local prototype on `main` at `cb5b8e9` with the [approved v2.0 baseline](ROADVISION_AI_PRO_MASTER_PLAN_V2.0.md). It covers Runs 1–5 through the Stage 7 software review. The [RTM](RTM_V2.csv) links 14 requirements and six decisions to risks, owners, interfaces and verification work. Pipe-separated values within a cell denote multiple links.

**Closure scope.** A closed discrepancy means the specified local document, software or policy change has a matching check. It grants no hardware, commercial, legal or release qualification. Later-stage proof stays open in the RTM.

| ID | Status | Observed discrepancy and risk | Disposition and evidence |
| --- | --- | --- | --- |
| DISC-01 | CLOSED IN RUN 1 | C-07 and Gate 2 used <10 ms for the qualified radio path. RV-02. | [SRS](SRS_ARCHITECTURE_C.md), [G2](VALIDATION_5GATES.md) and [replay assertion](../tests/test_end_to_end_fault_injection.py) now use <8 ms for qualified 5 GHz delivery. Measure radio performance at Stage 6.5 and G2. |
| DISC-02 | CLOSED IN RUN 1 | C-10 used a BLE preference. The renderer could emit 2.5 nits after halving a 5-nit request and place multiple warnings in one slot. RV-01 and RV-03. | [Renderer](../glasses/firmware_c/src/hud_renderer.c) and desktop mirror enforce BLE-only, apply one thermal reduction and blank below 5 nits. The simulator forbids Wi-Fi fallback in BLE-only mode. [C tests](../glasses/firmware_c/tests/test_glasses_safety.c) cover dimming, recovery, pairwise priority, stroke geometry and audio. Verify radio inhibition and photometry on hardware at Stage 7.5. |
| DISC-03 | CLOSED IN RUN 4 | The original [thermal calculation](../sim/physics/thermal_battery.py) gave 41.12 °C at 38 °C and 0.65 W. RV-01. | The preventive cap reduces the modeled upper contact bound to 40.9 °C. [ICD-09](icd/ICD-09_thermal_to_power_controller.md) requires recovery checks. Validate on a worn fixture before accepting C-03. |
| DISC-04 | CLOSED IN RUN 4 | Three matched observations at 20 Hz consumed 100 ms. RV-02. | The [tracker](../pod/fusion_kalman.py) uses the [ICD-02](icd/ICD-02_radar_to_tracker.md) 40 Hz candidate with a 50 ms span and explicit 20 Hz comparison. Validate installed detection, Doppler, timing and emissions. |
| DISC-05 | CLOSED IN RUN 4 | A software tick omitted the 60 Hz scan boundary and scheduler stall. RV-03. | [ICD-08](icd/ICD-08_safety_supervisor_to_hud.md) and [fault replay](../sim/replay/adverse_weather_sim.py) separate the 16.67 ms refresh from modeled 8 ms independent cutoff. Photodiode proof and Stage 7 implementation remain open. |
| DISC-06 | CLOSED IN RUN 2 | TX-only freshness and 50 full frames per second allowed stale evidence and 25.60 kbps payload. RV-09. | [ICD-07](icd/ICD-07_pod_to_glasses_transport.md) v2 binds source age and session to a sequenced snapshot. [Wire and link tests](../tests/test_protocol_and_rf_compliance.py) exercise withdrawals, parity and metering. 25 Hz plus four events/s yields 14.848 kbps payload. Validate actual radio and authentication integration. |
| DISC-07 | CLOSED IN RUN 1 | The checker accepted a mislabeled RDD2022 record and lacked the v2.0 static policy checks. RV-06 and RV-10. | [Strict firewall](../scripts/check_license_firewall.py) and [independent fixtures](../tests/test_license_firewall.py) reject the false license, enforce path restrictions and validate manifest structure. Release-only controls require separate evidence as described below. |
| DISC-08 | CLOSED IN RUN 1 | Detector roles, D4 isolation and contradictory MobileNet license claims were unresolved. RV-06 and RV-08. | [Stack configuration](../config/approved_commercial_stack.yaml) locks D3, isolates RDD2022 under IP-011 and holds MobileNetV2/V3 for exact checkpoint reconciliation before Stage 4 release. |
| DISC-09 | CLOSED IN RUN 2 | Original sensor grouping conflicted with D6. RV-04 and RV-09. | Run 1 corrected the [SRS](SRS_ARCHITECTURE_C.md). [ICD-04](icd/ICD-04_dual_imu_pose.md) freezes body frames, placement, lever-arm convention and invalidation. Survey the actual offsets per assembly. |
| DISC-10 | CLOSED IN RUN 5 | Box masking alone did not enforce authorization at the storage boundary. RV-06 and RV-10. | [RoadLogger](../pod/dpdp_anonymizer.py) checks the grant and both detectors before capture and at persistence. [Privacy tests](../tests/test_dpdp_privacy.py) exercise suppression, expiry, withdrawal and separate synthetic face and plate recall. Independent review and detector qualification remain open before collection. |

See the [Stage 2.5 review](STAGE_2_5_FEASIBILITY_REVIEW.md) for numerical limits and remaining bench work. All ten engineering discrepancies are closed in software scope. [Run 5 evidence](RUN_5_SIL_VERIFICATION.md) is SIL / MOCKED VERIFICATION.

### DISC-08 · Artifact disposition

The Run 1 decision resolved role selection. It did not approve every checkpoint.
The [human-controlled stack](../config/approved_commercial_stack.yaml) still
names YOLOX as the D3 baseline. The preserved 109/120 experiment is untouched.
Megvii `yolox_s.pth` stays evaluation-only. Use the
[R34VD transfer record](R34_MIXED_TRAINING.md) for the primary transfer experiment.

| Artifact | Identity and disposition |
|---|---|
| [PekingU/rtdetr_v2_r34vd](https://huggingface.co/PekingU/rtdetr_v2_r34vd/blob/5d60d8fb5eb2a3ee5575bf200ecbce4e2cfa420c/README.md) | Apache-2.0 source revision `5d60d8fb5eb2a3ee5575bf200ecbce4e2cfa420c`. Require all four pins in [r34.py](../ml/training/r34.py), including model.safetensors SHA-256 `d67528a6c4bbaece03d65feefbba94052894aa6520aa1f65c083cd0f7b92d612`. No dataset or production approval follows. |
| Seed 42 FP32 transfer | SHA-256 `9f0ed9f7ec3ccbcfa16b8202bc191a7e9b8d9a953b692ba10a86d63705ab57e9`. Clean static input and prediction agreement 6/6. Raw parity failed on this graph. Keep promotion blocked. |
| Numerical oracle | SHA-256 `4e8f550977fef781b968e70538afa57395c8ca2ac6cd63cbc666b72d94ad1fa4`. CPU raw parity 6/6 with FP64 accumulation. Reference only, ineligible for FP32 DFC intake. |
| MobileNetV2 and MobileNetV3 | HOLD both. BSD-3-Clause and Apache-2.0 are candidates. For each artifact separately require implementation URL and revision, checkpoint SHA-256, weight-specific terms, upstream data rights, redistribution terms, notices and independent licensing sign-off before Stage 4 release. |

[Quantization evaluation](../pod/perception/quantization_eval.py) implements
project intake checks for Hailo-8L and DFC 3.34.0. The image count and
confidence adjustment are project criteria pending device evidence.
Use the same candidate hash at every stage.

1. Run `validate_fp32_onnx(path)` on the self-contained static RGB 1×3×640×640 graph. Reject prequantization, including Q/DQ inside functions and control flow.
2. Run `verify_r34_cpu_parity(path, cases)` against the six reviewed native inputs and logits/boxes from the matching export. Match proposals before checking raw tensors at rtol and atol 0.0001. A passing CPU oracle cannot qualify the accelerator candidate.
3. Join approved calibration pack rows to independently reviewed metadata by `input_sha256` and PNG `sha256`. Pass the real-only rows to `validate_calibration_manifest`. Require 1,024 distinct Indian frames, split `calibration`, source `indian`, `edge_redacted=true` and a `strata` list per row covering day, night_glare, rain, fog and D40 across the index. Verify bytes, group isolation, consent and D4 pins independently. Synthetic replay cannot fill the minimum.
4. Use `confidence_sweep` on identical labeled scores at 0.25 and 0.20 (−0.05). Review false positives and misses alongside the six-class mAP, recall and latency gates. Never change the deployed cutoff from a sweep alone. Real calibration is pending. HEF compilation remains BLOCKED_SDK_UNAVAILABLE and device performance PHYSICAL_GATE_OPEN.

## Governance

**GOV-01 — OPEN.** Use the [review checklist and inactive owner slots](GOVERNANCE_REVIEW_CHECKLIST.md). The owner confirmed a solo repository. Keep `@varakalavasanthroy-create` as the sole active [.github/CODEOWNERS](../.github/CODEOWNERS) entry. Before Stage 11.5 or release freeze, whichever comes first, assign independent write-access reviewers for Safety Assessor, Embedded Safety Reviewer, Cybersecurity Reviewer and Licensing Reviewer. Verify non-author review enforcement and branch protections separately. Local ownership routing cannot establish those settings.

The [main workflow](../.github/workflows/ci.yml) checks lint, types and the strict firewall, builds the firmware and runs CTest before the full Python suite uses the C executable. The [standalone firewall job](../.github/workflows/license-firewall.yml) has no cross-job dependency. Neither waits for later-stage training, HIL or fleet jobs. This is a local workflow inspection. No remote settings or jobs were accessed.

## Scope of the source checks

- Use `python3 scripts/check_license_firewall.py --root . --strict` in CI. The original command without the flag remains available. Strict mode additionally validates the approved detector, dataset isolation and reconciliation blocks.
- A negative fixture may use a trailing `# firewall: ignore IP-001` on that line under the top-level `tests/` directory only. It suppresses only the named rule. Production paths, nested test directories under production, filenames and structured manifest checks cannot opt out.
- Commercial model JSON needs a reviewed name, source, exact license and commercial rights evidence plus a 64-hex-digit SHA-256 identity and nonempty approved dataset lineage per artifact. A structured lineage entry carries name, version and digest. A source check cannot prove that the underlying training process used only the declared inputs.
- A declared `deployment/prod/release_manifest.json` must include `evidence` keyed by release control ID with a PASS disposition, reviewer and evidence digest. This covers the SBOM, vendor and generated dependencies, dataset versions, reproducibility, policy review, RF, privacy and security records. Missing individual records fail a declared release. A source-only checkout needs no placeholder release files.
- The scanner screens source and declared evidence. It does not resolve an entire dependency graph, authenticate reviewer identities, certify the radio, verify consent at runtime or qualify signed updates. Those checks remain with the corresponding master-plan stages.

## Run 1 local verification record

At the start of Run 1 the sole pre-existing working-tree entry was the untracked approved master plan. Baseline checks ran before any source or document edit. CMake used Ninja and the existing Zig C compiler with `-Wall -Wextra -Werror -pedantic -UNDEBUG`. Python checks used the local Python 3 virtual environment.

| Check | Before Run 1 | After Run 1 |
| --- | --- | --- |
| Full pytest suite | 74 passed, 0 failed | 216 passed, 0 failed |
| Clean firmware build and CTest | 1 passed, 0 failed | 1 passed, 0 failed |
| Firewall invocation | 1 passed, 0 failed, 0 findings with original CLI | 1 passed, 0 failed, 0 findings with `--strict` |

The original checker had no strict CLI option. The CTest count refers to the registered executable. Individual assertions inside it are not separate CTest cases.
