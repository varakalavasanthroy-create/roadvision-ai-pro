# Architecture C virtual prequalification

**Five virtual screens pass. Keep physical release on hold.** Radar acquisition at 150 m gives the truck driver a modeled 18.73 m stopping reserve. At 80 m first sight is already too late. The shadow trial meets its eligible-encounter target only with fresh observations after a dropout.

| Virtual stage | Result | Measured or modeled evidence | Scope |
|---|---|---|---|
| 1V · Optics and heat | PASS | 40.081 °C nominal upper estimate, 5.663 ms electrical plus light budget, 86.621% VLT, 0 central pixels | `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)` |
| 2V · Pod, PCB and radio | PASS for component screens | 34 BOM references, 25 order codes, 13 matching host/Zephyr ticks, 90 wet cases correctly vetoed | `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)` |
| 3V · Human factors | PASS for harness | 16 policy cases, 160 simulated response records, 0 people | `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)` |
| 4V · Closed track | PASS for early acquisition and emergency response | 148.89 m at lock vs 130.16 m required, 0 unconfirmed glare warnings | `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)` |
| 5V · Passive shadow trial | PASS for modeled encounters | 10,000 sampled km, 0 software crashes, 3,761/3,761 safe outcomes, 2 false FCWs, 377/389 eligible positives | `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)` |

## Continuous verification and the 9/10 virtual scoreboard

The 9/10 figure uses the project's ten-stage shorthand. It carries forward four earlier virtual stages and adds the five modeled screens above. The runner independently checks the latter five. It cannot certify nine physical stages. The outstanding Stage 4 College Desktop Run 10E checks are Fluent `BLOCKED_MISSING_INPUT`, full-assembly MAPDL `OPEN_MODEL_SCOPE`, HFSS `BLOCKED_SOLVER_UNAVAILABLE` and Fusion 360 `BLOCKED_AUTHENTICATION`. Hailo-8L HEF compilation remains `BLOCKED_SDK_UNAVAILABLE`. All physical gates remain open.

Install CMake, a C11 compiler and the Python environment once. Use a fresh output directory per invocation.

```sh
python -m pip install -e ".[dev,continuous]"
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0
python scripts/ci/run_virtual_5gate_suite.py --out build/continuous-5gate
```

The CLI builds its own C host bridge, runs CTest, both packet loads, all five virtual screens and a seeded Double-DQN retrain and replay. Use `--native path/to/zephyr.exe` for the extra Zephyr peer comparison. [Architecture C CI](../.github/workflows/ci.yml) publishes the step summary and `architecture-c-virtual` artifact with `scoreboard.json`, gate metrics, 10,000 shadow records and RL metrics. Any failed criterion, absent peer, invalid graph or missed deadline fails the combined result. Check the top-level `passed` before using a run.

### Shielded advisory filter

The [synthetic environment](../sim/rl_fusion_env.py) trains on 4,000 independent three-tick episodes with a uniform behavior policy, online action selection and a separate target network. Miss cost is 5, ordinary false cost 1 and unconfirmed glare false cost 20 above 50,000 lux. A separate 1,000-episode seed (8161) tests the exported ONNX controller. Truth enters rewards and scoring only. These rates depend on the assumed confidence, map and radar distributions.

| Measure | Baseline | With filter |
|---|---:|---:|
| Genuine proposals | 567 | 562 (99.12% retained) |
| False glare proposals | 190 | 7 (96.32% reduction) |
| Other false proposals | 243 | 65 |
| Eligible genuine surface advisories on wire | 181 | 181 |
| False glare advisories on wire | 0 | 0 |
| Confirmed radar FCWs | 1,000 | 1,000 |

The before column for proposals counts every input candidate. The wire comparison uses two actual fusion instances. The deterministic controller already vetoes all unconfirmed glare warnings. No improvement in displayed false alerts is claimed. There were zero shield violations, zero central pixels and an 8,000 µs modeled cutoff. The 2,946-byte ONNX matched six Q-vector and action probes. The <0.2 ms criterion is P95 for a single CPU policy call. The scoreboard also records the maximum. Timing on a shared host can exceed this percentile.

The filter defaults off. It may only remove an eligible pothole or speed-breaker threat. It never adds an alert or decides FCW eligibility. Failure leaves the deterministic decision intact. For a mock replay run `python -m scripts.hardware.bench_selftest --mock --enable-rl-policy build/continuous-5gate/rl/advisory.onnx --policy-sha256 DIGEST` with the independently checked digest. Keep the policy off on live equipment. [R34VD transfer and D4](R34_MIXED_TRAINING.md) have separate evidence and restrictions.

## 4V · Stopping margin and late appearances

For speed v in m/s the [physical model](../sim/physics/geometry_ssd.py) computes SSD = v × (2.5 + 0.12) + v² / (2 × 9.80665 × (μ + grade)). The [tracker](../pod/fusion_kalman.py) uses H = max(4 s, (SSD + 15 m) / v + 0.50 s) for positive speed and a four-second floor at rest. The additional half second is a design allowance for confirmation and probability uncertainty. Validate it in instrumented trials. At 80 km/h wet the threshold is 7.032 s. The acquisition range for SSD plus 15 m and 50 ms confirmation is 146.27 m. The qualified measurement ceiling stays 150 m.

| km/h | Dry SSD, μ 0.70 | Dry H | Wet / rain / fog SSD, μ 0.35 | Wet H |
|---:|---:|---:|---:|---:|
| 40 | 38.10 m | 5.279 s | 47.10 m | 6.089 s |
| 60 | 63.90 m | 5.234 s | 84.13 m | 6.448 s |
| 80 | 94.19 m | 5.414 s | 130.16 m | 7.032 s |
| 100 | 128.98 m | 5.683 s | 185.18 m | 7.706 s, FCW inhibited |

The 100 km/h wet case raises `ODD_SPEED_EXCEEDS_ACTIONABLE_RANGE`. Fresh ego speed selects the envelope. A held fix cannot extend it. Require an in-path target, three consecutive matched closing samples at 40 Hz and P(TTC < H) > 0.90. The one-sigma range uncertainty must fit the existing 0.5 m or 2% tolerance, whichever is larger. Missing a 25 ms interval restarts confirmation. The bench path also requires a unique, high-confidence visual match. The radar-led fog replay simulates an available return under 10 m optical visibility, 50 mm/h rain and a healthy reference. Independent bench tests supply matched detections at 150 m. Neither test proves that a real sensor can acquire those targets.

| Wet level-road fixture | Ego speed | First acquisition | Warning | Remaining | Remaining − SSD |
|---|---:|---:|---:|---:|---:|
| Truck, previous policy on identical observations | 80 km/h | 150 m | 950 ms | 128.89 m | −1.27 m |
| Truck, adaptive | 80 km/h | 150 m | 50 ms | 148.89 m | +18.73 m |
| 2W / auto cut-in | 36 km/h | 60 m | 150 ms | 58.50 m | +17.73 m |
| Night pedestrian, 50,000 lux | 64.8 km/h | 114 m | 150 ms | 111.30 m | +16.94 m |
| Unlit cattle and barricade, each | 80 km/h | 150 m | 50 ms | 148.89 m | +18.73 m |

The new actionable crossing fixtures use stationary longitudinal obstacles with ego speed equal to original longitudinal closing speed. They enter the ±1.5 m path at 150 ms. Neither two glare reflections nor out-of-path points produce warnings. The truck confirmation occurs at 6.700 s TTC.

**Emergency controls remain inside SSD.** The original 80 km/h scenes run separately with their original approach speeds. The 80 m truck locks at 78.89 m (−51.27 m), reaching 3.500 s TTC at 100 ms. The 25 m auto and 34 m pedestrian warn at 150 ms (−106.66 and −98.86 m against stationary SSD). The 38 m unlit obstructions warn at 50 ms (−93.27 m, 1.660 s TTC). These tests require prompt warning and retain the shortfalls. No collision avoidance or automated braking is claimed.

## Day 1 regression scope

[The unified world](../sim/virtual_world/engine.py) adds five coupled points across the MOR, wet film, pupil, shock, GNSS, temperature and solar envelopes. The runner retains the original five gates and separately requires coupled regression, RL, isolated and loaded timing. The thermal and RF screens remain reduced-order estimates. The 5/5 count cannot override a failed timer or a watchdog event.

The [Day 1 deployment checklist](DAY1_DEPLOYMENT_CHECKLIST.md) identifies the remaining bench and compiler dependencies. A CPU reference export folds batch normalization and accumulates convolution and linear products in double precision. It passed all six raw comparisons at the existing tolerances. This result does not transfer to the original accelerator candidate, which passed the application comparison on six frames but failed the raw tolerance on all six. Both reports remain experimental.

## Packet timing and portability

The Linux loaded replay probes scheduler wake-up delay on up to four spare CPUs before starting either stream. It binds the writer for the measured interval, limits final spin to 0.1–1 ms on the probed core, and restores affinity on exit. The replay still includes every late wake, elapsed sink time and observation age. The first Day 1 Cloud run recorded 26/250 late timers and two watchdog expirations during vCPU contention. The same revision's GitHub run measured 0/250 late timers. Preserve that discrepancy when qualifying a host. A VM can be descheduled beyond the budget even under guest FIFO scheduling.

The isolated loop advances 40 ms of virtual time per authenticated 64-byte snapshot. The loaded replay runs a wall-paced 25 Hz timer alongside 40 Hz radar and a separate 640×640 scripted vision worker. Raw RGB and completed results each have a latest-only slot. A simulated 60 ms accelerator stall every 30 calls exercises withdrawal. No stale inference can refresh the observation watermark. The timer metric includes wakeup delay through the synchronous companion sink. The write metric starts at packet packing. All observations count.

[PR verification at 24a7222](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/actions/runs/52940876605) recorded zero misses in both tests on all three hosted runners. Numbers in milliseconds.

| Host | Isolated mean / P95 / P99 / max (1,000) | Loaded write mean / P95 / P99 / max (250) | Loaded timer-to-sink max |
|---|---|---|---:|
| Linux 3.11 | 0.0182 / 0.0247 / 0.0332 / 0.0655 | 0.0503 / 0.0695 / 0.0844 / 0.1677 | 0.3496 |
| Linux 3.13 | 0.0154 / 0.0159 / 0.0225 / 0.0660 | 0.0774 / 0.0990 / 0.1072 / 0.1193 | 0.2328 |
| Windows 3.12 | 0.0107 / 0.0110 / 0.0187 / 0.0571 | 0.0667 / 0.0943 / 0.1148 / 0.5054 | 0.6771 |

**Follow-up timing changes.** The writer and vision producer run in separate processes with independent interpreters. On Linux they request disjoint CPU affinity and the producer runs at reduced priority. A bounded, non-blocking mailbox transfers only detections with their original timestamp and epoch. No frame is redated. The receiver uses actual elapsed wall time. The replay records wake delay, writer CPU and elapsed time, timer-to-sink delay and the previous observation age at each arrival. At startup the Linux writer chooses the least busy permitted core outside the vision worker, then records hypervisor steal ticks over the full test. These diagnostics never adjust elapsed time. A late heartbeat withdraws immediately on resumption and clears track history. A send that starts in budget but completes late also invalidates the snapshot and requires new radar confirmation. External writes have a 10 ms timeout. The independent receiver watchdog stays at 150 ms. A paused VM cannot schedule a software cutoff while suspended.

During development one Linux suite saw 0/1,000 and 0/250 misses with 5.809 ms maximum timer-to-sink and 75.243 ms maximum observation age. Other shared-VM replays reached 162.982 ms and 182.137 ms observation age and tripped the watchdog. On [the paired GitHub run](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/actions/runs/52945586967) the same revision as the 182.137 ms run recorded a 0.124416 ms maximum timer-to-sink, 75.065 ms maximum observation age and no expirations. The runner keeps failures even when a second host passes. A sleep-and-counter control without any detector or packet work also recorded delays above 10 ms. A passing hosted run does not guarantee bounded scheduling on a shared VM. Keep the target watchdog and physical timing gates open.

**Earlier scheduling evidence from PR #42.** The shared Cloud VM reproduced deadline overruns. At the same revision the unpinned foreground native replay measured 0/1,000 isolated misses, 1/250 loaded write misses and 11/250 timer misses (126.14 ms maximum). A separate run restricted to CPUs 2 and 4 hit 207.23 ms timer-to-sink. Even a sleep-only timer control missed deadlines. The local full suite also observed a 21.61 ms monsoon write. The runner fails on these overruns independently of the five modeled results. Keep timing qualification open. The prolonged pause exceeds the peer watchdog interval. Verify independent fail-silent operation on the target hardware.

The earlier laptop report was 7/200 over 10 ms. The original Linux port measured 0/1,000 and a 2.777 ms maximum before this PR. Different hosts and loads prevent attribution to the code alone. Repeat on the target laptop and carrier. These results do not bound physical BLE, display scanout or real detector execution.

A separate call profile counted 2,000 packet encodes and 2,000 threat encodes before the change. The same 1,000 deliveries now make 1,000 in-place packet writes and 1,000 decodes. Each writer owns a reusable 64-byte ICD-07 v2 view, 60-byte CRC region and 32-byte transport tag. Header and threat structs write in place. Three glyph masks are prepared before dispatch. Immutable delivery copies, Python objects and HMAC contexts still allocate. The simulator checks the complete CRC, MAC, freshness and ordering. The optional `--fifo` hook requests priority 1 only for a dedicated Linux timing thread and restores the previous scheduler. Permission denial leaves normal scheduling in place.

Linux board imports are lazy. Windows validates the declarative pin map without interpreting Linux paths as drive paths. Live probes fail explicitly and the mock path remains available. Only two kernel ABI tests require Linux. BLE duration uses the high-resolution performance counter while the peer retains its negotiated timestamp domain.

## 1V assumptions and limitations

- The two-node solver uses the [thermal boundary file](../mechanical/ansys/thermal_cfd/thermal_boundary_conditions.yaml), 15 g alloy, 8 g resin, a 36 °C tissue sink at 0.06 W/K, projected area 0.0015 m² and absorptivity 0.25. It starts at 38 °C for 900 s with 0.25 s steps. Twelve combinations cover 38, 41, 43 and 45 °C and 800, 900 and 1,000 W/m². Contact reached 39.781 °C at 38 °C and 0.65 W before the 0.30 °C allowance. The firmware power screen limits nominal power to 0.5625 W, giving 39.891 °C including allowance.
- The forced 0.65 W stress trace at 45 °C crossed dim, audio and off at 61.75, 79.50 and 99.50 s. Governed power is inhibited above 38 °C. Even unpowered, contact reached 43.803 °C at 45 °C and full solar load. Keep the device off the wearer. The 41.5/42.3/43.0 °C ladder latches shutdown. This thermal model uses continuous temperatures. Conversion cadence, stuck codes, chamber measurements and skin coupling need separate validation.
- [ngspice 44.2 circuit](../virtual_gates/cutoff.cir) gave 2.774399 ms from asserted TMP112 ALERT to 1% display rail. The analytical estimate was 2.775093 ms. Apply 10% R and 20% C allowances plus 2 ms light decay to obtain 5.663123 ms. This threshold-switch approximation excludes sensor conversion. The independent modeled firmware watchdog reached 8,000 µs. Measure actual optical extinction with a photodiode.
- Transmission factors 0.97 × 0.94 × 0.95 and a 15 nit glyph over a 2 nit scene give minimum modeled Weber contrast 1.473 across 5–6.5 mm pupils and 0/50,000 lux. Assumed veiling luminance is 0.0001 × lux × (pupil/5)². All 30 left/right combinations for one to four FCWs had pixels between 7.780° and 8.325° using a 30° diagonal. These assumptions need optical and driver validation.

## 2V electrical, firmware and radio bounds

- [Carrier BOM](../hardware/pcb/carrier/BOM.csv) and netlist match regeneration and software ERC. The [source manifest](ARCH_C_REVIEW_SOURCES.json) maps each candidate code to a document fingerprint. The Samtec catalog lists ESQ-120-14-G-D. TME and LCSC document the two resistor codes. Local checks verify coverage and drift. Physical fit, availability and automotive qualification remain open.
- Hot headroom is 25.68% for 5 V and 70.67% for 3.3 V using 5.50/7.40 A and 0.22/0.75 A. Ten ESD devices cover UART, I²C, SPI, USB3 and passive CAN. A 10 MΩ reverse-off assumption with 1 kΩ bleed bounds reverse output at 2.40 mV. Check FET orientation, controller behavior, switching, layout, thermal performance and ESD independently.
- Former ISO 7637-2 pulse 5a / ISO 16750-2 load-dump approximation uses 87 V, 1.5 Ω, 200 ms on 12 V and 174 V, 4 Ω, 350 ms on 24 V, at 25/125 °C. The opposed TVS pair model peaks at 45.272 V and 152.46 J across cases. Short-pulse electrical data cannot prove survival at that energy. Verify the 32 V fuse, energy rating and clamp coordination before energizing.
- Live host C11 and Zephyr 4.5.1 native_sim replay use 25 Hz virtual time. Python authenticates before passing the 64-byte payload to the paired C receiver. Both rejected reordered sequence 3, held the last valid display through 150 ms, went dark at the next 1 ms sample, recovered on fresh input and blanked immediately on disconnect. The Python companion also blanks on replay. Neither replay drives physical optics.
- Transfer matrices cover 77–81 GHz in 50 MHz increments, 0.1–0.5 mm water, TE/TM, 0/15/30° incidence and bare, dust or mud deposits. The 0.900 mm ASA and 0.425 mm PTFE stack uses 5 µm coating. Screening assumptions for dust and mud are respectively 0.1/0.2 mm, relative permittivity 3/8 and loss tangent 0.03/0.25. Minimum excess loss was 12.782 dB. Worst two-way loss was 40.563 dB at 77 GHz with 0.5 mm water, 30° TE. All 7,290 points exceeded the 2 dB veto. The pass covers withdrawal logic. Wet RF performance remains a risk.
- The pinned [synthetic extrinsics](../config/extrinsics_arch_c.yaml) project (1, 0, 10) m to (368, 320) px. Physical calibration is mandatory. The [calibration writer](../scripts/hardware/export_hailo_calib_set.py) requires independent D4 registry, replay, graph and recipe checks. Only synthetic fixture bytes exercised its RGB 640×640 tensor writer. Model Zoo 2.20.0 / DFC 3.34.0 HEF remains `BLOCKED_SDK_UNAVAILABLE`. No image release, model training or production approval occurred.

## 3V pilot and 5V fleet interpretation

The CARLA adapter restores settings on abort and supplies a 25 ms step. Calibrate fog, rain and headlight actors separately in the lab. Four weather conditions crossed with four speeds produced eight quality drops above 40% with VISION LIMITED and ten required pothole suppressions above 45 km/h or in monsoon rain. The 45 km/h clear control retained the glyph. Conservative two-degree icon footprints covered zero central pixels. Forty numbered slots × four synthetic response events exercised the logger. Real entries require consent and license confirmation. The ledger contains no driver identities.

Seed 2944 samples one encounter per kilometre without opening a HUD or radio. The baseline `03bf707` log was reproduced with SHA-256 `f2045a96f5ec06ab825ba6ae7869df2ef94024ac654d3ac9b2e99660523400e8`. Paired scoring checks identical first-burst timestamps, fault draws, speed, camera candidate, truth, ranges, return counts and IMU availability. All 100 original unwarned positives are accounted for below. Vetoes take precedence in wet, thermal, single-IMU order. The per-event log retains overlapping causes.

| Outcome | Original 50 ms | Updated, including one optional retry |
|---|---:|---:|
| Positive encounters | 469 | 469 |
| Wet withdrawal | 72 | 72 |
| Thermal latch without wet withdrawal | 3 | 3 |
| Single IMU without a preceding veto | 0 | 5 |
| Total `SAFETY_VETOED` | 75 | 80 |
| `TRUE_MISS`, absent camera match | 25 | 12 |
| True FCW | 369 | 377 |
| Eligible recall | 369/394 (93.65%) | 377/389 (96.92%) |
| All-positive recall including vetoes | 78.68% | 80.38% |
| False FCW per 10,000 km | 3 | 2 |

The original single-IMU path still transmitted five true and one false alert. The new path retains diagnostics, inhibits the display and restarts normal confirmation after requalification. Even retaining the original 394 denominator, 377/394 is 95.69%. The updated first burst alone yields 364/389 (93.57%). **The horizon alone recovers none of the 25 missing camera matches.**

A coherent unlabelled closing track requests one extra burst at 75, 100 and 125 ms. The request uses sensor observations only. All 97 requests, including 72 negative scenes, retain the radar returns. A separate seeded stream assumes half the camera dropouts persist. Otherwise it redraws the original camera probability (0.94 for a target, 0.22 for glare clutter or 0.012 for other negatives). Three fresh labelled matches are mandatory. Thirteen more positives warn at 125 ms from the initial unlabelled return, 50 ms from the first labelled match. That exceeds 120 ms from the first unlabelled return and must be reviewed for field use. Persistent dropout would leave recall below target. These synthetic windows at about 20 m measure warning occurrence, not stopping feasibility, continuous road exposure or real recall.

| Injection | Safe outcomes | Criterion |
|---|---:|---|
| Monsoon | 1,457 | Wet veto, then eight dry reference samples |
| Glare | 1,223 | Debounce, no unconfirmed FCW and return to day mode |
| 8–15 g shock | 338 | One impulse, then rearm |
| Tunnel | 240 | Brief holdover, expiry, then valid fix |
| One IMU missing | 135 | Isolate and requalify after eight good pairs |
| Corrupted TLV | 296 | Reject malformed length and recover a split valid frame |
| 43 °C ramp | 72 | Latch off through cooldown. Only the next independent fixture starts cold. |

## Reproduce from the repository root

Use a fresh output directory. The runner writes `metrics.json` and `shadow.jsonl` and exits nonzero for any failed virtual criterion or link budget. To include the original per-km outcomes, supply `--baseline /path/to/03bf707/shadow.jsonl` from the evidence bundle. An unrecognized baseline fails the digest check.

```sh
python -m pip install -e ".[dev]"
cmake -S glasses/firmware_c -B build/glasses -DCMAKE_BUILD_TYPE=Release
cmake --build build/glasses --parallel
ctest --test-dir build/glasses --output-on-failure
python -m pod.bench.loop
python -m scripts.hardware.stress
python -m virtual_gates --out build/twin
```

For the Linux verification run, ngspice 44.2 was on PATH. Without it the solver reports only the analytical result. With a configured Zephyr 4.5.1 workspace and host compiler, add the live peer as follows.

```sh
ZEPHYR_TOOLCHAIN_VARIANT=host west build -b native_sim/native/64 -d build/twin-native glasses/firmware_zephyr -- -DRV_NATIVE_LINK=ON
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m virtual_gates --native build/twin-native/zephyr/zephyr.exe --out build/twin-native-report
```

**PHYSICAL_GATE_OPEN** applies to temple heat, TMP112 response, hardware D2 cutoff, optics and VLT, HUD and wireless timing, carrier fabrication and electrical protection, RF/radome and extrinsics, BIS/WPC, Hailo hardware, the ≥40 licensed-driver study, ARAI Pune track and real 10,000 km shadow trial. The existing Fluent, MAPDL, HFSS and Fusion 360 release gates retain their separate evidence requirements.
