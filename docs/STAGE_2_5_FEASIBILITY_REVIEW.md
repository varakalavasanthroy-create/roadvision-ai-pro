# Stage 2.5 feasibility review — Architecture C

**Disposition — conditional engineering continuation.** Proceed with offline implementation and controlled bench preparation. Withhold dependent design freezes, driver trials and fleet collection. This is an unsigned local model review. Stage 1.5 measurements, safety acceptance and the formal validation gates remain outstanding.

[Requirements and risks](RTM_V2.csv) · [Discrepancies](DISCREPANCY_REGISTER_V2.md) · [Hazard analysis](HARA_FMEA_SOTIF.md) · [Security assessment](CYBERSECURITY_TARA_21434.md)

## Heat and storage

[Transient thermal model](../sim/physics/thermal_battery.py) · [ICD-09](icd/ICD-09_thermal_to_power_controller.md)

The original 0.65 W load at 4.8 K/W gives 41.12 °C in a 38 °C cabin. The nominal boundary is 0.625 W or 4.615 K/W before uncertainty. The model reserves 0.2 °C for measurement error and 0.1 °C for margin. This leaves 2.7 K, or **0.5625 W** at 4.8 K/W. The cap applies at entry. Waiting for the 41.5 °C emergency transition would already violate C-03.

Each node follows T(t) = T∞ + (T₀ − T∞) exp(−t/τ), with T∞ = ambient + R × capped wearable power. Start at cabin ambient. All node values below are modeled °C. The band encloses the hottest contact, including the brow and temples. Node rises and time constants are provisional sensitivity inputs. Check coupling, body heat, sensor lag, solar load and overshoot on hardware.

| Cabin | Active W | Upper contact at 120 s | Steady brow | L / R temple | Projector | Battery | Skin | Steady contact band | Disposition |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 25 | 0.6500 | 27.27 | 27.60 | 27.99 / 28.12 | 32.80 | 28.25 | 28.12 | 27.92–28.32 | PASS |
| 38 | 0.5625 | 39.99 | 40.25 | 40.59 / 40.70 | 44.75 | 40.81 | 40.70 | 40.50–40.90 | PASS |
| 45 | 0 | 45.20 | 45.00 | 45.00 / 45.00 | 45.00 | 45.00 | 45.00 | 44.80–45.20 | INHIBIT |

- **CARRY TO STAGE 1.5 HARDWARE BENCH** — Demonstrate the capped operating point with all safety functions active, including the display and radio. Verify the nominal 0.85 Wh pack with 88% utilization (0.748 Wh usable), internal component limits, dual TMP112 accuracy and shutdown independence. If full safety operation cannot fit, inhibit or redesign.
- **INHIBIT** — Passive mode cannot cool below ambient. For 60, 67.5 and 75 °C parked soaks, unknown or inadequate storage ratings keep restart locked. A synthetic adequate rating only permits recovery after pack and unit inspection, contact upper bound ≤39 °C, cabin ≤38 °C and deliberate reset. Verify storage survival, swelling, seals and actual cooldown on samples.

## Sensing, timing and supervision

| Model and numerical result | Disposition | Required action |
| --- | --- | --- |
| Three independent closing captures span 50 ms at 40 Hz, leaving 70 ms under 120 ms and 30 ms under 80 ms. At 20 Hz the span is 100 ms, leaving 20 ms under the ceiling and missing the target by 20 ms. | PASS | Keep 40 Hz as D1 candidate. The synthetic 4 ms delivery gives 54 or 104 ms to receiver, excluding production compute and optical delay. Instrument first capture through visible light. |
| Clock error e₀ + d × t / 1000 with e₀ = 0.2 ms and d = 20 ppm reaches 0.98 ms at 39 s and 1.00 ms at 40 s. | INHIBIT | Reject synchronization at the boundary or on a step. Require two consistent edges for lock. Measure drift across temperature, aging and tunnel recovery. |
| Session-bound 64-byte snapshots at 25 Hz produce 12.8 kbps. Four extra events produce 14.848 kbps. The 32-byte tag and test framing of 28 bytes add 12.0 kbps at 25 Hz. | PASS | Deliver changes immediately. Record actual bearer overhead and burst behavior. Qualify <8 ms on the selected radio under interference. |
| A just-missed 60 Hz latch delays a software blank by 16.67 ms even with ideal scheduling. A stalled renderer has no finite software deadline. | REDESIGN | Exclude software-only blanking from the safety case. |
| D2 independent progress timeout 5 ms + direct disable 1 ms + assumed light decay 2 ms gives 8 ms even with Zephyr stalled. | CARRY TO STAGE 1.5 HARDWARE BENCH | These are model inputs. Measure default-off startup and trigger-to-photodiode extinction <15 ms from critical fault or the >150 ms age/loss crossing. Repeat on Stage 7 hardware. |
| At 77 GHz a 4 GHz sweep resolves ideal bins of 3.75 cm. A 20 m/s closing target gives about 10.27 kHz Doppler. | CARRY TO STAGE 1.5 HARDWARE BENCH | Check real separation, ambiguity, occupied spectrum, heat and multipath on hatchback, SUV and truck mounts at each rate. |
| Head yaw of 150°/s for 0.5 s produces 75° relative motion, zero chassis yaw and zero false lane warnings in the mirror replay. A 120 ms uncompensated delay gives 18° registration lag. | PASS | Verify both 200 Hz streams with surveyed offsets and remount checks. Inhibit on loss of synchronization. |

## Environment, optics and useful range

| Model and numerical result | Disposition | Limit or evidence needed |
| --- | --- | --- |
| Rain at 50 mm/h, 100 m target, 200 m round trip. The report's 2.25 dB implies 11.25 dB/km. At 77 GHz, P.838-3 gives 3.752 dB horizontal (k 1.1320, α 0.7177) and 3.588 dB vertical (1.1276, 0.7073). | CARRY TO STAGE 1.5 HARDWARE BENCH | Use the SRS horizontal regression (~3.76 dB). Polarization alone does not reconcile the report. Add the measured two-way film loss once, giving 5.752 dB with a 2 dB film. Validate the full 77–81 GHz profile against calibrated wet targets. |
| Fog at 10 m MOR transmits 5% optical radiance over 10 m. At 293.15 K with 2.2 µm droplets, the replay retains 95.7% radar propagation power at 80 m. A 9 dB wet reference drop with degraded optics produces critical inhibition. | INHIBIT | The replay supplies a synthetic target. Measure liquid water, droplet distribution, missed targets and spray clutter. Power retention alone cannot establish detection. |
| Glare reference at 40,000 cd, 50 m and 3.5° gives 16 lux, about 13.06 cd/m² veil and 0.037 contrast. | CARRY TO STAGE 1.5 HARDWARE BENCH | Sweep 6000 K headlamps and 525 nm emission across angle, eyebox and prescription inserts. Measure ghosts, rainbows, VLT, haze and signal recognition. |
| Stereo uncertainty at 110 mm baseline, 960 px focal length and 0.5 px error grows from 11.8 m at 50 m to 47.3 m at 100 m. A 0.5 m road defect at 1.2 m height and 8 px sampling reaches only about 15.5 m on the 3840 px, 60° pod. | INHIBIT | Retain radar metric ranging. Do not claim a stopping-distance visual pothole warning. Keep C-12 speed, water and confidence gates. |
| The 36 psi Horne screening relation gives about 100 km/h. | INHIBIT | Exclude this aviation relation from vehicle safety thresholds. Measure road friction and drainage. |

### Stationary-obstacle braking envelope

[Geometry model](../sim/physics/geometry_ssd.py) uses v in m/s, signed uphill grade g as a fraction and SSD = v × (2.5 + 0.12) + v² / (2 × 9.80665 × (μ + g)). Values in metres. **Bold** means SSD exceeds four seconds of travel at that speed.

| Surface and grade | 40 km/h | 60 km/h | 80 km/h | 100 km/h |
| --- | --- | --- | --- | --- |
| Four-second travel | 44.44 | 66.67 | 88.89 | 111.11 |
| Dry 0.70, −5% | 38.80 | 65.46 | **96.96** | **133.30** |
| Dry 0.70, level | 38.10 | 63.90 | **94.19** | **128.98** |
| Dry 0.70, +5% | 37.50 | 62.55 | **91.79** | **125.23** |
| Wet 0.35, −5% | **50.09** | **90.88** | **142.15** | **203.91** |
| Wet 0.35, level | **47.10** | **84.13** | **130.16** | **185.18** |
| Wet 0.35, +5% | **44.85** | **79.07** | **121.17** | **171.13** |

**REDESIGN** — The 4 s horizon falls short in 18 of 24 cases. At 80 km/h on level wet pavement the shortfall is 41.27 m. Reassess useful detection distance and alert eligibility by surface, speed, grade and hazard before claiming actionable warnings. Treat unsupported conditions as outside the validated operating domain.

## Stages 3–7

- Stage 3 may exercise fail-closed logging with synthetic inputs. Close DISC-10 before collecting fleet evidence. Reconcile original source identities, licenses and privacy controls.
- Stages 4–5 may use controlled fixtures for the YOLOX baseline and challenger evaluation. Require approved lineage, compiled Hailo-8L latency and power data, alignment evidence and measured detection envelopes before acceptance.
- Stages 6–7 may integrate the frozen contracts on the bench. Verify authentication, actual radio delay, interference, clock drift, direct optical disable and signed A/B recovery on both devices. Maintain GOV-01 in the [register](DISCREPANCY_REGISTER_V2.md).

Reproduce with `python -m pytest -v` after building the firmware tests. See [physical reference tests](../tests/test_physics_verification.py), [Stage 2 regression](../tests/test_stage2_models.py), [replay](../tests/test_end_to_end_fault_injection.py) and [wire tests](../tests/test_protocol_and_rf_compliance.py). Physical evidence, independent signatures and deployment authorization remain open.

## Run 8 national context

MoRTH, *Road Accidents in India 2024* (REG-004, PDF pp. 28 and 34–35), reports 4,87,707 accidents, 1,77,175 fatalities and 4,71,441 people injured in calendar 2024. The [source register](evidence_register_v2.json) distinguishes this statistical report from REG-005, the 2024–25 annual report. These national counts do not establish warning effectiveness or a predicted reduction in casualties.
