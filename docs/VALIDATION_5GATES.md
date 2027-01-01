# Five validation gates

**Progression** — G1 & G2 → G3 (Human Factors) → G4 (Closed Track) → G5 (Passive Fleet) → Stage 11.5 (Independent Safety Review).
G1 and G2 can run in parallel on the same controlled configuration. Both must pass before G3.
Missing mandatory evidence or inadequate scenario exposure blocks advancement.

All gates require traceable raw measurements, software and hardware revision,
equipment calibration, scenario truth, sample counts, pass/fail disposition, and
a signed evidence review. Keep public-road runs passive, with HUD optical output
physically disabled and live alerts suppressed through G5. Stage 11.5 must review
residual risks and the exact operating envelope. Activation requires separate approval.

| Gate | Evidence owner and methods | Pass criteria |
| --- | --- | --- |
| 1 | CSIR-CSIO Chandigarh or NABL laboratory. Spectrophotometer 380–780 nm at 5 nm steps, eyebox photometry, IEC 62471, thermal soak at 25/38/45 °C | Clear-state VLT ≥85%; haze ≤3.0%; red Q ≥0.80, yellow/green/blue Q ≥0.60; ≥60 Hz image refresh; ≥6° and ≤10° glyph-center eccentricity with no light inside central 5°; daytime ≤1500 nits and night 5–15 nits; temple ≤41.0 °C at 38 °C; measured critical extinction <15 ms; IEC 62471 lab classification RG0/RG1 per recorded conditions. |
| 2 | ICAT Manesar or equivalent controlled facility. MOR 10–100 m, rain 10–80 mm/h, shaker/thermal cycle −40 to +85 °C and EMI | IP67 and independent secondary retention after 120 km/h equivalent load. Verify alignment after each remount. Hardware timestamp skew <1 ms and qualified 5 GHz delivery <8 ms. Verify occupied band and EIRP against [India limits](REGULATORY_INDIA.md). Optical score drop >40% enters radar-only if radar healthy. Critical blank <15 ms on dual loss. |
| 3 | CARLA, optometry and human-factors laboratory. At least 40 licensed drivers, ages 20–65, Rx and non-Rx; clear, night glare and fog | Mean interface glance <1.0 s and maximum <1.5 s; mean paired hazard reaction improved ≥250 ms; paired SDLP and NASA-TLX each show no degradation at one-sided α=0.05 with thresholds preregistered. Record sickness, withdrawals and threshold-crossing replays; zero critical faults leaving a rendered frame. |
| 4 | ARAI Pune, 80 km/h GVT platform plus locally representative VRUs, animals, unlit vehicles, defects and lane patterns | Zero missed 80 km/h GVT impacts in the defined cases; vehicle recall ≥98%, precision ≥95%, mAP50 ≥0.90 in clear; adverse fog/night vehicle recall ≥95%; VRU/cattle recall ≥90% within 60 m; dry/light-wet pothole F1 ≥0.82 and precision ≥0.85 at ≤40 km/h; range error ≤max(0.5 m, 2%) from 5–150 m; end-to-end ≤120 ms; head-to-HUD error ≤1.5° if world-lock enabled; 100% fault injections blank <15 ms. |
| 5 | Consented Indian fleet shadow audit, with driver review and monitoring of privacy failures | ≥10,000 km across declared ODD with ≤0.5 adjudicated false urgent alerts per driving hour, zero unredacted frames exported, zero unsupported live alerts, complete disposition of all critical observations, and signed release decision for the pilot ODD. |

At G1 verify preventive thermal control including uncertainty, BLE-only at ≥41.5 °C,
post-derating night output of 5–15 nits or blank, audio only at ≥42.3 °C and
latched shutdown at ≥43 °C. Inject scheduler and renderer stalls for the D2 optical test.
Measure latency from first relevant exposure/chirp through confirmation to photodiode. Report maximum and
quantiles by ODD and subsystem. Report rates with denominators and confidence
intervals, including false alarms by weather, visibility and target type. The
screen-fixed HUD is the MVP configuration. Deactivate optional world lock for
link latency 120–150 ms or IMU drift >2°. Disable visual road-defect alerts in
standing water, heavy rain, or above 45 km/h. Any gate failure blocks advancement
until the relevant case passes after corrective action.

## India evidence required at each gate

**PHYSICAL_GATE_OPEN**. Record measured results, uncertainty, configuration, reviewer and report references against the [RTM](RTM_V2.csv). Use the [India dossier](compliance/india_regulatory_dossier_2026.md) for authority and variant checks. A virtual pass cannot advance these gates.

| Gate | Companion evidence and stop conditions |
|---|---|
| G1 · S01/S04 | Measure the aged clear Rx stack, glare, leakage and foveal exclusion with pupil offsets. Keep yellow tint out of night testing. Require independent LFI exposure and calibration review before any Gen-2 study. Verify C-10 fallback and D2 using a photodiode. Record the AR product and separate Audio Glasses filing status. |
| G2 · S03/S08–S11 | Require the RV-23 exposure series below. Verify the G.S.R. 468(E) installed mask and WPC ETA scope, G.S.R. 47(E) project exclusion, co-located radios, cold crank, accessory rails, secure fallback and invalid remount inhibition. Include multiple approved 12/24 V host configurations. |
| G3 · S01/S04/S05 | Follow the [preregistration proposal](G3_HFE_PREREGISTERED_PROTOCOL.md). Resolve ethics, power, margins, exclusions and calibrated glance measurement before enrollment. Test priority conflicts, independent sound, glare and maximum glance separately. |
| G4 · S05/S06/S09 | Instrument cut-ins, lane loss, side approaches, close-in pedestrians, moving-off blind zones and remounts. Record unobservable regions and the host OEM configuration. Use the CMVR crosswalk to separate advisory timing from mandated vehicle functions. |
| G5 · S05/S12 | Verify [fleet custody](DAY1_FLEET.md), lawful processing, privacy failures, GNSS/map uncertainty, prohibited metadata and consent withdrawal. Check the disabled HUD and alert outputs on each run. No live road warning or incident transmission. |

### RV-23 · ICAT Manesar Component Test Lab (CTL)

Obtain the laboratory's current scope, method, fixture mass and limits before exposure. Confirm simultaneous thermal and vibration capability, excitation axes, waveform, frequency, acceleration, duration and chamber uniformity. The brochure's 1,000 kgf rating describes equipment capacity. Do not use it as a pod load.

* Establish dry optical and radar baselines and a powered functional check. Repeat after combined vibration/thermal cycling, dust, water spray, salt spray and xenon weathering. Use matched controls to separate ageing effects from test sequence. Inspect seals, corrosion, alignment, connectors, D5 retention, D6 drift and [coating performance](COATING_VERIFICATION.md).
* Record whether each claimed IP method is accredited. IP55/65 references do not demonstrate IP67. Obtain separate assembled dust-tight and immersion evidence, and repeat the RF, optical and safety checks after conditioning.
* Archive calibration, specimen and lot IDs, pre/post traces, exposure logs, deviations and failure disposition. If the facility lacks a required scope, obtain independent laboratory evidence. No lab appointment, test, approval or release is implied.
