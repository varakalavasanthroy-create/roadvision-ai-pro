# Architecture C virtual prequalification

**Hold release.** Four software screens met their criteria. The truck warning failed the wet stopping-distance criterion. The badge identifies the evidence category. The result column records the actual decision.

| Virtual stage | Result | Measured or modeled evidence | Scope |
|---|---|---|---|
| 1V · Optics and heat | PASS | 40.081 °C nominal upper estimate, 5.663 ms electrical plus light budget, 86.621% VLT, 0 central pixels | `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)` |
| 2V · Pod, PCB and radio | PASS for component screens | 34 BOM references, 25 order codes, 13 matching host/Zephyr ticks, 90 wet cases correctly vetoed | `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)` |
| 3V · Human factors | PASS for harness | 16 policy cases, 160 simulated response records, 0 people | `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)` |
| 4V · Closed track | **FAIL** | 50 ms confirmation, 78.89 m remaining against 130.16 m required | `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)` |
| 5V · Passive shadow trial | PASS for specified fault criteria | 10,000 sampled km, 0 crashes, 0.03 false FCW/100 km, 3,761/3,761 safe responses, 100 missed positives | `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)` |

## Safety decision for the 80 m truck

The dry sensor reference and 10 m optical visibility fixture use 50 mm/h rain, level pavement and 80 km/h closing speed. The [Kalman tracker](../pod/fusion_kalman.py) sees three independent frames at 0, 25 and 50 ms. TTC is 3.550 s at confirmation, 3.525 s at 75 ms and **3.500 s at 100 ms**.

The repository [stopping model](../sim/physics/geometry_ssd.py) uses 2.5 s driver reaction plus 0.12 s system latency and friction 0.35. At 22.222 m/s, the required distance is 130.160 m. Warning at lock is **51.27 m short**. A separate 50 ms acquisition interval requires first detection by 131.27 m if that interval falls outside the latency budget. Even counting acquisition inside the budget, first sight at 80 m is insufficient.

| Scenario | First warning | Interpretation |
|---|---|---|
| Earlier truck acquisition at 150 m, default tracker | 950 ms, 128.89 m | 1.27 m short. The probability threshold delays the warning. |
| Same acquisition, experimental 7 s horizon | 50 ms, 148.89 m | Positive control only. Production thresholds remain unchanged. |
| Two/three-wheeler crossing into lane | 150 ms, 23.50 m longitudinal, 2.294 s TTC | No pre-entry alert |
| Night pedestrian after a 50,000 lux spike | 150 ms, 31.30 m longitudinal, 1.733 s TTC | No alert from two transient radar returns before pedestrian entry |
| Unlit cattle and barricade | 50 ms, 36.89 m, 1.660 s TTC each | Urgent warning only. Collision avoidance and actuation remain unverified. |

Before moving to track testing, review the operating speed envelope and the trade-off between earlier warnings and nuisance alerts. Qualify usable radar range and confirm the full pod policy under wet conditions. The bench fusion path can independently restrict the TTC horizon.

## Packet timing and portability

Linux cloud, Python 3.12.14, `perf_counter_ns` around packing through authenticated synchronous companion sink return. Every repeat advances the sequence and virtual timestamp by 40 ms. No sleep, omitted slow packets or percentile trimming. CPU 0 affinity and one BLAS thread were used for the final replay. FIFO was off. These observations do not bound wireless, inference, OS scheduling or sensor-to-photon time.

| Replay | Packets | Mean ms | P95 ms | P99 ms | Maximum ms | Over 10 ms |
|---|---:|---:|---:|---:|---:|---:|
| Laptop report from operator | 200 | — | — | — | — | 7 |
| Linux before, same repeat inputs, unrestricted scheduling | 1,000 | 0.041002 | 0.052408 | 0.603738 | 2.776872 | 0 |
| Linux after, single CPU | 1,000 | 0.022183 | 0.050396 | 0.257256 | 1.307805 | 0 |
| YOLOX-S scripted monsoon loop | 524 | 0.115242 | 0.324921 | 0.644283 | 0.854253 | 0 |
| RT-DETRv2 scripted monsoon loop | 615 | 0.104727 | 0.237383 | 0.466488 | 1.354274 | 0 |

The laptop issue was not reproduced on the original laptop. Early unrestricted cloud monsoon runs exceeded budget, including 10.053, 10.330 and 20.181 ms maxima. Scheduling conditions differ, so the improvement cannot be attributed solely to code. The final full-cycle maxima were 29.952 and 11.551 ms respectively. The latency requirement here applies to the link alone. Repeat on the target host under contention before relying on the budget.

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

Seed 2944 samples one three-frame 40 Hz encounter per kilometre. No HUD or radio transport is opened. The 10,000 distance bins exercise the pod fusion and mock sensors without continuous driving or real imagery. The independent recount found 369 true warnings, 3 false warnings and **100 missed positives out of 469**. The false-warning metric depends on the synthetic return and camera probabilities. It provides no estimate of road recall.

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

Use a fresh output directory. The runner writes `metrics.json` and `shadow.jsonl`, then exits **1** for the two failed 4V margins. Regression tests assert that unsafe cases are reported. A green test suite cannot override a failed safety criterion.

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
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 taskset -c 0 python -m virtual_gates --native build/twin-native/zephyr/zephyr.exe --out build/twin-native-report
```

**PHYSICAL_GATE_OPEN** applies to temple heat, TMP112 response, hardware D2 cutoff, optics and VLT, HUD and wireless timing, carrier fabrication and electrical protection, RF/radome and extrinsics, BIS/WPC, Hailo hardware, the ≥40 licensed-driver study, ARAI Pune track and real 10,000 km shadow trial. The existing Fluent, MAPDL, HFSS and Fusion 360 release gates retain their separate evidence requirements.
