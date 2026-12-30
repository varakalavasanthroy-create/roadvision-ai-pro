# RoadVision AI Pro — Master Plan v2.0

**Approved engineering planning baseline · Architecture C · Stages 0–12**

RoadVision AI Pro is designed to give drivers brief hazard warnings through clear, lightweight glasses. A removable exterior pod senses the road and assesses threats. The glasses decide whether a warning can be shown safely. The driver retains full control of the vehicle.

The owner approved this plan and all six decisions in [Section 6](#6-confirmed-engineering-decisions). The approval covers the engineering direction and verification plan. Implementation, certification, live road warnings and commercial deployment each require separate authorization and evidence.

| Decision | Approved direction |
| --- | --- |
| D1 — Radar timing | Qualify faster profiles, beginning with 40 Hz, while retaining three independent confirmation frames. |
| D2 — HUD fault containment | Use an independent hardware watchdog and software supervision with direct display disable. |
| D3 — Perception | Establish YOLOX as the deployment baseline. Compare RT-DETR and RF-DETR on the same hardware and data. |
| D4 — Commercial data | Use reviewed CARLA, authorized edge-redacted fleet data and [release-pinned public detector data](RUN_10E.md). IP-011 isolates RDD2022 and N-RDD2024. |
| D5 — Removable mount | Combine keyed registration, independent secondary retention and automatic calibration after every remount. |
| D6 — Motion sensing | Install one 200 Hz TDK ICM-42688-P on the glasses brow and one on the chassis-fixed pod. |

**Reading guide**

1. [Executive critique and highest risks](#1-executive-critique-and-highest-risks)
2. [Stage-by-stage audit and exit criteria](#2-stage-by-stage-audit-and-exit-criteria)
3. [Dependencies, interface contracts and early experiments](#3-dependencies-interface-contracts-and-early-experiments)
4. [Commercial licensing, regulation and patents](#4-commercial-licensing-regulation-and-patents)
5. [Consolidated execution roadmap](#5-consolidated-execution-roadmap)
6. [Confirmed engineering decisions](#6-confirmed-engineering-decisions)
7. [Pre-execution checklist and evidence status](#7-pre-execution-checklist-and-evidence-status)

**How to interpret this plan.** A locked requirement sets a product boundary. An approved decision selects an engineering direction. A proposed test allocation or experimental profile still needs qualification. All gate criteria below describe evidence to collect. A future reviewer must record the actual result for each configuration.

## 1. Executive critique and highest risks

**Retain Architecture C and move the most consequential experiments ahead of the hardware freeze.** First prove that the glasses can remain cool, the display can go dark independently and the pod can issue timely, correctly aligned alerts. Qualify the integrated system before asking drivers to respond to it.

The [existing project](../README.md) is a software-in-the-loop prototype. Preserve its requirements, test vectors, simulation and firmware policy models. The approved v2.0 plan supersedes conflicting planning assumptions. The source documents and implementations still need reconciliation in Stage 0.25.

### 1.1 Ranked risk register

| ID | Severity | Stages | Failure mode | Gap in v1.0 | Required change |
| --- | --- | --- | --- | --- | --- |
| RV-01 | CRITICAL | 2, 7, 9 | A temple exceeds 41.0 °C during normal use. | The nominal thermal calculation already misses the limit. | Introduce preventive derating and qualify the hottest contact on a worn fixture. |
| RV-02 | CRITICAL | 4–7 | A newly detected hazard appears too late. | Three samples at 20 Hz consume 100 ms before downstream work. | Qualify faster radar profiles and measure the whole path to visible light. |
| RV-03 | CRITICAL | 6–8 | A stalled processor leaves a warning illuminated. | A scheduled software tick depends on the failing processor. | Give an independent watchdog direct control of the display and measure extinction. |
| RV-04 | CRITICAL | 2, 5, 9 | A remounted pod assigns an adjacent vehicle to the driver's path. | Retention alone cannot establish pointing accuracy. | Use keyed attachment, automatic alignment checks and inhibition on uncertainty. |
| RV-05 | CRITICAL | 2, 4, 5 | Detection succeeds after the useful warning window closes. | Detection range, time to collision and stopping distance are assessed separately. | Define a useful warning envelope for each hazard, speed and surface condition. |
| RV-06 | HIGH | 1, 3, 4 | A commercial checkpoint inherits unapproved material. | Filename checks and free-text approvals cannot reconstruct training inputs. | Isolate research, verify exact rights and require traceable training records. |
| RV-07 | HIGH | 5, 8, 11 | Radar misses a target or reports a reflection in monsoon conditions. | The synthetic replay supplies an assumed target. | Measure real detection, clutter and wet-radome loss by vehicle and mounting class. |
| RV-08 | HIGH | 4, 7, 8 | Concurrent inference overruns its deadline or memory budget. | Runtime adapters do not demonstrate a compiled production workload. | Compare INT8 pipelines under sustained load on the intended hardware. |
| RV-09 | HIGH | 6, 7, 11 | A fresh transmission revives an old hazard. | Transmission time can hide the age of the observation. | Separate observation age, receipt age, session identity and withdrawal semantics. |
| RV-10 | HIGH | 1, 11, 12 | A late regulatory or patent finding forces redesign. | Approval classification and claim review follow hardware commitments. | Classify each product variant and review live claims before design freeze. |

### 1.2 Thermal feasibility

The [thermal model](../sim/physics/thermal_battery.py) uses a first-order steady-state approximation. At 38 °C cabin temperature, 0.65 W dissipation and 4.8 K/W effective thermal resistance, the model predicts **41.12 °C**.

```text
T_contact = T_ambient + P × R_thermal
38 + 0.65 × 4.8 = 41.12 °C
Maximum P at 4.8 K/W        = (41 − 38) / 4.8  = 0.625 W
Maximum R at 0.65 W         = (41 − 38) / 0.65 ≈ 4.615 K/W
```

Both calculated limits leave no allowance for measurement uncertainty. Retain the emergency thresholds at 41.5, 42.3 and 43.0 °C. Start preventive derating early enough to contain sensor error, lag and post-derating overshoot. Measure the hottest actual contact point, including both temples, under representative electrical load and solar exposure.

Treat parked-car solar soak, wearing, charging and restart as separate conditions. A unit that survives storage at 60–75 °C may still be unsafe to put on. Inhibit operation until the measured recovery criteria are met.

### 1.3 Radar timing and display extinction

The [tracker](../pod/fusion_kalman.py) requires three matched closing frames. A new track needs two complete inter-frame intervals after its first observation.

| Profile | Frame interval | First to third observation | Remaining under 120 ms | Remaining under the 80 ms target |
| --- | ---: | ---: | ---: | ---: |
| Existing 20 Hz reference | 50 ms | 100 ms | 20 ms | −20 ms |
| D1 candidate at 40 Hz | 25 ms | 50 ms | 70 ms | 30 ms |

These ideal figures exclude dropped frames, scheduling jitter and optical response. Count the confirmation interval in the alert deadline. Retain 20 Hz as a comparison case and collect separate results for new tracks, established tracks and degraded modes.

The [synthetic fault replay](../sim/replay/adverse_weather_sim.py) uses a programmed 5 ms interval. A 60 Hz display takes approximately 16.67 ms per refresh. A design that waits for the next refresh cannot guarantee the required **<15 ms** extinction. D2 therefore requires an independent hardware path and photodiode evidence.

### 1.4 Actionable warning distance

For the feasibility report's illustrative stationary obstacle on a level wet road, let driver reaction be 2.5 s, processing latency 0.12 s and friction coefficient 0.35. With speed v in metres per second, the screening model is `SSD = v × (2.5 + 0.12) + v² / (2 × 9.80665 × 0.35)`.

| Speed | Modelled stopping sight distance | Travel over the prototype's four-second horizon |
| --- | ---: | ---: |
| 40 km/h | 47.1 m | 44.4 m |
| 80 km/h | 130.2 m | 88.9 m |

This example exposes a gap between an alert threshold and the distance needed to stop. Compare measured detection range with grade, surface, speed and driver-response assumptions before claiming a benefit. The report's ideal 15.8 m optical pothole estimate supports a bounded advisory only. A detection score alone cannot establish stopping capability.

### 1.5 Commercial evidence conflict

The feasibility report identifies RDD2022 as CC BY-SA 4.0 on page 36 and uses conflicting attribution-only language later. The [current firewall test](../tests/test_license_firewall.py) rejects an RDD2022 manifest even when labelled CC-BY-4.0. D4 keeps that dataset and its derivatives out of commercial training until written clearance. Check dataset version, source terms and downstream rights independently.

## 2. Stage-by-stage audit and exit criteria

The stage numbers preserve traceability to Gemini v1.0. Work follows the dependencies in Section 3. The [consolidated roadmap](#5-consolidated-execution-roadmap) shows where a stage splits, runs in parallel or moves earlier. A stage may finish its design work while its physical claims remain open for a later gate. Record both states explicitly.

### Stage 0 — Repository, governance and requirements

**Keep** the existing monorepo, CI workflows, requirements, hazard log and commercial restrictions. **Split** governance from reconciliation of the prototype.

**Gap.** Repository initialization is already complete locally. The [SRS](SRS_ARCHITECTURE_C.md) and [gate document](VALIDATION_5GATES.md) contain a <10 ms radio criterion, while the approved target is <8 ms. C-10 and the [renderer](../glasses/firmware_c/src/hud_renderer.c) express a BLE preference where the plan requires BLE-only operation. Generic ownership cannot demonstrate independent safety review.

**Upgrade.** Inventory the existing repository and remote protections before changing them. Preserve the current tests as a comparison baseline. Map each requirement to a hazard, owner, stage, verification method and evidence type in a requirements traceability matrix (RTM). Protect safety, protocol, licensing and release-policy changes with independent review.

**Exit checks**

- Assign unique IDs to 100% of locked requirements and link every safety requirement to a hazard and test.
- Reconcile C-01 through C-14 with the approved decisions. Leave zero contradictory requirements at the affected design freeze.
- Verify mandatory CI checks, protected branches and review ownership using actual repository settings. Keep unknown settings open until checked.
- Record zero unreviewed commercial dependencies in any releasable inventory.

### Stage 1 — Research, supplier evidence and freedom to operate

**Keep** the research manifest, structured paper cards, supplier documents and patent claim review. **Parallelize** research, regulatory classification and patent review.

**Gap.** The original brief describes 39 open-access and six supplier-controlled items. The exact manifest was unavailable during the audit. A public product page cannot settle every interface, timing or thermal assumption.

**Upgrade.** Give each record a source, identifier, revision, relevant page, supported requirement, access terms, evidence classification and open questions. A future downloader may retrieve only approved open-access content under separate authorization. Keep restricted files in their approved location.

| Supplier or component | Evidence required before the affected freeze |
| --- | --- |
| JBD JBD4UM480P | Thermal impedance, optical response, driver interface, safe reset and direct display-disable behavior. **[NDA-GATED — VERIFY IN STAGE 1/8]** |
| Dispelix-class waveguide | Coupling efficiency by angle and wavelength, eyebox uniformity, transmission and straylight. **[NDA-GATED — VERIFY IN STAGE 1/8]** |
| OmniVision OX08B40 | Register map, exposure midpoint, HDR and LED flicker mitigation behavior. **[NDA-GATED — VERIFY IN STAGE 1/8]** |
| TI AWR2944 | Chirp timing, usable bandwidth, ambiguity limits, antenna performance and occupied spectrum at each frame rate. |
| Hailo-8L | Supported operators, compiler/runtime versions, concurrent inference and memory limits. |
| Curved LiPo assembly | Exact cell and protection configuration, charging and discharge limits, swelling, enclosure clearance and test records. |

**Exit checks**

- Account for all 45 described entries or document and approve any difference. Separate available, restricted and missing items.
- Classify 100% of safety-critical component claims by evidence quality.
- Give all seven patent families a recorded review disposition, including India.
- Block a dependent design freeze if any critical supplier interface remains uncertain.

### Stage 2 — Physics and digital twin

**Keep** the [optical model](../sim/physics/glare_optics.py), [atmospheric equations](../sim/physics/atmosphere.py), [geometry model](../sim/physics/geometry_ssd.py) and battery calculations. **Split** thermal, optical, vehicle dynamics and radio-frequency (RF) work.

**Gap.** The steady-state thermal model omits transient heating. The report and SRS use different rain-loss coefficients. Nominal radar range resolution alone does not predict the detection of a specific target.

| Experiment or model | Required output |
| --- | --- |
| Worn fixture at 25, 38 and 45 °C | Transient temperatures at the brow, both temples, projector, battery and skin-contact points. Record the passive state and recovery outside the operating envelope. |
| Parked solar soak at 60–75 °C | Storage survival, battery condition, restart inhibition and measured cooldown criteria. |
| 6000 K oncoming LED headlamps and 525 nm display | Ghosts, spectral rainbows, veiling glare and contrast across angles, eye positions and prescription inserts. |
| Heavy rain and wet radome | Reconcile the report's 2.25 dB and the SRS's approximately 3.76 dB at 50 mm/h for a 100 m target. State coefficients, polarization and the 200 m round trip. Measure water-film loss separately. |
| Fog and spray | Record meteorological optical range (MOR), liquid water content, droplet distribution, temperature, target and observed detection performance. |
| Braking, road geometry and imaging | Compute stopping distance, useful warning range and the grazing-angle pixel limit for each supported speed, grade and surface. |
| Vehicle body and radar | Compare predicted range bins with measured accuracy, target separation and multipath for hatchbacks, SUVs and trucks. |

**Exit checks**

- Reproduce each analytical reference vector within its documented tolerance. Resolve or bound every material discrepancy.
- Demonstrate a feasible normal operating point at ≤41.0 °C contact temperature in a 38 °C cabin including uncertainty. Carry physical validation to G1.
- Assign a measured or provisional detection boundary, useful warning boundary and degradation rule to every claimed function.
- Record a redesign or inhibition decision at Stage 2.5 for any unsupported operating condition.

### Stage 3 — Commercial datasets and privacy

**Keep** commercial and research separation, native Indian road labels, controlled weather augmentation and edge redaction. **Split** data governance from dataset qualification.

**Gap.** A directory name cannot enforce research isolation. The [redaction prototype](../pod/dpdp_anonymizer.py) masks supplied regions. An undetected face or plate can remain visible even when the function completes successfully.

**Upgrade.** Run commercial and research jobs with separate credentials, storage, registries and runners. Reject unapproved checkpoints, derived annotations and calibration inputs. Split train, calibration and independent evaluation sets by route, vehicle and capture session. Keep raw imagery in volatile processing paths and recheck authorization before persistence.

| Hazard class | Required evaluation conditions |
| --- | --- |
| Tractor-trolley | Unlit rear, protruding loads and slow movement |
| Cattle and dogs | Stationary, crossing and lying on the road at night |
| Two-wheelers and three-wheelers | Wrong-way travel, single headlamp, sudden cut-in and mixed traffic |
| Speed breakers | Unmarked, worn paint, rain and shadows |
| Temporary barriers | Construction zones, reflective clutter and changes in traffic flow |
| Potholes | Dry, repaired, shadowed and waterlogged surfaces |
| Trucks | Stalled vehicles, missing rear lights and spray plumes |
| Pedestrians | Dark clothing, partial occlusion and emergence from the roadside |

**Exit checks**

- Verify approved lineage for 100% of commercial samples and checkpoints. Require zero shared capture groups between training and independent evaluation.
- Record zero unredacted frames written in the qualification suite. Suppress 100% of attempted writes when consent, redaction validity or detector health fails.
- Evaluate faces and plates separately under blur, occlusion, glare, darkness and partial visibility. The proposed detector recall target is ≥99.9% per type with a prespecified statistical confidence criterion.
- Treat redaction performance as an engineering measure. Obtain independent privacy review before collection or export.

### Stage 4 — Edge AI perception and deployment

**Keep** the approved detectors, Ultra-Fast-Lane-Detection (UFLD), native-frame quality monitoring and ONNX/Hailo deployment. **Parallelize** algorithm work with physical accelerator tests.

**Gap.** The [inference interfaces](../pod/perception_interfaces.py) describe model inputs and outputs. They do not demonstrate a production graph executing within resource limits. A dark, unlit road can produce a low optical score even with an unobstructed lens.

**Upgrade.** Establish the D3 YOLOX baseline first. Compare candidates under identical data splits, preprocessing, INT8 calibration, input sizes, thermal conditions and concurrent workloads. Record all deviations and any CPU operations.

| Candidate | Qualification question |
| --- | --- |
| YOLOX | Does the reference deployment meet difficult-target recall, memory and deadline limits? |
| RT-DETR including the approved R18 candidate | Can the compiler place the required graph without unbudgeted fallback or unacceptable INT8 loss? |
| RF-DETR Nano through Large | Does quantization preserve small and difficult target recall under load? |
| UFLD and approved lane alternatives | When do worn, missing and reflective markings require lane suppression? |
| MobileNetV2/V3 | Can the exact approved implementation and checkpoint support lightweight scene-quality classification? |

Measure capture, preprocessing, accelerator time, postprocessing, memory peaks, power and sustained throughput with object, lane, optical-health and any eligible driver-monitoring workloads active. Combine entropy with exposure, saturation, edges, blur and temporal consistency. Restrict driver monitoring to observable signals. The road-facing camera supplies no direct measurement of eyelid closure or gaze.

**Exit checks**

- Record zero silent transfers to unbudgeted processing paths. Measure the complete concurrent workload against the approved timing and memory allocation.
- Proposed INT8 limits are ≤1 percentage point aggregate mAP loss and ≤2 percentage points safety-critical class recall loss against the approved reference. Absolute G4 limits still apply.
- Test normal darkness, low texture, glare, obstruction and recovery. Require the expected state for every approved boundary case.
- Verify zero prohibited production runtimes and signed lineage for every evaluated release candidate.

### Stage 5 — Radar, clock synchronization and fusion

**Keep** the AWR2944, hardware timestamps, radar-led tracking, uncertainty-aware Kalman fusion and relative orientation. **Split** radar digital signal processing, timing, mount calibration and fusion qualification.

**Gap.** A fixed holdover window in the [PPS model](../pod/time_sync.py) needs an error bound. An external pod can move between vehicles. The original description of both IMUs under the pod conflicted with the head-motion requirement. D6 resolves their physical locations.

**Upgrade.** Characterize the D1 candidate against 20 Hz using the same targets. Freeze axis conventions, lever arms, timestamp origin, uncertainty, bias and calibration transforms. Use independent head and chassis signals from [the dual-IMU model](../pod/dual_imu_decoupler.py). Avoid reliance on magnetic heading inside the vehicle. Qualify vehicle-relative trajectory confidence when vision degrades.

For GNSS loss, let `e0` be initial clock error in milliseconds, `d` the measured worst-case relative drift in parts per million and `t` elapsed seconds. Bound error by `e(t) = e0 + d × t / 1000` milliseconds under the validated drift assumptions. Disable dependent fusion before the bound reaches 1 ms. Test tunnel entry, missed pulses, clock steps, device resets and reacquisition.

**Exit checks**

- Demonstrate <1 ms timing error whenever synchronized fusion is enabled. Record zero timing-dependent decisions outside qualified holdover.
- Achieve absolute range error ≤max(0.5 m, 2% of target distance) from 5 to 150 m in qualified conditions.
- Record zero head-only movements misclassified as chassis departure in the agreed cases. Test chassis-only motion, coordinated turns, vibration, drift and missing samples.
- Record zero valid driving warnings after remounting until alignment passes. Verify wet-film, mud, grille, hood and bumper effects for each supported class.
- Show measured radar emissions within the independently verified mask at each approved profile.

### Stage 6 — Binary protocol and wireless transport

**Keep** the 64-byte little-endian hazard frame, CRC-32, four threat slots, WPA3-protected 5 GHz Wi-Fi 6, BLE 5.4 and USB-C fallback. **Re-order** contract definition to Stage 0.5.

**Gap.** The [packet structure](../protocol/hazard_packet.h) carries a transmission timestamp. Fresh transmission alone cannot establish fresh observations. The [link simulator](../protocol/link_transport.py) assumes delays and a 50 Hz cadence. A continuous stream of full packets at that cadence exceeds the approximate 15 kbps payload objective.

**Upgrade.** Specify observation freshness, session and sequence handling, hazard withdrawal, time synchronization, priority and fallback capability in ICD-07. Preserve a 64-byte application frame. Budget authentication and framing separately. Test disconnects, interference, WPA3-SAE reconnection, channel availability checks, Wi-Fi to BLE to USB-C transitions and fallback rate reductions. A fallback bearer may carry driving alerts only within its tested envelope.

**Exit checks**

- Verify exact 64-byte application frames and 100% C/Python agreement on golden vectors.
- Accept zero malformed, expired, repeated or unauthorized-session messages in the test corpus. A delayed copy on another bearer must never restore a withdrawn hazard.
- Measure <8 ms qualified 5 GHz delivery. Demonstrate zero occupied-band overlap with 5925–6425 MHz for every configuration, including recovery.
- Meter payload, control traffic, framing, retries and security overhead. Resolve the heartbeat and data-rate mismatch before protocol freeze.

### Stage 7 — Zephyr firmware and safety supervision

**Keep** the four-state safety machine, blank-by-default head-up display (HUD), ambient-light control and thermal cutoffs. **Split** safety supervision, display, communications and update recovery.

**Gap.** The existing renderer halves an already clamped luminance command. A 5-nit command can become 2.5 nits. Multiple hazards may share coordinates. A responsive communications task can continue while rendering is frozen.

**Upgrade.** Default the hardware display-enable path to off. Supervise meaningful progress of the safety and rendering paths independently of ordinary software scheduling. Give the watchdog a direct route to inhibit the light source. Validate both temperature readings and ambient-light sensor health. Arbitrate luminance after thermal control. If exact dimming and the illuminated night range conflict, blank the display. Resolve collisions between glyphs by a deterministic priority rule.

| State | Entry condition | Eligible output |
| --- | --- | --- |
| `NOMINAL_FUSION` | Both sensors eligible and data fresh | Only qualified, speed-gated alerts. Keep the HUD blank when no output is eligible. |
| `VISION_DEGRADED` | Optical health fails and radar remains eligible | Qualified radar forward collision warning (FCW) and approved vision-limited indication. Suppress lane, sign and pothole outputs. |
| `RADAR_BLOCKED` | Radar unavailable and vision eligible | Qualified vision-only lane and sign functions. Suppress radar-dependent FCW and numeric ranging. |
| `CRITICAL_FAULT` | Dual loss, stale link, critical local fault or remote critical state | Inhibit the display and driving alerts. Require verified recovery. A hard thermal shutdown remains latched. |

Apply local safety and thermal overrides even if the pod requests nominal operation. At startup, enable no assistance before checks pass. Require fresh authenticated data after link loss. Preserve the current thresholds in the [thermal guard](../glasses/firmware_c/src/thermal_guard.c) and verify the physical cutoffs independently.

| Trigger | Required response |
| --- | --- |
| Predicted approach to the 41.0 °C normal-use ceiling | Reduce power early enough to prevent overshoot. Validate the control margin on a worn fixture. |
| ≥41.5 °C | Reduce display command by 50% and use BLE only. Inhibit incompatible output if BLE or luminance is outside its qualified envelope. |
| ≥42.3 °C | Disable visual output. Allow only eligible audio at <0.20 W. |
| ≥43.0 °C | Latch hard shutdown and leave a clear passive optical path. |
| Lost, stale or implausible temperature data | Enter the prescribed protective state. Exercise stale, open, shorted and disagreeing readings. |

Use signed updates, anti-rollback controls and recoverable A/B images on both devices. Verify compatible versions before enabling assistance. Require corroboration and a cancellable countdown for the crash SOS concept. Exercise potholes, hard braking, dropped glasses, sensor clipping and false triggers in simulation. External SOS transmission stays outside the initial release.

**Exit checks**

- Every defined critical fault reaches measured optical extinction in <15 ms after its trigger. A loss or age over 150 ms is a trigger. A known critical fault does not wait for that timeout.
- Verify zero illuminated strokes in the protected central 5° optical reference region, glyph centres at 6–10° and ≤1° stroke extent. Verify night output of 5–15 nits when illuminated.
- Record zero affirmative “ROAD CLEAR” messages, prohibited warnings or unhandled priority collisions in the state and speed matrix.
- Pass every thermal boundary and recovery test. Reject all unauthorized firmware cases and recover from every defined update interruption.

### Stage 8 — Hardware bring-up and electronics

**Keep** development boards, dark-room optics, Rogers radar PCB work, rigid-flex electronics and representative production integration. **Split** exploratory bring-up at Stage 1.5 from production-representative work at Stage 8.

**Gap.** Waiting for custom boards to learn that an optical engine cannot blank independently or that an accelerator cannot run the workload makes the design vulnerable to avoidable rework.

**Upgrade.** Verify JBD driver timing, waveguide coupling, headlamp ghosts, independent optical disable, camera/radar triggers, simultaneous inference and radio coexistence on evaluation hardware. Measure the power rails during transients and peak workloads. Test the protected 12 V and 24 V inputs under approved reverse-polarity, cold-crank, load-dump and transient profiles. Recheck electromagnetic compatibility (EMC) with the intended antennas, cables, housing and mounting arrangement.

**Exit checks**

- Validate 100% of critical pins, voltage domains, clocks, driver interfaces and trigger paths. Resolve every critical incompatibility before custom board freeze.
- Record measured power, optical extinction and synchronized timing under worst qualified concurrent load.
- Verify safe behavior through every approved power disturbance and loss/recovery case. Close critical optical, RF, thermal and EMC findings before integrated design freeze.

### Stage 9 — Mechanical design, mounting and human fit

**Keep** the AZ91D front brow, insulated TR90 sleeves, titanium spring hinges, removable pod, structural finite element analysis and coupled thermal analysis. **Parallelize** mounting and fit work with the early experiments, physics and calibration.

**Gap.** Magnetic retention alone cannot cover aluminum and fibre-reinforced plastic (FRP). A secure pod may still point in the wrong direction. A 2° yaw error corresponds to approximately 3.49 m lateral displacement at 100 m. This example illustrates sensitivity and sets no acceptance tolerance.

**Upgrade.** Define mounting classes for painted metal, aluminum and FRP across hatchbacks, SUVs and trucks. Qualify keyed repeatability, independent secondary retention, anti-tamper provisions, theft deterrence, vibration fatigue, corrosion, expansion, pressure washing and debris exposure. Revoke prior calibration on removal. Do not assume marked lanes or straight roads are available after reattachment.

Test representative Indian head and bridge dimensions, nose-pad pressure, temple force, slippage, prescription (Rx) insert centring, magnetic seating and reflection ghosts. Compare the structural and thermal models with measured deformation and contact temperatures.

**Exit checks**

- Verify ≤44 g nominal glasses excluding the magnetic Rx insert, specified front-to-rear balance from 50:50 to 45:55 and a pod ≤340 g within the 115 × 68 × 42 mm envelope.
- Verify assembled IP67 after the approved mechanical sequence and zero detachments under the 120 km/h equivalent aerodynamic and combined vibration cases.
- Proposed qualification uses 100 remount cycles per supported class, with zero undetected out-of-tolerance alignments. Establish the angular tolerance from measured path assignment before testing.
- Verify fit, pressure, optical alignment and thermal limits across the approved anthropometric and −12.0 D to +6.0 D Rx matrix. Limit support to demonstrated combinations.

### Stage 10 — Simulation, fault injection and human factors

**Keep** CARLA, replay, Indian mixed-traffic scenarios and human-factors engineering (HFE). **Split** early scenario development (10A) from study preparation (10B). Formal driver qualification occurs at G3.

**Gap.** The prototype creates a synthetic street image and injects a target already marked as in-path. Predicted propagation loss alone cannot establish detection probability or the correctness of the warning.

**Upgrade.** Start simulation alongside Stages 4–7. Compare synthetic scenes with measured scenes and record the gaps. Inject real missed detections, false tracks, identity swaps, occlusion, headlamp glare, spray, reflective barriers, unmarked lanes and road defects. Test cross-effects such as a wet radome during a camera outage. Preregister study hypotheses, paired comparisons, exclusion rules, margins and analysis before the formal trial.

**Exit checks**

- Cover 100% of defined state transitions. Link each critical hazard to nominal, degraded and injected-fault cases.
- Record reproducible scenario inputs, ground truth, software/hardware configuration and actual outputs. Separate simulated response from measured optical response.
- Submit a complete G3 protocol with participant criteria, sample-size rationale, stopping rules, equipment, comparison method and workload/response endpoints. G3 must pass before track progression.

### Stage 11 — Five physical and operational validation gates

**Keep** the five-gate framework. **Re-order** G3 into the formal gate sequence and add independent review at Stage 11.5. G1 and G2 may run in parallel against the same controlled configuration. Both must pass before G3.

**Gap.** Mileage is an exposure measure. A run with few relevant encounters cannot determine how many real hazards were missed. Public-road operation must remain passive throughout shadow validation.

| Gate and candidate facility | Qualification method | Pass criteria for the approved operating envelope |
| --- | --- | --- |
| **G1 — Optical and thermal** · CSIR-CSIO or qualified laboratory | Measure the full optical stack from 380 to 780 nm in 5 nm steps, across the eyebox and Rx matrix. Test glare and photobiological exposure. Conduct 25/38/45 °C soaks and photodiode tests. | VLT ≥85%, haze ≤3.0%, red Q ≥0.80, yellow/green/blue Q ≥0.60, refresh ≥60 Hz, night 5–15 nits, daytime ≤1500 nits, protected geometry, ≤41.0 °C contact at 38 °C, extinction <15 ms and documented IEC 62471 RG0/RG1 classification under tested conditions. |
| **G2 — Environmental, power and RF** · ICAT Manesar or equivalent | Characterize MOR 10–100 m, rain 10–80 mm/h, wet film, mud, IP67, mounting, vibration, thermal cycling, supply disturbances, coexistence and emissions. Confirm the proposed −40 to +85 °C environmental test profile against qualified parts and test configuration. | Retain both mounting safeguards at the 120 km/h equivalent load. Require <1 ms timing error, <8 ms qualified 5 GHz delivery, compliance with the verified RF mask and safe degradation. Exercise >40% optical-score drop with healthy radar and dual loss with extinction <15 ms. |
| **G3 — Human factors** · simulator and optometry laboratory | Initial proposal of ≥40 licensed Indian drivers aged 20–65, with and without Rx, subject to statistical adequacy review. Use paired clear, glare, night and fog conditions. Record sickness and withdrawals. | Mean glance <1.0 s, maximum <1.5 s, mean paired response improvement ≥250 ms. Meet preregistered non-inferiority limits for lane-position variability and NASA-TLX workload at one-sided α = 0.05. Zero critical faults leaving a visible frame. |
| **G4 — Controlled track** · ARAI Pune or equivalent | Use a controlled 80 km/h global vehicle target (GVT) case set, pedestrian, two-wheeler, three-wheeler, cattle and dog targets, defects, lane changes and night glare. | Meet every G4 metric below and review all safety-critical anomalies. |
| **G5 — Passive fleet** · consented Indian fleet | Physically inhibit the HUD and suppress live driving alerts. Log would-be warnings against independent truth. Accumulate ≥10,000 km across the declared operating conditions and vehicle classes. | ≤0.5 adjudicated false urgent alerts per driving hour under the agreed confidence rule. Zero unredacted exports, zero unsupported live warnings, all critical events dispositioned and adequate scenario exposure. Require signed review. |

**G4 quantitative acceptance**

| Endpoint | Requirement |
| --- | --- |
| Defined 80 km/h GVT collision scenarios | Zero missed required warnings in the approved cases |
| Clear-condition vehicles | Recall ≥98%, precision ≥95%, mAP50 ≥0.90 |
| Fog and night vehicles | Recall ≥95% within qualified conditions |
| Vulnerable road users (VRUs) and cattle | Recall ≥90% within 60 m, reported separately |
| Dry or light-wet potholes at ≤40 km/h | F1 ≥0.82 and precision ≥0.85 |
| Fused range from 5 to 150 m | Absolute error ≤max(0.5 m, 2% of distance) |
| First qualifying capture to visible alert | ≤120 ms, with ≤80 ms tracked as the performance target |
| Critical fault injections | 100% meet <15 ms measured extinction |
| Future world-locked arrow, if qualified separately | Head-to-HUD alignment error ≤1.5°. The first configuration remains screen-fixed. |

**Fleet evidence.** Preregister the false-alert definition, denominator, minimum independent hazard encounters, confidence method and coverage for each operating condition. Record driving hours, distance, valid exposures, missed and late warnings, unavailable assistance, false alarms and privacy failures. Break results down by speed, weather, visibility, target and mount class. Declare underexposed cases INCONCLUSIVE. A passive fleet run cannot establish driver reaction benefit. Use G3 for that question.

**Exit checks.** Require a signed evidence package for each gate. A failure blocks progression until the corrective action and affected regression cases pass. Stage 11.5 reviews residual risk, severity 9/10 items, open uncertainties and the precise configuration permitted for release.

### Stage 12 — Certification, production and fleet deployment

**Keep** final approvals, manufacturing qualification, calibration jigs, signed updates and controlled deployment. **Re-order** applicability review to Stage 1.25 and production test design to Stage 8.

**Gap.** Product classification, component rights, battery construction, antenna placement and update recovery affect design choices well before manufacturing.

| End-of-line station | Required verification |
| --- | --- |
| EOL-1 | Electrical safety, current draw, thermal supervision, protection and device identity |
| EOL-2 | Waveguide alignment, brightness, transmission and physical display-disable response |
| EOL-3 | Radar-camera calibration, radio profile, mounting alignment and lock verification |
| EOL-4 | Signed firmware identity, compatible pairing, update recovery and integrated functional test |

**Exit checks**

- Verify documentation for 100% of applicable approvals and their exact product configurations.
- Link 100% of shipped units to signed station results, serial number, hardware revision, calibration, firmware and component lots.
- Close all critical manufacturing deviations. Pass every approved interrupted-update and recovery case on both devices.
- Allow controlled activation only after independent safety review, applicable approvals and explicit deployment authorization. Record monitoring, rollback and suspension conditions for the qualified fleet.

## 3. Dependencies, interface contracts and early experiments

### 3.1 Order of work

The critical path runs through initial feasibility, integrated hardware-in-the-loop (HIL) qualification, the representative hardware freeze, formal gates and independent safety review. Early development kits support HIL before custom boards. Repeat the affected tests on production-representative hardware before Stage 9.5. The roadmap in Section 5 lists each added stage and its output.

```mermaid
flowchart TD
    B["0 and 0.25 — Governance and reconciliation"]
    I["0.5 — Interface and timing contracts"]
    S["0.75 — Safety and cybersecurity concept"]
    R["1 and 1.25 — Research, patents and regulation"]
    E["1.5 — Early hardware experiments"]
    P["2 — Physics models"]
    F{"2.5 — Feasibility accepted?"}
    X["Redesign or inhibit the affected function and reassess"]

    B --> I
    B --> S
    B --> R
    I --> P
    I --> E
    S --> E
    R --> E
    E --> F
    P --> F
    F -->|Hold| X
    F -->|Pass| C["3 and 3.5 — Data and commercial rights"]
    F -->|Pass| A["5 and 5.5 — Radar and mount calibration"]
    F -->|Pass| L["6 and 6.5 — Protocol and transport"]
    F -->|Pass| W["7 — Wearable firmware"]
    F -->|Pass| M["9 — Mechanical engineering"]
    F -->|Pass| T["10A — Simulation and fault library"]
    C --> N["4 and 4.5 — Concurrent INT8 deployment"]
    N --> H["7.5 — Integrated HIL on evaluation hardware"]
    A --> H
    L --> H
    W --> H
    T --> H
    H --> V["8 and 8.5 — Electronics and pre-compliance"]
    M --> V
    V --> Q["9.5 — Integrated qualification and freeze"]
    T --> U["10B — Human factors protocol"]
    Q --> G1["G1 — Optical and thermal"]
    Q --> G2["G2 — Environmental and RF"]
    G1 --> G3["G3 — Human factors"]
    G2 --> G3
    U --> G3
    G3 --> G4["G4 — Closed track"]
    G4 --> G5["G5 — Passive fleet"]
    G5 --> J["11.5 — Independent safety review"]
    R --> Z["12 — Certification and production qualification"]
    Q --> Z
    J --> Y["12.5 — Controlled release decision"]
    Z --> Y
```

A hold ends the current review. Reopen the affected inputs and run a new review after corrective action. No failed experiment grants an automatic exception to a locked requirement.

### 3.2 Twelve interface control documents

Each interface control document (ICD) identifies the producer, consumer, units, clock, validity, failure behavior, version, compatibility rules and executable examples. Freeze the contract before independent implementations diverge. Change it through reviewed revisions with matching golden vectors.

| ID | Interface | Contract and required failure case |
| --- | --- | --- |
| ICD-01 | HDR camera → perception | Exposure midpoint, HDR mode, pixel format, distortion, frame identity and dropped or duplicated frames |
| ICD-02 | Radar → tracker | Range, angle, Doppler sign, coordinate system, covariance, validity and ambiguous or blocked detections |
| ICD-03 | GNSS → clock service | Pulse-per-second (PPS) capture, monotonic mapping, uncertainty, holdover, discontinuities and reacquisition |
| ICD-04 | Glasses and pod IMUs → relative pose estimator | One 200 Hz sensor per device, axes, lever arms, timestamp alignment, bias, drift and loss of either stream |
| ICD-05 | Perception → fusion | Ontology version, confidence calibration, observation age, uncertainty and low-quality input |
| ICD-06 | Fusion → safety supervisor | Path assignment, time to collision (TTC), degradation, priority, invalid speed and conflicting tracks |
| ICD-07 | Pod → glasses | 64-byte frame, version, byte order, observation age, sequence, authenticated session, withdrawal, transport change and recovery |
| ICD-08 | Safety supervisor → HUD | State eligibility, independent display-enable control, progress monitoring, reset state, blanking deadline and optical measurement |
| ICD-09 | Thermal supervisor → power controller | Sensor validity, hysteresis, preventive derating, emergency thresholds, latched shutdown and recovery |
| ICD-10 | Update service → both devices | Signed image, hardware compatibility, safe A/B selection, anti-rollback checks and interrupted-update recovery |
| ICD-11 | Logger → commercial registry | Redaction state, approved processing purpose, consent validity, retention, deletion and sample lineage |
| ICD-12 | Mount → calibration controller | Mount identity, attachment event, boresight residual, calibration confidence, invalidation and requalification |

### 3.3 Proposed alert latency budget

Measure from the earliest relevant sensor capture, including the first of the confirming observations, to photodiode detection of the warning. Record the exposure midpoint or chirp timing convention. Keep track confirmation visible in the measurements. A clock reset at the final confirming sample would hide most of the new-track delay.

| Segment | Proposed allocation |
| --- | ---: |
| Additional independent observations for confirmation | 55 ms |
| Final observation processing and concurrent inference | 27 ms |
| Fusion and safety arbitration | 5 ms |
| Packet generation and dispatch | 2 ms |
| Qualified wireless delivery | <8 ms |
| Receiver verification | 3 ms |
| Rendering and optical response | 18 ms |
| Engineering margin | 2 ms |
| **Total ceiling** | **120 ms** |

The 40 Hz candidate nominally uses 50 ms of the 55 ms confirmation allowance. Evaluate jitter and missed observations explicitly. Do not double-count overlapping work. Report maximum and quantiles by new track, established track, degraded mode, bearer and operating condition. Keep the ≤80 ms objective visible even when the 120 ms limit passes.

### 3.4 Packet and timing reconciliation

The current [C packet](../protocol/hazard_packet.h) and [Python packet](../protocol/hazard_packet.py) define a useful version 1 reference. Preserve interoperability or introduce a reviewed version change before altering field semantics.

| Byte range, inclusive | Existing field | Required contract review |
| --- | --- | --- |
| 0–3 | RVAI magic | Reject invalid frame identity. |
| 4–7 | Version, state, weather flags, threat count | Validate supported versions, flag masks, state and count of 0–4. |
| 8–11 | Little-endian sequence | Define wrap, duplicate handling, session restart and ordering across bearers. |
| 12–19 | Little-endian transmission time in microseconds | Specify how the receiver also validates original observation age and clock uncertainty. |
| 20–59 | Four 10-byte threat slots | Define kind, confidence, signed azimuth, distance, closing speed and TTC units. Zero unused slots and arbitrate excess hazards deterministically. |
| 60–63 | CRC-32 over bytes 0–59 | Check corruption separately from transport authentication and authenticated session state. |

**Observation age.** Never refresh old perception evidence simply by retransmitting it. Define source expiry for each active hazard and verify that a withdrawn hazard cannot reappear from a delayed packet on another bearer.

**Loss of communication.** Track valid receipt time with a local monotonic clock. At loss or data age over 150 ms, trigger binary blanking. Require optical extinction <15 ms from that trigger. Exercise the exact boundary, a stalled scheduler, a frozen frame, repeated packets and independent critical faults.

**Payload budget.** At 64 bytes per application frame, the payload rate is `64 × 8 × frames per second` before link overhead.

| Full frames per second | Payload rate |
| ---: | ---: |
| 20 | 10.24 kbps |
| 30 | 15.36 kbps |
| 50 | 25.60 kbps |

Reconcile the current 50 Hz heartbeat with the approximate 15 kbps hazard payload target in ICD-07. Define control heartbeat, event dispatch, any motion data exchange and fallback capacity separately. Do not infer packet frequency from radar sample rate. A smaller control heartbeat is a design option to evaluate. No revised cadence is approved by these calculations.

### 3.5 Early experiments and stop conditions

| Experiment | Evidence needed to proceed | If the experiment fails |
| --- | --- | --- |
| Waveguide under oncoming headlamps | Optical measurements and visible-artifact results across the qualified eyebox and Rx combinations | Rework the stack or restrict unsupported combinations. |
| Worn thermal fixture | Contact ≤41 °C at 38 °C including uncertainty | Revise the power allocation or thermal path. |
| Hailo concurrent workload | Compiled graph, measured accuracy, latency, memory and power | Evaluate the next approved model or change scheduling. |
| Radar profile and mounting | Measured trajectory, range, Doppler, timing and spectrum by mounting class | Rework the profile or restrict the affected mount. |
| Independent blanking | Photodiode evidence of <15 ms extinction with a stalled processor | Redesign display inhibition. |
| Radio interference | Qualified delivery and controlled degradation through loss and recovery | Revise channel and fallback policy. |
| Vehicle supply | Safe operation or safe inhibition through the approved disturbances | Redesign input protection. |

### 3.6 HIL qualification at Stage 7.5

Replay timestamped camera, radar, IMU, speed and link inputs through the real safety controller and display path. Compare state, accepted hazards, chime, light output, radio mode and power-enable signals against the approved test oracle. A GPIO marker identifies the trigger and the photodiode identifies optical extinction.

| Injection | Required observation |
| --- | --- |
| Firmware stall, frozen renderer or stuck frame with a working radio | Independent path disables light within the fault deadline. |
| Loss or delay on all bearers, sequence wrap, clock step or late duplicate | No expired alert survives or returns. Restore eligibility only after verified recovery. |
| Camera glare with working radar, blocked radar with healthy vision, then dual loss | Follow the four-state eligibility table. Dual loss ends in critical blanking. |
| Loss of PPS in a tunnel or stale IMU data | Inhibit dependent fusion or head features before their error bounds are exceeded. |
| Hot temple, stalled sensor, failed ambient-light readings or brownout | Preserve thermal and optical bounds or inhibit output. |
| Remount with wrong alignment or insufficient evidence | Keep driving assistance disabled and indicate the need for repositioning or requalification. |
| Interrupted device update or incompatible device pair | Recover to an approved compatible configuration or keep assistance disabled. |

## 4. Commercial licensing, regulation and patents

### 4.1 Commercial boundary

Preserve IP-001 through IP-006 as project policy. The license labels in the approved inputs identify review candidates. The release record must establish the exact rights for code, weights, data, generated artifacts, SDKs and distribution. A family name alone is insufficient.

| Original rule | Restricted input or path | Project restriction |
| --- | --- | --- |
| IP-001 | Ultralytics YOLO | Exclude from commercial code and training. |
| IP-002 | NVlabs SegFormer | Exclude from commercial code and training. |
| IP-003 | Depth-Anything-V2 Base, Large and Giant | Exclude all three. Only the approved Small variant is eligible for relative cues. |
| IP-004 | RF-DETR XL and 2XL | Exclude both. Check exact variant before import or build. |
| IP-005 | NVIDIA TensorRT | Exclude from shipping production pod paths, including indirect runtime dependencies. |
| IP-006 | IDD, INDUS-AD, BDD100K, ACDC, SeeingThroughFog, nuScenes, Oxford RobotCar and RoadscapesQA | Restrict to the air-gapped `datasets/rnd_sandbox/` research environment. Exclude its data and unapproved derivatives from commercial jobs. |

| Candidate group | Approved planning scope and evidence required |
| --- | --- |
| Object detection | YOLOX baseline, RT-DETR including `PekingU/rtdetr_v2_r18vd`, and RF-DETR Nano through Large. Verify the stated Apache-2.0 terms and checkpoint rights separately. |
| Lane and relative depth | UFLD and LaneATT (MIT candidates), LaneDet and Depth-Anything-V2-Small (Apache-2.0 candidates). Keep relative depth out of metric FCW ranging. |
| Quality classification | MobileNetV2/V3. Reconcile BSD-3 in the original brief with Apache-2.0 in the [candidate configuration](../config/approved_commercial_stack.yaml) for the precise implementation and weights. |
| Runtime and SDKs | OpenCV, ONNX Runtime, HailoRT, Google LiteRT, MediaPipe, OpenXR and TI mmWave SDK. Record exact versions, linked dependencies and redistribution terms. |
| N-RDD2024 | IP-011 quarantine. Relabeling does not clear the underlying RDD2022 photographs. |
| Proprietary Indian fleet data | Preferred long-term source after approved collection, privacy controls and rights verification. |
| RDD2022 | Treat as a CC BY-SA 4.0 review candidate. D4 excludes it from initial commercial training and weight promotion pending written review of the intended use and distribution. |
| Derived labels and exported models | Verify ancestry for annotations, synthetic inputs, calibration data, checkpoints, ONNX exports and Hailo executable files (HEF). |

### 4.2 Firewall upgrades

The existing [commercial checker](../scripts/check_license_firewall.py) screens restricted terms, selected manifests, binary artifacts and symlinks. Its review-required handling can accept a nonempty license string without matching an independently verified rights record. The current [tests](../tests/test_license_firewall.py) also need cases independent of the checker's own restricted-term list.

Apply the following proposed controls to the checker and release pipeline. Scan transitive Python packages, C/C++ link inputs, CMake dependencies, Zephyr modules, generated code and the final packaged image. Compare the software bill of materials (SBOM) with a reviewed inventory. Use positive and negative fixtures to verify each rule.

| Rule | Control | Release-blocking condition |
| --- | --- | --- |
| IP-007 | Transitive SBOM inventory | Any direct or indirect dependency remains unclassified. |
| IP-008 | Copyleft review | GPL, AGPL, LGPL or other distribution and linking obligations remain unresolved for the actual build. |
| IP-009 | Artifact identity | An expected model digest is absent or differs from the reviewed artifact. |
| IP-010 | Training lineage | Dataset, preprocessing, calibration or checkpoint ancestry is missing. |
| IP-011 | RDD2022 and N-RDD2024 isolation | A commercial input or promoted weight includes either ancestry without written clearance. |
| IP-012 | Research isolation | A commercial runner can read restricted research storage or credentials. |
| IP-013 | Model variant enforcement | A model variant is prohibited, ambiguous or absent from the reviewed list. |
| IP-014 | Vendor SDK approval | Deployment or redistribution rights are missing. |
| IP-015 | Generated dependency review | A generated, vendored or dynamically loaded component is undocumented. |
| IP-016 | Exact data version | The license evidence does not match the dataset release. |
| IP-017 | Reproducible commercial build | The environment, locked dependencies or build inputs differ from the approved record. |
| IP-018 | Policy integrity | A policy, allowlist, exception or scanner change lacks independent review. |

Each commercial manifest must identify the artifact, release, source, digest, license evidence, reviewed purpose, parent artifacts, environment, training run, approver and disposition. Digests identify the material checked. Establish training history through controlled inputs, access records and a signed chain from data to deployment.

### 4.3 Separate RF, privacy and security checks

| Control | Condition for a pass |
| --- | --- |
| RF-001 | Production configuration matches a verified India-specific channel allowlist. |
| RF-002 | No configured occupied bandwidth overlaps 5925–6425 MHz, including recovery and updates. |
| RF-003 | The initial profile uses verified non-DFS channels. Additional channels require explicit qualification of interruption behavior and regulatory conditions. |
| RF-004 | Antenna, conducted power settings, radio firmware and country configuration match the reviewed assembly. |
| RF-005 | Calibrated measurements support the installed radar spectrum and emission limits. |
| DP-001 | The logger verifies the approved purpose and authorization before collection and persistence. |
| DP-002 | Redaction passes before any persistent imagery leaves the volatile processing path. |
| DP-003 | Failure or uncertainty disables logging. |
| DP-004 | Retention, access, withdrawal and deletion behavior match the approved policy. |
| DP-005 | Raw cabin audio and unauthorized biometric records remain excluded. |
| SEC-001 | Devices accept only approved signed firmware and model packages. |
| SEC-002 | Authenticated recovery preserves approved production settings and compatible versions. |
| SEC-003 | All security findings classified as release blockers have a verified disposition. |

**Release rule.** Licensing, RF, privacy, cybersecurity and safety checks must all pass. Missing mandatory evidence blocks release. A policy test cannot substitute for laboratory measurements or an applicable approval.

### 4.4 Indian regulatory and standards review

The references below come from the supplied material and the [India regulatory track](REGULATORY_INDIA.md). They are inputs to an applicability review. Verify the authoritative text, amendment, effective date, product category and testing conditions before relying on any legal conclusion. Record the authority, reviewer, test method, sample, firmware, applicant and approval identifier.

| Domain | Candidate authority or standard | Required verification | Stage |
| --- | --- | --- | --- |
| 77–81 GHz radar | DoT/WPC G.S.R. 468(E) | Verify the cited 11 June 2026 date, scope, installed emission mask, measurement conditions and equipment approval route. | 1.25, 8.5 |
| 5 GHz wireless | G.S.R. 1048(E) | Verify sub-bands, channel widths, vehicle use, conducted power, antenna gain, DFS and transmit-power-control obligations. | 1.25, 6.5 |
| Lower 6 GHz | G.S.R. 47(E) | Confirm legal scope separately. The unconditional project exclusion remains in force. | 6 |
| Multi-radio assembly | WPC ETA and applicable approval route | Test co-located radar, Wi-Fi, BLE and representative antenna configurations. | 8.5, 12 |
| Wearable electronics | BIS CRS, IS 13252 and applicable IS/IEC 62368-1 designation | Confirm current category, transition rules, control unit, modules and charger classification. | 1.25 |
| Rechargeable battery | IS 16046 Part 2 | Match the exact cell, curved pack, protection, enclosure and charger to the required evidence. | 8, 12 |
| Battery transport | UN 38.3 | Check the actual shipping configuration, qualification and documents. | 12 |
| Vehicle supply | ISO 7637-2 and ISO 16750-2 | Confirm the proper editions and test basis for load dump, reported 5a/5b profiles, cold crank, polarity reversal and other transients on 12/24 V platforms. | 8.5 |
| Automotive EMC | AIS-004, CISPR 25 and applicable ISO 11452 methods | Determine aftermarket scope, emissions and immunity methods for the installed pod. | 8.5, G2 |
| Installation and sightline | CMVR, including Rule 100 applicability | Confirm permitted attachment, visibility, external projections and vehicle-specific restrictions independently of eyewear transmission. | 1.25, 5.5 |
| Optical transmission | ISO 12312-1 | Verify scope, applicable edition, night-use and signal recognition provisions. Measure the full assembly. | G1 |
| Photobiological exposure | IEC 62471 | Obtain qualified laboratory classification under the actual viewing geometry, radiance and exposure conditions. | G1 |
| Environmental sealing | IEC 60529 | Document assembled pod IP67 qualification. | G2 |
| Functional safety | ISO 26262 | Establish applicability, item definition, hardware/software hazards, safety concept and independence evidence. | 0.75 onward |
| Safety of the intended functionality (SOTIF) | ISO 21448 | Map performance limits, foreseeable misuse, triggering conditions and residual uncertainty. | 0.75 onward |
| Cybersecurity | ISO/SAE 21434 | Record threat analysis, security requirements, maintenance and recovery evidence. | 0.75 onward |
| AI safety | ISO/PAS 8800 | Assess scope, data assurance and model evidence. | 4 onward |
| Driver monitoring and lane warning | AIS-184 and AIS-188 | Confirm vehicle classes, retrofit applicability and intended product claims. | 1.25 |
| Crash SOS | AIS-140 and applicable telecom requirements | Distinguish local, phone-relayed and cellular variants before approving any external call path. | 1.25 |
| Privacy | India DPDP Act and applicable rules | Verify processing basis, notice, data rights, retention, breach response and responsibilities before fleet collection. | 3, G5 |

The supplied radar screening limits are ≤50 dBm average EIRP, ≤55 dBm peak EIRP, ≤4 GHz emission bandwidth and ≤−30 dBm/MHz unwanted emissions. Treat them as provisional inputs pending primary verification. A nominal 77–81 GHz sweep uses the entire stated band. Measure occupied spectrum, tolerance, drift and margin before approving a profile. Check the [radar configuration](../pod/radar_fmcw.py) against measured evidence.

For Wi-Fi, exercise interference, dynamic frequency selection (DFS), channel availability checks, disconnection, reconnect and fallback. Do not assume that the entire 5.15–5.875 GHz design range is available under a single operating rule. Keep the Lower 6 GHz exclusion at configuration, firmware and release levels.

### 4.5 Patent freedom-to-operate register

| Target | Review area | Evidence for disposition |
| --- | --- | --- |
| Inoptec WO2015181340A1 | Electronic spectacle and glare-control claims | Chart the retained clear optical functions against live family claims. |
| Valeo US9915831B2 | Adaptive optical filtering | Document the clear waveguide implementation and its correspondence to claim elements. |
| Bosch US11932088B2 | Virtual visor and stabilization | Review spatial processing, display geometry and stabilization claims. |
| Samsung US11767024B2 | Driving AR degradation and graphics | Compare binary blanking with claim elements, including latency-triggered transformations. |
| Toyota US9922236B2 | Wearable environmental awareness | Independently check reported expiry, related applications and territorial status. |
| Wipro US10262211B2 | Glare mitigation | Review retained functions and Indian family members. |
| DigiLens US10690916B2 | Waveguide display | Obtain supplier rights, scope of supply, restrictions and applicable indemnity evidence. |

Stage 1 requires an [Indian Patent Office search](https://iprsearch.ipindia.gov.in/), national-phase and family records, current status, independent-claim charts, affected features and a counsel disposition by territory. Record unresolved claims and the decision they block. Neither binary blanking nor supplier procurement alone establishes patent clearance.

## 5. Consolidated execution roadmap

### 5.1 Changes from Gemini v1.0

The change tags identify the main difference from the original sequence. A row identifies a planned output. Section 2 defines the evidence required for acceptance and Section 3 gives the dependency order.

| Stage | Change | Scope | Exit artifact |
| --- | --- | --- | --- |
| 0 | [MODIFIED] | Preserve the repository and establish controlled governance. | Approved repository baseline |
| 0.25 | [ADDED] | Reconcile the existing prototype, v1.0 assumptions and D1–D6. | Discrepancy register and RTM |
| 0.5 | [ADDED] | Freeze interfaces, timing definitions and compatibility policy. | Twelve versioned ICDs |
| 0.75 | [ADDED] | Establish functional safety, SOTIF and cybersecurity concepts. | Hazard and threat register |
| 1 | [MODIFIED] | Verify research, supplier claims and patent families. | Evidence register and claim charts |
| 1.25 | [ADDED] | Determine Indian regulatory applicability by variant. | Reviewed regulatory matrix |
| 1.5 | [RE-ORDERED] | Bring forward optical, thermal, radar, power and accelerator experiments. | Feasibility measurements |
| 2 | [MODIFIED] | Extend physics models with uncertainty and operating boundaries. | Numerical regression and model comparison report |
| 2.5 | [ADDED] | Decide pass, redesign or inhibition per subsystem. | Signed feasibility review |
| 3 | [MODIFIED] | Establish commercial isolation, privacy and the hazard ontology. | Controlled data environment |
| 3.5 | [ADDED] | Verify dataset splits, exact rights and lineage. | Approved commercial dataset release |
| 4 | [PARALLELIZED] | Establish YOLOX and compare RT-DETR and RF-DETR using frozen contracts. | Candidate model reports |
| 4.5 | [ADDED] | Measure concurrent INT8 execution on Hailo-8L. | Accelerator qualification |
| 5 | [PARALLELIZED] | Qualify radar, D6 synchronization, pose and fusion. | Radar and fusion evidence |
| 5.5 | [ADDED] | Verify attachment, supported mount classes and boresight after remount. | Calibration and retention evidence |
| 6 | [RE-ORDERED] | Implement the early packet and transport contracts. | Cross-language wire evidence |
| 6.5 | [ADDED] | Exercise radio interruption, freshness, session recovery and bearer transitions. | Transport resilience report |
| 7 | [MODIFIED] | Integrate Zephyr, optical arbitration, watchdog and thermal controls. | Firmware qualification |
| 7.5 | [ADDED] | Replay faults on evaluation hardware and measure physical blanking. | HIL qualification |
| 8 | [MODIFIED] | Engineer representative RF and wearable electronics and production test points. | Electronics validation |
| 8.5 | [ADDED] | Run electrical, environmental and EMC pre-compliance. | Pre-compliance report |
| 9 | [PARALLELIZED] | Develop fit, thermal paths, enclosure, keyed mount and secondary retention. | Mechanical validation |
| 9.5 | [ADDED] | Repeat affected integration tests on representative assemblies and freeze the configuration. | Controlled hardware and firmware baseline |
| 10A | [RE-ORDERED] | Build the scenario and fault library alongside software. | Scenario coverage report |
| 10B | [MODIFIED] | Prepare independent human-factors evaluation. | Preregistered study protocol |
| 11-G1 | [MODIFIED] | Qualify optical and thermal performance. | Gate 1 evidence and approval |
| 11-G2 | [MODIFIED] | Qualify weather, supply, mounting, RF and EMC. | Gate 2 evidence and approval |
| 11-G3 | [RE-ORDERED] | Conduct the controlled simulator and driver study. | Gate 3 evidence and approval |
| 11-G4 | [MODIFIED] | Conduct closed-track qualification. | Gate 4 evidence and approval |
| 11-G5 | [MODIFIED] | Adjudicate passive fleet data and scenario coverage. | Gate 5 evidence and approval |
| 11.5 | [ADDED] | Independently assess residual risk and unresolved limits. | Signed safety case |
| 12 | [MODIFIED] | Complete certification, production controls and update qualification. | Production release package |
| 12.5 | [ADDED] | Decide controlled fleet activation, monitoring and suspension. | Separate deployment authorization |

### 5.2 Architecture C requirements

The identifiers below correspond to the [project SRS](SRS_ARCHITECTURE_C.md). Component specifications are design inputs from the approved brief and remain subject to supplier and hardware verification.

| Requirement | Planning baseline |
| --- | --- |
| C-01 · Eyewear | ≤44 g excluding the magnetic −12.0 D to +6.0 D Rx insert. AZ91D Mg-Al brow, TR90 insulated rear sleeves and titanium spring hinges. Front-to-rear balance from 50:50 to 45:55. Target 0.50–0.65 W active with 200–230 mAh / 0.85 Wh LiPo, subject to C-03. |
| C-02 · Optics | Monochrome-green 525 nm JBD 0.13-inch Hummingbird JBD4UM480P, 640 × 480 VGA, 0.15 cc and 30–90 mW design inputs. Approximately 0.7 mm Dispelix-class diffractive waveguide and 30° field of view. Assembled visible light transmission (VLT) ≥85%, haze ≤3.0%, red Q ≥0.80 and yellow/green/blue Q ≥0.60. The cited 75% reference floor never relaxes the 85% project criterion. |
| C-03 · Thermal | Maximum skin-contact temperature ≤41.0 °C at 38 °C cabin ambient including measurement uncertainty. Preventive control precedes emergency cutoffs. |
| C-04 · Pod | Tool-free exterior housing, ≤340 g, 115 × 68 × 42 mm target envelope, IP67, keyed mount and independent retention qualified at 120 km/h equivalent load. |
| C-05 · Supply | 12 V and 24 V vehicle platforms with 9–32 V design range. Verify fused input, reverse polarity, cold crank, load dump and transient immunity separately. |
| C-06 · Alert timing | ≤120 ms including confirmation from sensor capture through optical response. Target ≤80 ms. Display refresh ≥60 Hz. |
| C-07 · Communications and timing | WPA3-protected 5 GHz Wi-Fi 6, 64-byte hazard application frames, approximately 15 kbps payload target, qualified delivery <8 ms, BLE 5.4 and USB-C fallback. Require <1 ms synchronization for dependent fusion. |
| C-08 · Fault response | Binary optical extinction <15 ms from loss or age over 150 ms, or from a qualifying critical fault. D2 hardware inhibition operates independently of the scheduler. |
| C-09 · Driver display | Blank by default. Green glyphs centred at 6–10° with ≤1° stroke extent, no graphics inside the central 5° reference region. Vishay VEML7700 ambient-light sensing, night 5–15 nits when illuminated and IEC 62471 RG0/RG1 qualification target. |
| C-10 · Thermal protection | Dual TI TMP112 supervision. At 41.5 °C dim 50% and use BLE only, at 42.3 °C use audio only below 0.20 W, at 43.0 °C latch shutdown. |
| C-11 · Trajectory FCW | Retain the three independent matched closing frames and qualified in-path track. Validate the prototype probability criterion P(TTC < 4 s) >0.90 and imminent threshold of ≤2 s against actual warning envelopes. |
| C-12 · Speed gates | Lane departure warning (LDW) off below 45 km/h. Non-imminent FCW off below 20 km/h. Visual pothole warnings off above 45 km/h and during heavy rain or standing water. GPS advisory only when valid. |
| C-13 · Shadow privacy | Approved consented, redacted road-facing imagery only. No raw cabin audio. Inhibit live warnings on public-road shadow runs. |
| C-14 · RF | TI AWR2944, 77–81 GHz FMCW, 4 TX / 4 RX, Rogers RF PCB and ASA radome. A 4 GHz nominal sweep gives approximately 3.75 cm theoretical range resolution. Verify usable bandwidth and actual emissions. Block 5925–6425 MHz in all product configurations. |

| Subsystem | Selected baseline and qualification boundary |
| --- | --- |
| Road camera | OmniVision OX08B40 with the specified 140 dB HDR and LED flicker mitigation targets. Sony IMX585 on Arducam B0498 is an MVP evaluation option. Verify actual exposure behavior for each sensor. |
| Production compute | NXP i.MX 8M Plus with quad Cortex-A53 application processing, Cortex-M7 supervisory role and Hailo-8L accelerator. Treat 13 TOPS and 1.5 W typical as component inputs. Measure the integrated workload. |
| Evaluation compute | Raspberry Pi CM5 with Hailo-8L or Jetson Orin Nano Super for approved experiments. Preserve IP-005 for every shipping path. |
| Motion and GNSS | Two TDK ICM-42688-P units at 200 Hz, one per D6 location. Verify the cited ±5 mdps/°C temperature coefficient. u-blox MAX-M10S at 10 Hz with 1 PPS and a cited 0.05 m/s speed specification. Measure timing and speed confidence independently. |

**Permanent exclusions.** Standalone all-in-one Architecture A glasses, video see-through displays, birdbath combiners, yellow night lenses, spectacle-plane night spatial light modulator shutters, generative fog or rain HUD video, lane-keeping or CAN steering actuation, and Lower 6 GHz vehicular Wi-Fi remain outside scope. Never issue an affirmative road-clear message.

### 5.3 Initial operating envelope

The first qualification configuration uses radar-led FCW and a screen-fixed peripheral HUD. The operating design domain (ODD) lists the specific vehicles, mounts, speeds, environments and user configurations for which evidence exists. Extend it only after relevant gates pass. See the [feature matrix](FEATURE_MATRIX_25.csv) for the wider feature inventory.

| Capability | First qualification scope | Condition for expansion |
| --- | --- | --- |
| Forward collision warning | Valid in-path vehicle tracks with qualified radar and calibration | Additional target classes pass independent validation. |
| Fog and rain | Radar-supported warnings within measured detection and health limits | Chamber and track evidence supports the added condition. |
| Lane departure | Visible marked lanes at ≥45 km/h with valid motion and vision inputs | Additional road types receive separate qualification. |
| Potholes | Dry and light-wet evaluation at ≤40 km/h | Validate the 40–45 km/h gap before enabling it. Above 45 km/h retain visual suppression and eligible map advice only. |
| VRUs and cattle | Passive evaluation and controlled-track qualification | Demonstrate class-specific performance and useful warning range. |
| Driver monitoring | Relative head-motion research only | Demonstrate observability and human-factors validity for each claim. Head orientation alone does not establish gaze. |
| World-locked graphics | Disabled initially | Separate alignment, drift and visual safety evidence. For a future qualified mode, fall back to fixed graphics on invalid pose, IMU drift >2° or the documented 120–150 ms link degradation condition. Keep the alert deadline in force. |
| Crash SOS | Local controlled simulation only | Independently qualify crash classification, consent, cancellation and the communications route. |
| Public roads | Passive shadow mode with optical output physically disabled | Separate signed decision after all relevant gates and release reviews. |

### 5.4 Work ownership and review

| Workstream | Responsible work | Independent reviewer |
| --- | --- | --- |
| Systems engineering | Requirements, ICDs, RTM and dependencies | Safety assessor |
| Physics | Optical, RF, thermal and braking models | Relevant domain engineer |
| Perception | Approved data, model comparison and deployment | Licensing and validation reviewers |
| Radar and fusion | DSP, clocks, tracking, calibration and relative pose | Sensor-fusion reviewer |
| Protocol | Frame layout, transport and failover | Cybersecurity reviewer |
| Firmware | State machine, power, watchdog and updates | Independent embedded safety reviewer |
| Mechanical | Fit, mounting, retention and thermal paths | Physical validation reviewer |
| Verification | Simulation, HIL, laboratory and fleet evidence | Independent release authority |

Each future human or agent task identifies its owner, input requirements, allowed files, dependencies, acceptance tests and expected evidence. Keep each pull request independently verifiable. Pair interface changes with ICD revisions and compatibility vectors. Pair safety changes with hazard analysis and model changes with provenance and independent evaluation. No author approves their own safety-critical change.

Retain Python and C checks, license screening and cross-language packet tests. Add hardware mocks for the sensors, radio, clock, display and power supervisor. Keep mocked CI, measured HIL and accredited laboratory results distinct. Refer to the [contribution guide](../CONTRIBUTING.md) and [existing CI workflow](../.github/workflows/ci.yml).

### 5.5 Machine-verifiable definition of done

Each mandatory result needs a structured evidence record. A stage passes only when all required records for that stage pass, all release blockers are closed and the responsible reviewer signs the disposition.

| Record fields | Meaning |
| --- | --- |
| `requirement_id`, `hazard_id`, `test_case_id` | Trace the controlled requirement to the hazard and repeatable verification procedure. |
| `hardware_revision`, `software_revision` | Identify the tested assembly, firmware and application. Attach relevant model, optical lot and calibration identities. |
| `evidence_type` | Distinguish analysis, simulation, bench, HIL, laboratory, track and fleet evidence. |
| `measured_value`, `acceptance_limit`, `measurement_uncertainty` | Record result, units, comparison operator, tolerance and uncertainty. |
| `sample_count` | Record the denominator, scenario coverage and statistical confidence where applicable. |
| `evidence_digest`, `reviewer`, `disposition` | Identify the reviewed artifact, accountable reviewer and outcome. |

Use **PASS** when the required evidence supports acceptance, **FAIL** when it violates a limit, **BLOCKED** when a prerequisite is missing and **INCONCLUSIVE** when observations do not support a decision. Preserve the original result and the corrected rerun. A simulated pass cannot satisfy a physical gate.

## 6. Confirmed engineering decisions

The five original trade-offs and the follow-up sensor placement decision are settled. Change a decision only through explicit review of its impact on requirements, interfaces and verification. Qualification may rule out a particular implementation while leaving the approved direction intact.

### D1 — Qualify a faster radar profile

**Approved.** Start qualification at 40 Hz on the TI AWR2944. Retain three independent matched closing observations, the ≤120 ms end-to-end ceiling and the ≤80 ms target.

The alternative was to retain 20 Hz and fit all remaining work into 20 ms. The faster candidate recovers 50 ms of nominal confirmation margin. Verify range, Doppler, duty cycle, temperature, spectrum, interference and missed-frame behavior before selecting a production profile. Record the result in Stages 1.5, 5, 7.5 and G4.

### D2 — Independent hardware watchdog and software supervision

**Approved.** Use a dedicated display-disable path that works even if Zephyr stalls. Keep the MicroLED disabled until safety checks pass. Independently supervise display progress, critical faults and thermal shutdown.

A software-only solution leaves the renderer and its safeguard exposed to the same processor failure. The additional circuit must demonstrate extinction in <15 ms on the optical bench and during HIL, including a frozen image while other tasks continue.

```mermaid
flowchart LR
    FW["Zephyr safety and rendering tasks"] --> HUD["HUD controller"]
    HUD --> EN["Hardware display enable"]
    FW -->|Validated progress| WD["Independent watchdog"]
    WD -->|Inhibit on fault| EN
    TH["Independent thermal protection"] -->|Inhibit on critical trip| EN
    EN --> LED["MicroLED"]
```

### D3 — YOLOX baseline with RT-DETR and RF-DETR challengers

**Approved.** Establish a working YOLOX deployment reference. Compare RT-DETR and approved RF-DETR variants on the same Hailo-8L hardware and commercial evaluation set. Keep the production winner open until Stage 4.5 measurements support selection.

Starting with RT-DETR alone would make the first reference dependent on its compilation and quantization results. Compare difficult Indian hazards, glare, night, rain, fog, INT8 accuracy, latency, sustained power, memory, concurrent workload and licensing eligibility. A model with better aggregate accuracy still has to pass every safety-critical class limit.

### D4 — Commercially clean training pipeline

**Run 10E amendment.** Retain reviewed CARLA and authorized, edge-redacted proprietary fleet data. Permit verified public Indian road releases for six-class detector training and evaluation only under the [independent review and exact registry pin](RUN_10E.md). IP-011 continues to isolate RDD2022, N-RDD2024, their mirrors and derivatives. Maintain separate approval of public weights, training inputs, calibration data, ONNX exports and HEF packages.

Waiting for RDD2022 clearance before the first commercial run would make training dependent on an unresolved rights issue. The chosen approach allows work with verified inputs. Stage 3.5 requires auditable lineage and isolation before a commercial training release.

### D5 — Keyed mechanical mounting with automatic calibration

**Approved.** Keep tool-free attachment, repeatable mechanical registration and independent secondary retention. Revoke the prior alignment after removal. Verify radar-camera alignment relative to the new vehicle after every remount. Withhold driving assistance on failed or uncertain calibration and guide the user to reposition the pod.

Automatic vanishing-point calibration alone depends on usable road geometry. A manual-only process adds repeated setup work and may still leave undetected error. The combined method must pass repeated transfers, vibration and difficult-road cases in Stage 5.5, Stage 9 and G2.

```mermaid
flowchart TD
    A["Attach pod and invalidate previous alignment"] --> B["Check keyed registration and secondary retention"]
    B --> C["Measure alignment against the vehicle"]
    C --> D{"Calibration valid and within tolerance?"}
    D -->|Yes| E["Allow qualified functions after other checks pass"]
    D -->|No or uncertain| F["Inhibit driving assistance"]
    F --> G["Guide repositioning and repeat verification"]
    G --> B
```

### D6 — One IMU on the glasses and one on the pod

**Approved.** Use two TDK ICM-42688-P inertial measurement units (IMUs), each at 200 Hz. Mount one rigidly on the glasses front brow to measure head motion. Mount the other on the vehicle-fixed pod to measure chassis motion and vibration.

Two devices fixed to the chassis cannot independently observe head turns. Align the two streams in time and transform their calibrated axes before estimating relative motion. If timing, alignment or bias confidence is inadequate, disable head-dependent assistance. Preserve independently eligible functions only where the state policy allows them.

```mermaid
flowchart LR
    H["Glasses brow IMU at 200 Hz"] --> R["Time-aligned relative motion estimate"]
    V["Pod chassis IMU at 200 Hz"] --> R
    R --> Q{"Timing and calibration valid?"}
    Q -->|Yes| A["Eligible head-dependent functions"]
    Q -->|No| B["Suppress head-dependent functions"]
```

| Verification case | Required outcome |
| --- | --- |
| Driver looks toward a mirror while the chassis travels straight | Estimate head rotation without a false lane departure caused by the head turn. |
| Driver and vehicle turn together | Isolate the common motion within the approved error bounds. |
| Pod shifts after an impact or remount | Invalidate affected calibration and suppress dependent warnings until requalified. |
| Either IMU stream becomes stale or loses synchronization | Inhibit dependent functions without inferring head state from chassis data alone. |

## 7. Pre-execution checklist and evidence status

### 7.1 Owner approvals recorded

- [x] Approve RoadVision AI Pro Master Plan v2.0 as the official engineering planning baseline for Architecture C.
- [x] D1 — Qualify faster radar profiles starting at 40 Hz.
- [x] D2 — Require independent hardware HUD blanking with software supervision.
- [x] D3 — Establish YOLOX first and evaluate RT-DETR and RF-DETR challengers.
- [x] D4 — Adopt the commercially clean training pipeline and isolate RDD2022 and N-RDD2024 pending clearance.
- [x] D5 — Require keyed tool-free mounting, secondary retention and automatic recalibration.
- [x] D6 — Place one 200 Hz IMU in the glasses and one in the pod.

### 7.2 Before beginning Stage 0 or Stage 1

- [ ] Obtain separate execution authorization naming the stages and permitted actions. Saving this plan does not authorize project implementation, remote changes, downloads or external submissions.
- [ ] Identify the repository baseline, responsible maintainers, safety reviewer, licensing reviewer and approval owner.
- [ ] Locate the exact original Stage 0/1 drafts or agree how to reconstruct missing inputs. Preserve the existing prototype and document the differences.
- [ ] Confirm permitted research sources, handling of restricted supplier documents and access to the patent and regulatory review process.

### 7.3 Engineering and compliance evidence to close during execution

- [ ] **Stages 0–0.75.** Reconcile C-01 through C-14, all six decisions, RTM, hazard log, review ownership and protected CI. Freeze the twelve ICDs. Document the <8 ms radio limit, BLE-only emergency fallback and the 50 Hz heartbeat versus approximate 15 kbps payload budget.
- [ ] **Stages 1–2.5.** Reconcile the research manifest, supplier evidence, India classification and patent families. Demonstrate feasible optical, thermal, radar, power and accelerator behavior before dependent design commitments.
- [ ] **Stages 3–4.5.** Enforce IP-001–IP-018, resolve RDD2022 and MobileNet evidence conflicts, verify privacy and commercial lineage, and record the measured detector comparison.
- [ ] **Stages 5–7.5.** Qualify radar timing, D6 pose separation, mount alignment, bearer failover, speed gates, thermal behavior and physical blanking. Complete the independent HIL report.
- [ ] **Stages 8–9.5.** Verify representative electronics, EMC, environmental protection, anthropometric fit, retention, manufacturing testability and repeat HIL before hardware freeze.
- [ ] **Stages 10–11.5.** Close scenario coverage, study design, G1–G5 and independent residual-risk review. Keep public-road warnings physically inhibited during shadow testing.
- [ ] **Stages 12–12.5.** Verify applicable approvals, four-station production evidence, signed recovery and monitoring. Record separate deployment authorization before activating a fleet configuration.

### 7.4 Source register and limits of the audit

| Source | Use and limitation |
| --- | --- |
| Owner-approved planning exchange | Authority for D1–D6 and the approval of v2.0 as a planning baseline. The six decisions supersede inconsistent provisional wording from v1.0. |
| `roadvision-codex-plan-review-and-improve-prompt.md` | Owner-supplied Gemini v1.0 stage summary, Architecture C boundaries, ten review areas and original commercial policy. |
| *RoadVision AI Driving Glasses Feasibility*, 118 pages | Sensor placement on pp. 26, 34, 58 and 61–63. AI and dataset claims on pp. 34–40, 88–89 and 93. Patent targets on pp. 47–53. Mechanical, thermal and validation assumptions on pp. 58–71. Earlier roadmap on pp. 80–88. Supplier, legal and performance claims require verification. |
| [Requirements](SRS_ARCHITECTURE_C.md), [hazard log](HARA_FMEA_SOTIF.md), [feature matrix](FEATURE_MATRIX_25.csv), [validation gates](VALIDATION_5GATES.md) and [regulatory track](REGULATORY_INDIA.md) | Existing project records. Reconcile them with this baseline under separately authorized implementation work. |
| [Prototype safety tests](../glasses/firmware_c/tests/test_glasses_safety.c), [wire tests](../tests/test_protocol_and_rf_compliance.py), [fault replay tests](../tests/test_end_to_end_fault_injection.py) and [license tests](../tests/test_license_firewall.py) | Source-level evidence of intended software behavior. Hardware, complete release builds, regulatory status and test results were not independently verified by this document. |

The exact `stage0_github_repo_plan.md`, `paper_download_manifest.json` and `license_firewall.py` drafts were unavailable during the audit. The repository contains [check_license_firewall.py](../scripts/check_license_firewall.py), which was reviewed separately. No line-by-line review of the missing drafts is claimed.

**Release status.** The planning baseline is approved. Physical feasibility, commercial rights, patent clearance, regulatory applicability, all five validation gates and release authorization remain evidence-dependent.
