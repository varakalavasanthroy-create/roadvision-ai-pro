# Architecture C fault replay and mixed-data handoff

**PHYSICAL_GATE_OPEN** · Bench only · **PUBLIC_RELEASE_PENDING** · HEF **BLOCKED_SDK_UNAVAILABLE**

The history of this branch includes the Phase 1 handoff in `761bd9b` (#40) and the complete #41 head `e45534b`. Both PRs merged before this follow-up. Changes after that head require a separate integration decision. Follow the [wiring and isolation procedure](HARDWARE_BRINGUP_RUNBOOK.md) before any lab test.

## Runtime and failure policy

- Supply a calibrated projection to `Fusion` through `pod.bench.recovery.extrinsics`. Bind an independently reviewed hash and keyed mount identifier. Coordinates in metres go from leveled right/down/forward to the rectified 640 pixel camera via R, t and K. Reject reflection, nonfinite values, wrong mount and unmeasured transforms. The [identity example](../config/extrinsics_arch_c.yaml) requires explicit simulation mode.
- `RadarStream` buffers fragments, validates lengths, side information and ordering, and scans past a plausible corrupt length only after validating a complete successor. TI OOB lacks payload authentication. Arbitrary plausible bit flips can escape detection. Use `radar_service` with a withdrawal callback that clears tracks and immediately commands a blank. Supply either the USB data device or an allowlisted peer address with the local listener address and port. TCP uses an incoming connection. UDP requires one complete datagram per frame from a reviewed bridge. The UART data port stays at 921600. No restart sends RF commands. Only unpadded packets and uniform 00 or FF alignment bytes are accepted. Verify against captures from the actual EVM firmware. A gap, rejection, EOF or timeout restarts with a fresh parser and 50 ms exponential retry up to 2 s. A valid frame resets the backoff. Re-establish clock lock, calibration and D1 history before enabling anything.
- At 40 Hz, a reference SNR drop of at least 2 dB immediately withdraws alerts. Recovery requires eight consecutive fresh dry samples with drop at most 1 dB. Never estimate a dry reference from the strongest scene return.
- Transfer ownership of writable contiguous uint8 RGB 640×640 buffers to `LatestFrames.offer(exposure_us, rgb)`. `PodRuntime.latest` leases the newest without copying and calls a capture builder with the original timestamp. Pending depth defaults to three. Discarded, expired (10 ms or more) and consumed buffers are zeroed. Conversion, detector input and transport can still copy data. UVC dequeue time cannot stand in for an exposure timestamp.
- Live ICM-42688-P range is ±16 g at 200 Hz, 2048 counts/g. A 5–15 g vertical peak flags an impulse. This does not establish a pothole location. A missing, stale or frozen channel can be isolated. Repeated codes alone on both resting devices do not isolate a channel. For drift, pass the independently diagnosed 1-based `imu_fault` to the runtime. When a separate reference establishes standstill, `stationary_verified=True` checks each device against gravity and zero angular rate. The bench thresholds are 0.5 m/s² and 0.05 rad/s. Hold on ambiguous readings and isolate only after three consistent outliers on one side. Never infer standstill from lost GNSS. Count a shock once and rearm below 4 g. Reject unexplained disagreement, loss of both or switching to a previously failed channel. Require eight consistent pairs to restore redundancy. With only one channel, restrict internal hazards to corroborated FCW and blank visual output through requalification. The live probe reports degraded samples as a hold.
- On a missed fix, allow at most 100 ms from the last valid measurement. Restrict to radar-led FCW at TTC ≤2 s. Invalid or expired fixes withdraw immediately. Clock uncertainty ≥1 ms requires relock. GPS never fabricates speed or extends a track.
- VEML7700 register 0x1300 selects 1/8 gain and 25 ms. The nominal linear coefficient is 0.0042 × 16 × 32 = 2.1504 lx/count. Verify it with a calibrated source. Enter glare after two samples above 50 klx and leave after four below 40 klx. A single high spike already restricts fusion. The C dimmer holds the pre-spike level while qualifying 50 ms of high light. A real transition to darkness remains immediate. Saturated readings are invalid.
- TMP112 missing, invalid or unchanged for 10 s latches off. Five seconds unchanged causes conservative dimming even at a stable temperature. The Pi withdraws visual requests during throttle. The reference dummy load halves the lit pattern at 41.5 °C, goes audio-only at 42.3 °C and shuts down at 43 °C. Pod readings cannot certify skin contact. The independent 5 + 1 + 2 ms D2 watchdog budget excludes thermal conversion time. Test with a scope and photodiode.
- Reconnect a disconnected companion with a new provisioned session ID and key. Continue independent supervision through RF loss. Only eligible FCW chevrons may light outside the five-degree central mask. Several hazards in the same direction share a chevron. Pothole, glare and animal names are never rendered in the centre.

## Replay boundaries

**Historical results for the #41 branch at 67ced27.** The current replay adds mandatory visual withdrawal during IMU isolation, 1,344 YOLOX-format frames and 1,360 RT-DETR-format frames. It measures CPU time alongside packet wall time. The current [independent timing and gate checks](VIRTUAL_5GATE_PREQUALIFICATION.md) include a loaded 25 Hz writer. Check the local run and CI artifacts for each revision.

After building the host C bridge, run `python -m scripts.hardware.stress` and `python -m pytest -q tests/integration/test_hardware_realworld_stress.py`. Each stream uses procedurally rendered road RGB with rain, glare, shot noise, read noise and row offsets. A scripted detector injects pedestrian, auto-rickshaw, cattle, pothole and glare proposals. Each cycle feeds fragmented radar, the camera ring, navigation, the pod state machine and an authenticated loopback. A host C bridge replays every tick using the same accepted ICD bytes and no receive event on coalesced ticks. Motion faults include a missing IMU, 8 g shocks and GNSS outages. The last tick injects 43 °C, a missing IMU, 9 g, a wet reference and over 50 klx together. Thermal shutdown takes precedence. Check the four-slot chevron permutations separately with `tests/test_arch_c_hardening.py`.

| Recorded SIL run | YOLOX-S format | RT-DETRv2 format |
|---|---:|---:|
| Frames and C ticks | 1,024 | 1,200 |
| Authenticated packets | 524 | 615 |
| Recovered headers / dropped camera buffers | 60 / 54 | 71 / 63 |
| First radar confirmation | 50 ms | 50 ms |
| Modeled arrival P95 / max | 7.700 / 7.996 ms | 7.695 / 7.996 ms |
| Worst host packet P95 / max | 0.426 / 6.610 ms | 0.436 / 5.466 ms |
| Worst host cycle P95 / max | 5.995 / 96.117 ms | 4.909 / 68.369 ms |
| Glare-only frames / unconfirmed alerts | 86 / 0 | 105 / 0 |
| C strokes checked / foveal pixels | 5,416 / 0 | 6,360 / 0 |
| Modeled thermal command / independent watchdog | 4 / 8 ms | 4 / 8 ms |

The 4 ms budget assumes a separate 1 kHz supervisor has a fresh thermal reading, then allows 1 ms for enable fall and 2 ms for decay. The 40 Hz trace checks state changes. It cannot measure sensor-to-dark latency. The 8 ms watchdog model uses a separate progress-loss injection. Both bounds exclude thermal conversion. The simulator varies normal contact temperatures by one TMP112 code per second. A frozen left channel with a changing right one exercises the five-second dim and ten-second shutdown.

Host columns show the highest P95 and maximum across three consecutive paired runs. The #41 branch also saw host overruns of 15.362, 26.516 and 14.761 ms in additional local runs. The replay now yields the event loop between simulated exposures to drain cancelled write timers and runs in its own process. Each measured wall-clock packet still counts, with no retries or filtering. OS scheduling can still interrupt this software path.

The simulated receiver timestamps use a varying 2–8 ms transit delay. Packet P95/max are measured from authenticated transmit timestamps to those simulated arrivals. The measured host packet timer covers encode, tag, loopback, authentication and synchronous sink. Host cycle timing also includes the mock detector and fusion. Python scheduling can exceed 10 ms. Neither timer measures BLE, actual detector inference, optical latency or a real-time guarantee. Compare [the evidence hashes](ARCH_C_REVIEW_SOURCES.json) when reproducing work.

## Carrier review

Compare the [BOM](../hardware/pcb/carrier/BOM.csv) and [KiCad connectivity](../hardware/pcb/carrier/pod_carrier.net) with a fresh export. The pinmux validator checks both byte for byte. This is a **PRE_FAB_SOFTWARE_NETLIST_PHYSICAL_GATE_OPEN** module interconnect. Connector order and protection blocks are logical. Never assign footprints directly from these terminal numbers.

| Rail | Part candidate | Nominal | Assumed hot | Load allocation | Hot headroom |
|---|---|---:|---:|---:|---:|
| SYS5 | LM70880QRRXRQ1 | 8 A | 7.4 A | 5.50 A | 25.68% |
| SENS3V3 | TPS62160QDSGRQ1 | 1 A | 0.75 A | 0.22 A | 70.67% |

ERC reserves at least a quarter of each assumed hot rating and budgets the second converter at 80% efficiency. Verify hot ratings with a thermal design and measured curves. Allow for external USB-C PD conversion, inrush and cable drop. Two opposed common-anode LDP01-35AY parts have 30 V stand-off. The 60 V screen is a design ceiling, not a verified clamp. Check surge energy, reverse stress, 24 V charging and jump start, fuse voltage and interruption capability, LM74700-Q1 plus external FET, filter stability, cooling and ground returns. Recheck the fuse suffix and all order codes before procurement. ISO 7637-2 pulses and ISO 16750-2 load dump require independent verification.

TV1–TV10 cover GNSS UART and PPS, I²C and ALERT, SPI and DRDY, USB2/3 pairs and optional passive CAN. No Pi CAN interface or USB power switch is inferred. Verify polarity, pin numbers, stubs, ESD return impedance, shield bonding, capacitance and eye diagrams. The BOM omits converter internals, detailed passives, enclosure and harness design. No manufacturing release.

## Mixed data

The [source manifest](ARCH_C_REVIEW_SOURCES.json) records observed metadata and model hashes. Publisher claims and mutable API responses are review evidence. No public images were downloaded, processed or released. Keep the existing D4 registries, IP-011, 109/120 checkpoint and reported 114/120 experiment separate.

| Source | Findings | Decision |
|---|---|---|
| [IndiaScene365 v2](https://data.mendeley.com/datasets/pwffhg6nhz/2) | DataCite reports roughly 3,000 frames and 34 classes with CC BY 4.0 and an embargo access tag. Availability date 2026-05-17. The empty root has 23 folders. Publisher metadata lists 1,002 PNGs (736 distinct hashes), 861 XMLs (858) and 856 text files (799), including 54 empty text files. A sample XML request returned HTTP 403. Class names, image/label pairs, groups and content remain unverified. | CANDIDATE_PENDING_HUMAN_SIGNOFF |
| [ThirdEye benchmark](https://huggingface.co/datasets/thirdeyelabs/indian-road-benchmark) | Publisher reports 904 Delhi NCR frames split by drive, 450 dev, 454 blind, 2,705 agreed dev boxes and 2,730 ignore regions. Blur is self-reported. The label fetch returned HTTP 401. Only vehicle, two/three-wheeler and pedestrian have direct proposals. Generic animal and rider require review. No pothole or speed-breaker category. | CANDIDATE_PENDING_HUMAN_SIGNOFF for metadata review only. Existing exclusion still blocks use, including benchmark evaluation. |
| [YOLOX #1915](https://github.com/Megvii-BaseDetection/YOLOX/issues/1915) | No authoritative checkpoint grant in the reviewed issue or comments. Code terms alone cannot settle COCO weight rights. | No weight import |
| [RT-DETRv2-R18VD](https://huggingface.co/PekingU/rtdetr_v2_r18vd/tree/5650961749fa93567c0d46fc7f43ea4f9e914107) | Publisher marks Apache-2.0. Exact 80,904,640-byte safetensors matched the pinned SHA-256. COCO lineage and commercial model distribution need independent review. | LOCAL_EVALUATION_ONLY |

The [offline inventory tool](../scripts/hardware/scene_inventory.py) accepts a saved `folders.json` listing and one complete `<folder UUID>.json` file per folder. Use `python -m scripts.hardware.scene_inventory "$LISTINGS" "$NEW_FILE"`. It never follows file URLs. The canonical 2,719-row metadata SHA-256 is `28b3ec3b4befe5a5813b7d6d44dbd4875dcff42e3ba642b7959a8e2c981199bc`. This identifies the sorted file records alone. Duplicate hashes and zero-byte text sidecars require review before splitting or interpreting negatives. The source manifest also records the two ThirdEye annotation Git object IDs and the publisher's 12 categories.

For annotation review only, run `python -m scripts.hardware.indian_data IndiaScene365-v2 labels.json` or use `ThirdEye-dev` on lawfully available metadata. No image path is resolved. Use `scene_sidecar` for one verified YOLO, CreateML or explicit VOC coordinate convention per image. Ignore crowd regions and adjudicate ambiguous labels. A mapping proposal never establishes exhaustive labels. Use `local_redaction` only on consented custodian frames with independent face and plate detectors. It destroys the input and returns a RAM-only preview. Verify face, plate and metadata removal separately before release.

Use the [Run 10E process](RUN_10E.md) for an independently approved package. Require the same approved registry SHA-256 in the pinned checkout and current main. After approval use `python -m scripts.acquire_public_detection "$REGISTRY" "$PIN" "$DATA" --local "$APPROVED_ZIP"`. Keep route, vehicle, capture session and clip, scene or video groups disjoint. Require all six classes in each split, including the held-out Indian evaluation split. Reject repeated pixel hashes and changed imagery.

Each signed-off split grant must also authorize the requested purpose (`mixed_training` or `int8_calibration`, boolean true), with `faces_verified` and `plates_verified` true per source. Require a `synthetic_replay` object with source `CARLA-synthetic`, rights_record and a field named for the purpose containing the exact approved renderer index SHA-256. Original smoke approval is insufficient. Mixed use additionally requires independent re-review of the pinned weight scope and a `pretraining` record binding revision, sha256, rights_record and explicit commercial_training, upstream_reviewed, model_distribution and private_kaggle permissions. Do not alter the notebook or self-issue a pin to clear a hold.

The [private notebook](../notebooks/RoadVision_Mixed_Real_Synth_T4x2.ipynb) defaults to checks only. A future approved checkout is necessary before training. Each of two ranks takes three distinct real frames and one replay per step. Each global batch has six real frames, one fog and one glare example. Drop the final incomplete real batch after shuffling. Use two frozen-backbone epochs in twelve, AMP and weighted Hungarian-matched classification alongside native losses. Exclude prefixed denoising queries from the supplemental match. Normalize weighted cross-entropy by match count so the weights also affect single-class batches. Compare per-class precision, recall and empty-frame alerts at 0.25 confidence and 0.5 IoU on held-out Indian and synthetic glare partitions. These are diagnostic metrics. No external leaderboard submission or automatic promotion.

## Edge handoff

CPU graph checks passed for both prior scratch exports, the original 80-class model and an untrained six-class transfer with reinitialized category heads. The six-class graph has input float32 [1,3,640,640] and outputs [1,300,6] and [1,300,4]. Local parity max error was 0.0000191 across two test tensors, with median 677.90 ms on ten CPU samples. The original 80-class maximum error was 0.0000329 after row matching on one tensor. These checks do not prove accuracy, supported Hailo operators, INT8 quality or FPS.

### Reproduce the six-class transfer check

Use local pinned config and safetensors files with Torch 2.8.0 CPU, Transformers 4.57.6 and ONNX Runtime 1.23.2. Output directories must be new. No training data or externally supplied scripts are loaded.

```sh
python -m scripts.hardware.check_transfer "$LOCAL_R18" build/transfer-reference
python tools/run10c/hailo8l.py build/transfer-reference/transferred.onnx --check-inputs --zoo "$ZOO"
python -m scripts.hardware.check_transfer "$LOCAL_R18" build/transfer-default --optimized
```

The seed-42 reference rerun disabled MKLDNN and used ORT basic optimization. Maximum absolute error on noise and black inputs was 0.00007033. The median of ten host inferences was 857.69 ms. The ordinary optimized path **failed** the all-black parity check with maximum absolute violation 0.00180221. Both exports produced identical ONNX bytes. Preserve the existing 0.0001 relative and absolute tolerances. The diagnostic reference pass cannot clear the optimized path. The Model Zoo 2.20.0 static input check passed. Review 9 GridSample, 12 ScatterND, 2 GatherElements and 1 TopK operations with DFC before relying on accelerator support.

### Calibration and compilation

After separate calibration approval, use these Linux commands inside the reviewed DFC 3.34.0 environment with all resolved paths mounted at identical locations. Pin a clean Model Zoo 2.20.0 checkout at `4a189d6ee6c99bdb19a70d998b49a86d25ac61c7`.

```sh
python tools/run10c/hailo8l.py "$MODEL" --check-inputs --zoo "$ZOO"
python -m scripts.hardware.export_hailo_calib_set \
  --data "$DATA" --registry "$REGISTRY" --pin "$PIN" --zoo "$ZOO" \
  --model "$MODEL" --model-sha256 "$MODEL_PIN" \
  --recipe "$RECIPE" --recipe-sha256 "$RECIPE_PIN" --out "$NEW_DIR"
```

For the fleet R34 route, read the [separate approval contract](R34_MIXED_TRAINING.md) and use the independently reviewed graph and report. The writer checks the existing harness dry run and emits the fully resolved command in a private manifest. The compiler form is `hailomz compile --yaml "$RECIPE" --ckpt "$MODEL" --calib-path "$NEW_DIR/png" --hw-arch hailo8l`. Inspect only. Keep normalized float32 HWC NPY separate from uint8 RGB PNG and normalize exactly once in the reviewed recipe. The existing compiler gate still excludes public lineage. Never relabel public frames as fleet or CARLA. Require independent approval and an eligible lineage before compilation. Keep HEF, target power, latency and accuracy gates open.
