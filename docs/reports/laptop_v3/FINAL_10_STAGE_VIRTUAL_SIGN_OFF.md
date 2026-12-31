# RoadVision v3 · virtual qualification review

**HOLD · PHYSICAL_GATE_OPEN**. Eight virtual stages met the software criteria. Keep the previous detector as the reference. The revised filter is an opt-in local experiment.

Prior v3 software simulations on 08fa907 for stages 1, 4 and 6–9. Stage 5 rescored from frozen FP32 predictions. The image replay and shadow run used 2be4d0f plus this change. The final CI suite, native Zephyr controls and radio checks ran again after syncing PR #44 at 3c5c03b.

| Stage | Scope | Result | Evidence |
|---:|---|---|---|
| 1 | Architecture C | VIRTUAL_PREQUALIFIED | 6 reference profiles and the 40 Hz three-frame lock |
| 2 | Firmware and bench | VIRTUAL_PREQUALIFIED | C11 build and three CTest suites, pin map and mock self-test |
| 3 | CI and IP-011 | VIRTUAL_PREQUALIFIED | Windows virtual suite, Ruff, mypy and strict firewall |
| 4 | CAE handoff | VIRTUAL_PREQUALIFIED | 17/17 saved input hashes and 6,528 mesh cells. Solver evidence remains open. |
| 5 | Vision, RL and export | HOLD | Retention improved. ThirdEye recall and real unmatched predictions miss the limits. Hailo compilation remains open. |
| 6 | Optics and thermal | VIRTUAL_PREQUALIFIED | 86.62% modeled VLT, zero central pixels and 5.663 ms modeled switch response |
| 7 | Pod, PCB and radio | VIRTUAL_PREQUALIFIED | 25 reviewed part codes, 90/90 wet vetoes and native Zephyr regression |
| 8 | Human factors harness | VIRTUAL_PREQUALIFIED | 160 simulated reactions in 16 conditions. No participants. |
| 9 | Virtual track | VIRTUAL_PREQUALIFIED | 148.89 m truck lock with 18.73 m modeled reserve at 80 km/h |
| 10 | Shadow fleet and replay | HOLD | Packet deadlines met on the completed rerun. No camera output reached fusion within the freshness window. |

## Stage 5 · detector comparison

The same R34 graph produced both sets of FP32 predictions. The revised postprocessor discounts unsupported pedestrian proposals and weaker overlapping boxes. A sparse-scene penalty applies only when a strong proposal leads at most four positive-logit queries. The adjustment cannot increase any score. No retraining or cloud upload was involved in this revision.

| Metric | Mixed v3 | Revised |
|---|---:|---:|
| Real pedestrians / 36 | 33 | 33 |
| All real matches / 133 | 76 | 76 |
| Unmatched real boxes | 2373 | 1700 |
| Real mAP50 | 16.19% | 18.41% |
| Real mAP50–95 | 8.05% | 9.07% |
| Stress hits / 120 | 116 | 116 |
| Stress excess pedestrian boxes | 522 | 30 |
| Stress precision | 18.18% | 79.45% |
| Stress pedestrian AP50 | 93.84% | 95.15% |
| Empty scenes with alerts / 40 | 23 | 4 |
| ThirdEye recall | 79.40% | 76.42% |
| ThirdEye mAP50 | 47.18% | 46.40% |
| ThirdEye mAP50–95 | 25.63% | 25.35% |
| GPU FPS | 17.34 | 20.02 |
| GPU median ms | 57.32 | 49.79 |
| GPU P95 ms | 63.87 | 54.06 |

Counts use confidence 0.25 and IoU 0.50. AP uses ranked predictions. The 64 real frames are partially annotated. Unmatched boxes include unlabeled objects. There are no speed-breaker positives. The stress metric counts all unmatched pedestrian detections, including duplicates on positive frames. The ThirdEye development set covers 450 labelled images in four overlapping classes.

**Selection bias.** Geometry, support, overlap and score penalties were explored on these same real and synthetic development sets. The numbers describe the selected operating point. Independent crowded, distant-pedestrian and night-glare tests are required. On ThirdEye, pedestrian matches fell from 332 to 248 of 442. ThirdEye recall remains below 80% and the conservative 80-unmatched-box real screen still fails.

Timing used Intel(R) Arc(TM) Graphics (iGPU) and OpenVINO 2026.5.1-23908-ab249a03430-releases/2026/5.1. Paired, alternating order on 64 predecoded 640×640 RGB frames, batch one, warmed, FP16 requested. Includes normalization and box decoding. Excludes camera capture, fusion and transport. Earlier forward-only FPS is a different measurement.

The frozen ONNX graph retained 6/6 numerical checks, a fixed 640-square input and 30 local calibration tensors. The new filter runs on the host. DFC operator compatibility, quantization, HEF, sustained end-to-end latency and Hailo-8L operation are open.

## Policy and replay

The shielded policy is a separate bench experiment. The original PR #43 controller remains available. The enriched policy uses temporal persistence, radar azimuth overlap and glare saturation in simulation. Shadow proposals cannot authorize alerts or extend evidence age. The 2,000 training episodes and 1,000 paired simulations used simulated cues.

| Policy | Glare false | All false | Retained / 79 | Locks / 516 | Shield violations |
|---|---:|---:|---:|---:|---:|
| static | 43 | 74 | 79 | 516 | 0 |
| v1 | 2 | 27 | 35 | 516 | 0 |
| v2 | 43 | 74 | 79 | 516 | 0 |
| double_dqn | 6 | 37 | 79 | 516 | 0 |

The local policy matched 6/6 examples with P99 0.0334 ms. Its 4782-byte binary remains untracked under IP-009. SHA-256 `df33ecf6f0f1713500b90031fb32cafee09ce11c147314cf0b072c3ba8667437`.

The 10,000 km synthetic shadow run had 0 crashes, 2 false FCWs, 96.92% eligible recall, 80.38% all-positive recall and 100% recovery. It runs independently of the image detector.

Three real-image trials each offered 200 local validation images and 50 Mumbai frames, including 25 glare variants. The camera worker predecoded the replay into volatile memory. A depth-one mailbox drops superseded frames. The sender uses 400 simulated radar ticks and 250 authenticated packets per trial. The policy runs in shadow.

| Trial | Accepted | Service >10 ms | Mean ms | P95 ms | P99 ms | Max ms | Schedule max ms | Inferred | Fresh | Lit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 250 | 0 | 6.229 | 6.343 | 6.413 | 6.612 | 8.278 | 180 | 0 | 0 |
| 2 | 250 | 0 | 6.260 | 6.561 | 6.998 | 7.355 | 8.818 | 188 | 0 | 0 |
| 3 | 250 | 0 | 6.234 | 6.360 | 6.417 | 6.449 | 8.537 | 184 | 0 | 0 |

Service includes 6 ms modeled BLE. Schedule delay also includes wakeup jitter. The completed rerun had 0/1,000 isolated misses and 0/750 loaded service misses. The historical 0/2,500 figure combines an earlier isolated 1,000 and two separate 750-packet CPU and GPU replays. It is not a single new trial.

The first post-sync attempt had two isolated misses and 5 and 18 loaded service misses before a rejected GATT write interrupted the third trial. A sender now withdraws if age rounding could regress the wire timestamp. Above-normal sender priority is local to the Windows replay process. The completed replay had no crashes, zero central pixels and an 8 ms modeled cutoff. All camera results missed freshness or synchronization. No illuminated live alerts were demonstrated. Keep the 35 ms age and 25 ms radar alignment bounds. A separate Windows mock with a lightweight detector initially produced no illuminated frames. High-resolution worker pacing restored visible mock alerts. That mock and the nine Zephyr controls do not close the real-image gap.

## Verification and remaining work

Windows virtual pytest with the test process at above-normal priority — 1201 passed, 4 skipped, 4 deselected. The first run on this base at default priority failed one timing test (9/1,000 isolated and 23/250 scheduled mock deadlines missed). Repeating with the same limits gave 0/1,000 and 0/250. Windows scheduling remains a risk. CTest passed 3/3 under C11 with warnings as errors. Ruff, mypy including win32 mode, bench mock, pin mapping, whitespace and strict license checks passed. Four release tests still fail as expected.

Fluent needs the verified input case. MAPDL needs full-assembly validation. HFSS remains unavailable and Fusion 360 authentication is blocked. Physical thermal, photodiode, optics, RF chamber, EMC, mounting, human factors, track, passive fleet, BIS and WPC evidence remains open.

[Metrics](final_metrics.json) · [Local inventory](LOCAL_DATASETS_INVENTORY.json) · [Cloud boundary](cloud_boundary.json) · [Sources](../../RESEARCH_PAPERS_INDEX.md) · [Reproduction](../../../experiments/laptop_v3/README.md)
