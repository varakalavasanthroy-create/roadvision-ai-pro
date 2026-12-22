# Run 5 local verification

**SIL / MOCKED VERIFICATION** applies to every Run 5 timing, recall, accuracy, quantization, radio and extinction result. No device, road scene, driver or supplier data was acquired. [RTM](RTM_V2.csv) separates software checks and physical gates.

## 5A · Logging and data

[RoadLogger](../pod/dpdp_anonymizer.py) accepts a trusted grant, two trusted detector implementations, a monotonic clock and a private directory. Its only storage interface accepts a capture callback. It checks authorization before capture and again under the revocation lock before exclusive creation. The in-memory preview helper cannot authorize a write. Only RGB pixels with the padded face and plate regions removed may cross the boundary. Additional fields, including raw cabin audio and biometric templates, are denied.

- DP-001 through DP-003 and DP-005 — [24 injected failure cases](../tests/test_dpdp_privacy.py) made zero file-open attempts. Revocation during detection, uncertain outputs and late health loss are included.
- DP-004 — The grant owner must call withdrawal and purge at expiry. The local retention index is process-scoped. Verify service restart, durable deletion through derived copies, access control, revocation propagation and independent privacy review before any collection.
- For each simulated type, 640 marker trials per condition cover blur, occlusion, glare, darkness and partial visibility. Each yielded 3,200/3,200 hits. For zero misses the one-sided 95% exact binomial lower bound is 0.05^(1/3200) = 99.9064%. This exercises the calculation against 99.9%. The synthetic trials cannot establish field recall or independence. Repeat separately on labeled faces and plates with measured false negatives and confidence bounds.
- The [IN-1 ontology](../datasets/pipelines/indian_ontology_v1.yaml) fixes the eight-class order. [Split checks](../datasets/pipelines/split_validator.py) forbid group reuse across all three pairs. [Provenance](../datasets/commercial/provenance.py) binds artifact bytes to independently reviewed parent and training records. The local fixture supplies a test registry. No production rights or lineage approval is implied.

## 5B · Perception

The [adapters](../pod/perception/yolox_baseline.py) consume reviewed exports with normalized decoded boxes and an injected calibration function. The YOLOX fixture multiplies class probability by objectness. DETR fixtures use separate box and class tensors. Invalid labels, model identity, stale observations and degraded health cannot produce eligible detections. The road camera supplies no direct driver state.

The [boundary tests](../tests/test_perception_sil.py) pass 1.0 percentage point aggregate loss, 2.0 points per-class loss and 27 ms concurrent elapsed input. They reject 1.01, 2.01 and 27.01 respectively and unbudgeted CPU operations. These are injected thresholds. Real model accuracy, calibration, operators, concurrent performance and power remain open at Stage 4.5. Native image tests distinguish dark texture from glare, obstruction and frozen frames, with three clear frames to recover. Validate thresholds on independent Indian road scenes.

## 5C · Fusion, motion and mount

[Scenario tests](../tests/test_fusion_sil.py) reuse the [Stage 2.5](STAGE_2_5_FEASIBILITY_REVIEW.md) stationary-obstacle grid. For v > 0 the threshold H is max(4 s, SSD/v). The candidate range is 5–150 m. The probability, in-path, three-match, visibility and mounting gates remain additional requirements. The independent range-error screen is max(0.5 m, 2% of ground truth).

| Grid subset | Fixed threshold covers SSD | Adaptive threshold within 150 m | Explicit inhibits |
| --- | --- | --- | --- |
| Dry, all grades | 6/12 | 12/12 | 0 |
| Wet, all grades | 0/12 | 9/12 | 3 |
| Total | 6/24 | 21/24 | 3 |

The 80 km/h level wet threshold rises from 4 s to 5.857 s for 130.16 m. At 100 km/h wet, downhill, level and uphill require 203.91, 185.18 and 171.13 m respectively. Each returns ODD_SPEED_EXCEEDS_ACTIONABLE_RANGE locally and suppresses FCW. This comparison covers threshold geometry only. It cannot prove a detection or driver response before the threshold. Revalidate qualified range by target and conditions.

All nine combinations of mounting material and vehicle class exercise 100 attach/remove cycles each. Half of every set deliberately fails keying, retention, alignment or confidence. A changed generation clears old tracks. The aligned ICD-04 estimator uses surveyed rotation and lever arms, bounded time skew, stale and drift checks, and requires an explicit anchor after invalidation. Both 20 and 40 Hz profiles pass the provisional inputs at the screening limits. Verify retention, residuals, uncertainty, actual spectrum and range on installed hardware.

## 5D · Transport

[ICD-07](icd/ICD-07_pod_to_glasses_transport.md) tests cover non-DFS channel pinning during startup, recovery and updates, simulated WPA3-SAE loss and return, interference bursts, Wi-Fi → BLE → USB-C transitions and late duplicates. Authentication state is injected. A shared receiver retains the observation watermark and sequence history. The link publishes an inhibit when no eligible bearer fits its assigned envelope.

In the [metering fixture](../tests/test_protocol_and_rf_compliance.py), 25 snapshots carry 12,800 payload bits, 800 authentication bytes and 700 framing bytes. Two additional full retries cost 248 bytes. The retry fraction is 2/27. Injected Wi-Fi delivery is 4 ms or 7 ms with a retry. The separate four-event case reaches 14,848 payload bits per second. The 15 kbps budget is a nominal application target. Urgent safety events can exceed it and must be metered. Test actual WPA3, BLE, USB-C, regional configuration, throughput, latency tails and clock agreement on hardware.

## 5E · Safety firmware

[Host C tests](../glasses/firmware_c/tests/test_glasses_safety.c) run as one CTest executable. Each C assertion is a boundary check within that executable. The simulated board separates safety decisions, rendering and independent progress polling. Speed and eligibility inputs come from the trusted local safety adapter. Their source and health must be validated on the integrated system.

- The default-off gate requires eligible local state, a fresh authenticated snapshot and progress from both tasks. Radio activity alone cannot feed it. The simulated upper budget is 5 ms progress timeout + 1 ms enable disable + 2 ms light decay = 8 ms. Direct faults and the first instant over the 150 ms loss or observation limit bypass task progress. This is a modeled budget. Stage 7.5 requires independent circuitry and photodiode captures with Zephyr halted.
- Dual temperature inputs carry validity and age. The SIL staleness limit is 100 ms. Disagreement over 8 °C, invalid sensor status and out-of-envelope operation latch off. Preventive power limiting models the 38 °C cap. At 41.5 °C enforce BLE-only with one 50% dim and blank below 5 nits at night. At 42.3 °C allow only eligible audio with a 0.19 W limit. At 43 °C latch off. A parked soak requires verified survival, valid readings, upper contact ≤39 °C, ambient ≤38 °C and deliberate reset.
- Both test device IDs require a provisioned verifier over the full package, including hardware, peer compatibility, version and payload. A mock allowlist stands in for trusted signature verification. The inactive slot is reverified before health-confirmed commit. Interrupted or failed installs retain the known-good selection. Verify actual signatures, key provisioning, protected version floor, persistent latches and flash atomicity before deployment.
- The crash simulation uses corroborated, synchronized input flags and a cancellable local countdown. Pothole, braking-only, clipping, dropped-glasses and missing-evidence fixtures stay idle. There is no external SOS transport. Validate actual sensor classification separately.

## Entry to the scenario library

**Ready for offline Stage 10A scenario authoring and deterministic replay.** Use the synthetic fixtures as seed cases. CARLA execution, physical acceptance, human trials, real fleet collection and release are outside this local result. Keep GOV-01 open for independent review.

**OPEN FOR STAGE 1.5 / 4.5 / 7.5 HARDWARE**

| Gate | Outstanding evidence |
| --- | --- |
| 1.5 | Worn thermal and solar tests, supply protection, battery, optical performance, installed radar range and emissions, oscillator drift, mounting retention and dual IMU surveys |
| 4.5 | Verified source rights, labeled recall and privacy evidence, exact approved models and calibration data, compiled INT8 Hailo-8L workloads, CPU placement, memory, sustained power and latency |
| 7.5 | Independent enable gate, measured extinction, speed and thermal input integrity, authenticated bearer failover, installed RF, signed boot and A/B power interruption with protected recovery |

Use the existing local firmware build, then run `ctest --test-dir build/glasses --output-on-failure`, `python -m pytest -v`, `ruff check .`, `mypy`, `git diff --check` and `python3 scripts/check_license_firewall.py --root . --strict`. Use `python -m pytest -s tests/test_dpdp_privacy.py -k recall` to show the synthetic confidence bounds.
