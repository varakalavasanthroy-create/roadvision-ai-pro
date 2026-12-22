# HARA, FMEA and SOTIF

Prototype hazard log. S/E/C ratings below are initial engineering estimates
using severity 1–3, exposure 1–4 and controllability 1–3. Do not infer a
formal safety classification from these estimates.

| Hazard | Initial S/E/C | Trigger and consequence | Control and evidence |
| --- | --- | --- | --- |
| H-01 | 3/4/3 | Stale, corrupt or delayed hazard indication prompts mistimed maneuver | Canonical CRC validation, sequence/age checks, independent hardware progress watchdog and direct MicroLED blanking; wire/replay and HIL |
| H-02 | 3/4/2 | Vision confidence persists in fog/glare, missed target or unsupported visual warning | Native optical score >40% drop, three-frame recovery, scoped radar-only FCW, persistent VISION LIMITED; chamber, detection and state-matrix tests |
| H-03 | 3/3/3 | Radar blocked by mud or water, or a rain return masquerades as a target | Reference drop checks, short-range clutter gate with corroboration, blocked-state FCW inhibit, critical on dual loss; IP67 and wet chamber |
| H-04 | 2/4/2 | Excessive source luminance, distraction, foveal obstruction or registration lag | Peripheral fixed geometry, immediate dark clamp, traffic signal transmission, no affirmative roadway indication; optics and human-factors study |
| H-05 | 2/3/2 | Overheat or detachment injures occupants or road users | Dual temperature validity, latched power shutdown, independent retention, destructive sample testing and end-of-line lock verification |

## Deterministic state policy

| State | Entry | Visible and audible eligibility |
| --- | --- | --- |
| NOMINAL_FUSION | Fresh link and both sensors eligible | Speed-gated peripheral alerts; directed FCW chime |
| VISION_DEGRADED | Optical drop >40% or unavailable vision while radar remains eligible | Radar FCW and persistent VISION LIMITED badge. Lane, sign and pothole omitted |
| RADAR_BLOCKED | Radar diagnostic invalid while vision remains eligible | Qualified vision lane/sign only. No radar-dependent FCW |
| CRITICAL_FAULT | Stale link, local hard cutoff, remote critical state or both sensors unavailable | Clear full HUD buffer and mute driver alerts. An authenticated fresh eligible session is required after link loss. Hard thermal cutoff stays latched until reset |

The thermal guard forces BLE-only at 41.5 °C and retains it through hysteresis.
Never fall back to Wi-Fi in that mode. Blank the display if the final 50% command
falls below the night minimum of 5 nits. Keep eligible audio independent of light output.
For competing glyphs on one side, prioritize FCW, lane, pothole, then sign.
Keep the vision-limited indicator in its separate upper slot.
At the audio-only threshold a valid FCW can still sound. Startup state is
passive until the first valid packet. The sensor-timestamp age and time since
receipt must each be ≤150 ms. Verify hardware blanking relative to threshold
crossing using a GPIO marker and optical detector.

## Architecture C fault and scenario mapping

<a id="hazard-map"></a>

The item provides driver advice. The driver retains control. This mapping separates ISO 26262 malfunction analysis from ISO 21448 performance limits and foreseeable misuse. The [RTM](RTM_V2.csv) names the responsible workstream and evidence for each requirement. Use the [TARA](CYBERSECURITY_TARA_21434.md#threats) when a threat can produce the same failure.

| Hazard | ISO 21448 trigger | ISO 26262 hardware or software fault | Control and required challenge | Requirements, decisions, risks and interfaces |
| --- | --- | --- | --- | --- |
| H-03 | Monsoon spray and wet radome attenuate real targets and produce clutter even with nominal electronics. | Reference channel stuck valid or tracker retains an ambiguous return. | Reject blocked tracks and FCW. Inhibit visual potholes in heavy rain or standing water. Dual loss goes critical. Test film and spray independently against instrumented targets. | C-04 C-11 C-12 C-14 D1 D5 · RV-02 RV-04 RV-05 RV-07 RV-10 · [ICD-01](icd/ICD-01_camera_to_perception.md) [ICD-02](icd/ICD-02_radar_to_tracker.md) [ICD-03](icd/ICD-03_gnss_to_clock_service.md) [ICD-04](icd/ICD-04_dual_imu_pose.md) [ICD-05](icd/ICD-05_perception_to_fusion.md) [ICD-06](icd/ICD-06_fusion_to_safety_supervisor.md) [ICD-07](icd/ICD-07_pod_to_glasses_transport.md) [ICD-12](icd/ICD-12_mount_to_calibration.md) |
| H-02 | Unlit tractor-trolleys and cattle may be detected late or confused with shoulder objects. | Dropped frames counted twice or inference stalls under concurrent load. | Require three independent closing matches and credible path probability. Replay both in-path and roadside examples by speed, grade and surface. Record first useful warning against stopping distance. | C-06 C-11 C-12 D1 D3 · RV-02 RV-04 RV-05 RV-07 RV-08 · [ICD-01](icd/ICD-01_camera_to_perception.md) [ICD-02](icd/ICD-02_radar_to_tracker.md) [ICD-03](icd/ICD-03_gnss_to_clock_service.md) [ICD-04](icd/ICD-04_dual_imu_pose.md) [ICD-05](icd/ICD-05_perception_to_fusion.md) [ICD-06](icd/ICD-06_fusion_to_safety_supervisor.md) [ICD-07](icd/ICD-07_pod_to_glasses_transport.md) [ICD-08](icd/ICD-08_safety_supervisor_to_hud.md) [ICD-12](icd/ICD-12_mount_to_calibration.md) |
| H-02/H-04 | 6000 K oncoming LED glare saturates the camera or masks a dim glyph. | Exposure timestamp or luminance sensor freezes. | Gate optical cues on quality, preserve eligible radar FCW and blank invalid lighting. Sweep source angle, adaptation and PWM. Check signal recognition, central exclusion and actual light. | C-02 C-06 C-09 D2 D3 · RV-01 RV-02 RV-03 RV-05 RV-08 RV-09 RV-10 · [ICD-01](icd/ICD-01_camera_to_perception.md) [ICD-02](icd/ICD-02_radar_to_tracker.md) [ICD-05](icd/ICD-05_perception_to_fusion.md) [ICD-06](icd/ICD-06_fusion_to_safety_supervisor.md) [ICD-07](icd/ICD-07_pod_to_glasses_transport.md) [ICD-08](icd/ICD-08_safety_supervisor_to_hud.md) [ICD-09](icd/ICD-09_thermal_to_power_controller.md) [ICD-10](icd/ICD-10_ota_update_service.md) |
| H-04/H-05 | Remount yaw error shifts path assignment even when the latch closes. | Removal switch fails or an old transform is restored after power loss. | Invalidate alignment and inhibit dependent cues. Challenge both attachment and secondary restraint, then verify residuals and two independent IMU axes before re-entry. | C-04 C-11 C-12 D5 D6 · RV-02 RV-04 RV-05 RV-07 RV-09 · [ICD-01](icd/ICD-01_camera_to_perception.md) [ICD-02](icd/ICD-02_radar_to_tracker.md) [ICD-03](icd/ICD-03_gnss_to_clock_service.md) [ICD-04](icd/ICD-04_dual_imu_pose.md) [ICD-05](icd/ICD-05_perception_to_fusion.md) [ICD-06](icd/ICD-06_fusion_to_safety_supervisor.md) [ICD-12](icd/ICD-12_mount_to_calibration.md) |
| H-01 | Tunnel 1 PPS loss exhausts oscillator holdover. | Reference clock steps or a late bearer replays an old alert. | Bound drift at use, inhibit synchronized fusion at the bound, purge prior epoch and reject withdrawn evidence. Inject missed edges and replay across bearers. | C-07 C-08 D1 D6 · RV-02 RV-03 RV-04 RV-05 RV-07 RV-09 · [ICD-02](icd/ICD-02_radar_to_tracker.md) [ICD-03](icd/ICD-03_gnss_to_clock_service.md) [ICD-04](icd/ICD-04_dual_imu_pose.md) [ICD-06](icd/ICD-06_fusion_to_safety_supervisor.md) [ICD-07](icd/ICD-07_pod_to_glasses_transport.md) [ICD-08](icd/ICD-08_safety_supervisor_to_hud.md) [ICD-10](icd/ICD-10_ota_update_service.md) |
| H-05 | Temple thermal overshoot at high ambient despite nominal sensors. | Stale TMP112 or failed derating task. | Limit predicted power with uncertainty, enforce BLE-only, then audio and latched shutdown. Validate hottest contact on worn fixture through solar recovery. | C-01 C-03 C-10 D2 · RV-01 RV-03 RV-09 · [ICD-07](icd/ICD-07_pod_to_glasses_transport.md) [ICD-08](icd/ICD-08_safety_supervisor_to_hud.md) [ICD-09](icd/ICD-09_thermal_to_power_controller.md) [ICD-10](icd/ICD-10_ota_update_service.md) |
| H-01/H-04 | A refresh boundary can retain a warning beyond the extinction limit. | Brownout, processor stall, failed update or loss of supervision leaves the panel enabled. | Start dark. Interrupt scheduling and vehicle power during A/B recovery. Require independent disable and photodiode extinction <15 ms from fault or age/loss crossing. | C-05 C-08 C-09 D2 · RV-01 RV-03 RV-05 RV-09 RV-10 · [ICD-07](icd/ICD-07_pod_to_glasses_transport.md) [ICD-08](icd/ICD-08_safety_supervisor_to_hud.md) [ICD-09](icd/ICD-09_thermal_to_power_controller.md) [ICD-10](icd/ICD-10_ota_update_service.md) |
| Assurance | Fleet selection bias underrepresents monsoon and night conditions. | Consent or detector failure lets unauthorized images or unapproved training inputs through. | Block writes on uncertainty and reject unverified ancestry. Audit deletions and stratified missed detections. DISC-10 remains open. Privacy and licensing are separate release controls. | C-13 D3 D4 · RV-05 RV-06 RV-08 RV-10 · [ICD-01](icd/ICD-01_camera_to_perception.md) [ICD-05](icd/ICD-05_perception_to_fusion.md) [ICD-11](icd/ICD-11_logger_to_commercial_registry.md) |

All residual dispositions are open. For each scenario, record configuration, operational conditions, independent ground truth, first observation, missed and nuisance warnings, inhibition and recovery. Escalate a violated safety limit or an unclassified severe case before expanding the operating domain. Reassess severity, exposure and controllability with independent reviewers before accepting residual risk.

## Design and process controls

FMEA S/O/D values use an internal 1–10 scale. Multiply for RPN and close every
severity 9/10 item independent of RPN before release. Residual O/D require
measured evidence. Example figures below are planning values.

| Kind | Failure mode | Initial S/O/D (RPN) | Control | Target residual RPN |
| --- | --- | --- | --- | --- |
| DFMEA | MCU fault retains a bright frame | 10/3/7 (210) | Main-loop watchdog and independent display disable HIL | 10×2×2 = 40 |
| DFMEA | Wet radome masks return | 10/5/7 (350) | Reference target diagnostics and fault injection | 10×3×2 = 60 |
| DFMEA | Temple sensor stale or disagreeing | 8/4/6 (192) | Two sensors, validity checks and hard cutoff circuit verification | 8×2×2 = 32 |
| PFMEA | Retention fastener omitted | 10/4/7 (280) | Independent retention check, audited witness mark and pull sample | 10×2×2 = 40 |
| PFMEA | Optical throughput out of spec | 8/5/5 (200) | Per-lot VLT/haze/signals and traceable rejection | 8×2×2 = 32 |

For SOTIF, stratify unknown/performance-limited scenarios by fog morphology,
wet radome, glare, road curvature, emerging VRUs, lane markings and vehicle
shape. Hold approval for severity 9/10 failures, upper confidence bounds outside
the validated ODD, or any test that leaves the display active through a critical
fault. Record software revision, sensor and optical lot, tool calibration,
failure replays and accountable sign-off for every gate.
