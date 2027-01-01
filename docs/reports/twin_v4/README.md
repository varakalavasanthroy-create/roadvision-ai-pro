# Architecture C v4 bench evidence

**Decision — hold merge, fabrication and release.** The initial loaded check failed after three repair cycles. The post-integration Windows firmware replay also missed one deadline. See the [continuous results](continuous_windows.json). The scope of a passing virtual check is `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)`. The [KiCad audit](../../KICAD_DATASHEET_AUDIT.md) found no board placements or routed tracks. The [research synthesis](../../RESEARCH_SYNTHESIS_35_PAPERS.md) covers the 31 requested topics, including grouped papers and data sheets. The [India dossier](../../compliance/india_regulatory_dossier_2026.md) sets out the remaining approval work.

The first run used `e784559` including #45 and #48. The subsequent integration uses `69dabb8` including #50. S10 now requires the paired BLE link to cover twelve outages plus two probationary deliveries before the third healthy Wi-Fi probe restores Wi-Fi. The separate #46 laptop experiments were still under review. No approval registry, training archive, personal Drive link, model weight or collected image is part of this evidence package.

## Reproduce the virtual run

Run the [MATLAB R2025a suite](../../../sim/matlab_twin/README.md) first. It rebuilds the native Simulink model and plot locally. Use a clean build directory for each gate run. Run the following at the repository root with the development and continuous-verification dependencies installed. The five-gate runner also needs CPU PyTorch and ONNX.

```powershell
cmake -S glasses/firmware_c -B build/glasses -DCMAKE_BUILD_TYPE=Release
cmake --build build/glasses --config Release
ctest --test-dir build/glasses -C Release --output-on-failure
python -m validation.twin_v4 --output build/twin_v4/host.json
python scripts/hardware/kicad_audit_v4.py
python -m pytest -m "not release_gate" -q
python scripts/ci/run_virtual_5gate_suite.py --out build/twin_v4/five
ruff check .
mypy
python scripts/check_license_firewall.py --strict
git diff --check
python -m pytest -m release_gate -q
```

The host examples use a single-configuration CMake generator. With a multi-configuration generator set `ROADVISION_C_TEST_EXE` to the absolute path of the built `test_glasses_safety.exe` so the runner can find the sibling `hil_bridge.exe`.

In the configured Zephyr 4.5.1 Linux workspace, build from the checkout. Keep build products on a Linux filesystem when required by native_sim. The Windows runner can also invoke the native binary using `--native wsl.exe -d RoadVisionLab -u roadvision --exec <absolute-linux-elf-path>`.

```bash
west build -b native_sim/native/64 -d build/twin_v4/zephyr glasses/firmware_zephyr -- -DRV_NATIVE_LINK=ON
python -m validation.twin_v4 --output build/twin_v4/native.json --native build/twin_v4/zephyr/zephyr/zephyr.exe
```

## What the replay measures

The [plant export](../../../sim/matlab_twin/results.json) drives one-way replay. The [runner](../../../validation/twin_v4.py) checks the scenario digest, RF eligibility, stopping distance, horizon and range inhibition. Each one-second case schedules 40 radar slots and 25 authenticated application frames. Radar stimuli use constant radial motion from the simulated FFT estimates. No off-band RF is emitted. The TI parser consumes synthetic bytes. Entropy weights use injected logits and cannot override independent radar locks. The 11 s calibration sequence uses separate timestamped epochs. Privacy, cryptographic rejection, interlocks and chime checks also use independent [hardware contract tests](../../../tests/test_v4_hardware.py). The C test bridge uses an OTA fixture. It does not boot MCUboot on a device.

Separate first-alert time from the three-frame confirmation minimum. For instance the 80 km/h case confirms at 50 ms, while the pedestrian enters the warning horizon later. The 95 km/h wet case exceeds the 150 m qualified range. The 6 dB film stimulus cannot qualify a coating. The S07 hot soak requires shutdown and leaves safe contact at 48 °C unproven. The 12-case false-alert counts are scenario controls and do not estimate real-world precision.


## Verification scope

* MATLAB R2025a and Simulink ran 12 scenarios. All nine plant checks and five MATLAB unit tests passed. The modeled 38 °C cabin bound was 40.081 °C. Calculated hold-up was 53.5999 s. The thermal and power models still need bench correlation.
* KiCad 10.0.9 reported zero ERC and geometric violations. Schematic comparison failed on 13 missing pod footprints and 12 missing glasses footprints. Both boards have zero placements and zero routed tracks. Fabrication, RF performance and power integrity remain open.
* The [perception evidence](perception.json) covers a two-epoch CPU smoke run on 96 generated frames and a separate R34 training-step check. No real-world accuracy or GPU throughput follows from those checks. The road-surface classes are training targets only. The quarantined archive and secondary relabels remain excluded. Monocular relative depth cannot authorize metric FCW.
* For the college CUDA run use `powershell -File scripts/training/surface_v4.ps1` from the repo root with the training dependencies installed. [The launcher](../../../scripts/training/surface_v4.ps1) runs the firewall first. For Kaggle select two T4 devices in [the synthetic notebook](../../../notebooks/surface_v4.ipynb) and run the cells without attaching any dataset or credential. Neither full GPU run was executed here.
* The Windows timing run uses above-normal process priority with a temporary writer-thread priority hint on bounded SIL work. The vision worker owns its reusable RGB and inference buffers. A dropped input in the single-slot queue is recorded separately from a missed link deadline. There is no change to the freshness budget. The performance gates still use wall-clock time.

## Paired firmware evidence after #50

[Frame comparison](replay.json) used identical MATLAB case inputs on both backends. All 300 decoded firmware responses agreed. Neither backend illuminated the central exclusion zone. None of the eight negative-control scenarios produced a false FCW. Process startup is recorded separately. A ready handshake starts the paced exchange only after firmware initialization.

| Backend | Cases | Replies | Service P95 / max (ms) | Scheduled to reply P95 / max (ms) | Over 10 ms |
|---|---:|---:|---:|---:|---:|
| Windows C bridge | 12 | 300 | 0.8146 / 13.9697 | 2.0522 / 14.2279 | 1 |
| WSL Zephyr 4.5.1 native_sim | 12 | 300 | 2.3261 / 2.5843 | 3.4276 / 5.5521 | 0 |

One host round trip exceeded 10 ms. This was a timing miss even though the firmware decisions agreed. The round trip includes local process communication. Modeled radio delivery is a separate field. There is no measured RF propagation, display extinction or driver response in these numbers. The hot-soak and blocked-radar cases exercise inhibition. A missing alert does not establish visibility or safe passage.

| Case | Input or fault | First FCW from case start (ms) | Frames with chime | Z100 maximum nits |
|---|---|---:|---:|---:|
| 01 | Night pedestrian and headlights | 250 | 18 | 0 |
| 02 | Dense radiation fog | 250 | 18 | 15 |
| 03 | Extreme monsoon, blocked radar and range limit | — | 0 | 0 |
| 04 | Direct sun and signs | — | 0 | 15 |
| 05 | Urban cut-in | 350 | 16 | 15 |
| 06 | Road surface and impact | — | 0 | 0 |
| 07 | Hot soak | — | 0 | 0 |
| 08 | Supply transient | — | 0 | 0 |
| 09 | Remount | — | 0 | 0 |
| 10 | Congestion, Wi-Fi to BLE | 50 | 23 | 15 |
| 11 | RF guard | — | 0 | 0 |
| 12 | Update and privacy faults | — | 0 | 0 |

A dash means no FCW during that window. The first FCW column includes time before eligibility. The chime count records frames with the protocol flag set. It cannot tell us how many distinct sounds a driver would hear. The last column reports the commanded luminance. To reproduce the comparison, match cases by identifier and frames in sequence. Exclude only `scheduled_ms` and `service_ms` from frame equality and report those measured clocks separately. Timing percentiles use nearest rank over 300 replies per backend.

## Windows verification

Before #50 the non-release Python run passed 1,341 tests and skipped four Linux-specific ABI or affinity tests. CTest passed all four suites with warnings as errors. The release selection was run separately. Its four failures remain visible.

| Release check | Disposition |
|---|---|
| Fluent | BLOCKED_MISSING_INPUT |
| Full-assembly MAPDL | OPEN_MODEL_SCOPE |
| HFSS | BLOCKED_SOLVER_UNAVAILABLE |
| Fusion 360 | BLOCKED_AUTHENTICATION |

The Hailo compiler remains `BLOCKED_SDK_UNAVAILABLE`. The physical bench, calibration, RF chamber, optical, human-factors, track, fleet, BIS and WPC gates remain `PHYSICAL_GATE_OPEN`. No shipping authorization follows from the virtual suite.

## Continuous checks before #50

All five numbered gates and the world regression passed on the initial base. **The overall command returned 1** because `link.loaded` and `loaded` failed. This is separate from both the passing pytest replay and the paired firmware replay above. Earlier trials also had intermittent scheduling, readiness and latency failures. Those results do not justify relaxing the requirements.

| Initial Windows check | Observation | Result |
|---|---|---|
| Isolated link | 0/1,000 over 10 ms, maximum 2.1249 ms | Pass |
| Loaded packet service | 0/250 over 10 ms, maximum 3.3589 ms | Pass |
| Loaded deadline to sink | 3/250 over 10 ms, P95 0.7481 ms, P99 26.4527 ms, maximum 36.0836 ms | Fail |
| Loaded visual liveness | 139 inferences, 5 injected stalls, 3 nominal frames, 0 visible frames, 0 watchdog expirations | Fail |
| Shielded policy | 1,000/1,000 FCWs retained, 0 violations, 6/6 parity, 0.1569 ms P95 | Pass |
| Static checks | Ruff 278 files, mypy 265 sources, IP-011 firewall 0 findings | Pass |

Three writer wake-ups were themselves over 10 ms late, reaching 31.5031 ms before service. This places the delay upstream of packet serialization. The bench counters establish a lack of visible output under load, but cannot identify the precise scheduling or visibility cause. Before merging, capture scheduler events alongside exposure age, consecutive eligible observations, display inhibition and available memory during the loaded workload. Require visible output and zero missed deadlines in that run. Do not extend the watchdog or accept stale vision to clear the checks.

## Integration with main at 69dabb8

Built the host C firmware and Zephyr native_sim again with the new protocol sources. Four CTest suites passed. The new Wi-Fi recovery behavior initially failed the previous immediate-return oracle. After the oracle was updated to require the exact 6 Wi-Fi, 14 BLE, 5 Wi-Fi sequence, the focused replay suite passed all eight tests. Neither the bearer policy nor delivery thresholds were changed for the test.

Windows non-release pytest on the integrated base reported **1,367 passed, one failed, four Linux-only skips and four release tests deselected**. The overlapping monsoon case `rtdetr-r18vd-1360` reached 12.1566 ms against the strict 10 ms service limit. The earlier all-green non-release result does not transfer to the new base. The Windows-only scheduling API is now isolated from other platforms at module definition, and the synthetic rain renderer converts NumPy coordinates to Python integers for Pillow.

The [integrated continuous run](continuous_after_pr50.json) exited successfully. All five numbered gates and world regression passed. The isolated path had 0/1,000 over 10 ms. The loaded path had 0/250 late service calls and 0/250 scheduled misses with a 0.5683 ms worst scheduled delivery. There were 517 inferences, 103 nominal frames, 45 visible frames and zero watchdog expirations. The policy had 6/6 parity, 0.105805 ms P95, zero shield violations and an 8 ms simulated cutoff. These are results for a separate workload. They do not supersede the failed monsoon stress test, the older loaded failure or the host replay outlier.
