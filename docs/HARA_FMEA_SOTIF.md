# HARA, FMEA and SOTIF

Prototype hazard log. S/E/C ratings below are initial engineering estimates
using severity 1–3, exposure 1–4 and controllability 1–3. Do not infer a
formal safety classification from these estimates.

| Hazard | Initial S/E/C | Trigger and consequence | Control and evidence |
| --- | --- | --- | --- |
| H-01 | 3/4/3 | Stale, corrupt or delayed hazard indication prompts mistimed maneuver | Canonical CRC validation, sequence/age checks, independent 5 ms service tick, binary blank; wire/replay and HIL |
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

The rendering tick applies thermal override after evaluating input freshness.
At the audio-only threshold a valid FCW can still sound. Startup state is
passive until the first valid packet. The sensor-timestamp age and time since
receipt must each be ≤150 ms. Verify hardware blanking relative to threshold
crossing using a GPIO marker and optical detector.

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
