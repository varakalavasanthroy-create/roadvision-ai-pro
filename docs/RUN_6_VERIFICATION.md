# Run 6 verification guide

Run 5 checkpoint `60acf81` is the comparison baseline. All outputs are local software or station fixtures. No vehicle, participant, physical sensor, instrument, production signing key or CARLA server was used. The engineering gate labels identify the harness only. Each Section 5.5 record retains its own PASS, FAIL, BLOCKED or INCONCLUSIVE disposition. A negative fixture passes its test when the evaluator rejects it.

| Scope | Local evidence | Interpretation |
| --- | --- | --- |
| 6A · 7.5 | [HIL replay tests](../tests/test_hil_replay.py) · SIL_HARNESS_PASS | Seven fault groups through the host C supervisor and display gate. The separate bridge target links the same firmware library as CTest. |
| 6B · 10A | [Scenario tests](../tests/test_stage10a_scenarios.py) · SIL_HARNESS_PASS | 16 directed state pairs, including four self-transitions. Eight classes × three modes plus ten compound cases. H-01–H-05 and RV-01–RV-10 are mapped per mode. |
| 6C · 10B | [G3 tests](../tests/test_g3_hfe_stats.py) · SIL_HARNESS_PASS | Synthetic paired cohorts and boundary tests only. [Protocol](G3_HFE_PREREGISTERED_PROTOCOL.md) awaits approval and preregistration. |
| 6D · 12 | [Station tests](../tests/test_eol_stations.py) · MOCKED_STATION_PASS | Four portable station interfaces, mock readings, signed synthetic images and complete unit traceability. No production release decision. |

## 6A · Replay and evidence

[Section 5.5 records](../validation/hil/evidence_schema.py) bind the fields and supplied artifact with a canonical JSON SHA-256 digest. A digest checks identity. A human reviewer must still sign formal evidence. The automated oracle is the local reviewer only. For simulated timing, a zero uncertainty field describes the exact fixture values. Physical uncertainty is unknown.

| Injection | Observations evaluated |
| --- | --- |
| HIL-01 | Stall both tasks or freeze rendering with live radio. The modeled 5 ms progress limit and 3 ms enable and decay path give 8 ms. A 15 ms result fails. |
| HIL-02 | Validate observation and link age, withdrawal, wrap, clock step, bad authentication, late copies, verified session traffic and clock reacquisition. |
| HIL-03 | Exercise camera glare, radar blockage and combined loss. Check state, accepted cues, chime, light, enable and cutoff. |
| HIL-04 | Inhibit at the 1 ms holdover bound, stale samples and excessive pair skew. Paired gyro inputs are synthetic 200 Hz slices. |
| HIL-05 | Check thermal thresholds, BLE-only, sensor faults, ambient-light failure and brownout. |
| HIL-06 | Invalidate wrong or uncertain attachment alignment and require guidance and fresh verification. |
| HIL-07 | Simulate interrupted inactive writes on both device identities. Test incompatible pairing and inhibited output. |

A trace carries camera and radar health and confirmed hazard metadata, not raw sensor captures. Each synthetic GPIO trigger is compared to the modeled first dark sample plus the configured gate and light decay. Measured optical fields stay null. Repeat on an independently clocked interlock with instrumented GPIO and photodiode acquisition, traceable time synchronization and uncertainty bounds.

## Evidence boundaries

- [10A gap ledger](SIM_TO_REAL_GAP_LEDGER.md) distinguishes input coverage from driver, weather, detection and spectrum qualification. The CARLA stub fails explicitly if invoked.
- The G3 design requires a separately approved sample size and clinical non-inferiority margins. No numerical fixture margin authorizes a study.
- EOL-1 uses a batch-local provisioning registry. Persist and enforce global identity uniqueness in the manufacturing service. EOL-2 consumes synthetic alignment, optical and blanking readings including timing uncertainty. EOL-3 screens residual angles, qualified attachment and configured spectrum. EOL-4 validates signed identities, compatible ABI, the firmware recovery path and a functional loopback. The C secure-boot verifier is still a mock.
- The batch assembler requires an explicit expected unit list and four independent trusted station verifiers. Each signature covers serial, hardware revision, firmware version, calibration digest, component lots, readings and outcome. Signature tests use temporary Ed25519 keys via local OpenSSL 3, including Git for Windows' bundled installation. Replace fixtures with controlled production keys, approved lots, traceable instruments, calibrated jigs and independently reviewed station software before manufacturing.
- [RTM](RTM_V2.csv) links are scoped to the tests and records exercised. A unit trace link alone provides no privacy, IP, optical or regulatory approval.

## Local reproduction

Use the existing local toolchain and configured `build/glasses` directory. Rebuild before running Python because the replay suite invokes `hil_bridge`. The scenario module writes canonical JSON to standard output. Preserve the original record and any rerun under separate revision identities.

```text
cmake --build build/glasses --clean-first --verbose
ctest --test-dir build/glasses --output-on-failure
python -m pytest -v
python -m simulation.scenarios.scenario_runner
ruff check .
mypy
python3 scripts/check_license_firewall.py --root . --strict
git diff --check
```

## Open physical and review gates

Stage 1.5 needs installed sensing, power, thermal, optical, retention and drift measurements. Stage 4.5 needs compiled accelerator performance and independent labeled data. Stage 7.5 needs real sensor, update, RF and optical fault testing. Stages 8/8.5 need production-representative PCB, power and EMC qualification. Stage 9 needs mechanical CAD, FEA, CFD and prototype correlation. G1 and G2 precede G3, then G4 closed track, G5 passive fleet and Stage 11.5 independent review. Retain GOV-01, BIS/WPC applicability and certification, production station qualification and controlled release approval as open.
