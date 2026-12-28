# Stage 1.5 test sheets • PHYSICAL_GATE_OPEN

Copy [the log](measurements.csv) per fixture. Use one row per measurement.
Record synchronization, calibration expiry, uncertainty basis and raw files.
Repeat each condition three times, including after a power cycle. Preserve
worst cases. Stop and isolate power on interlock or protection failure.

## Thermal

1. Bond independent calibrated probes to nose and both temples on the headform. Cross-check against both TMP112s at 25 and 38 °C. Log ambient, input watts, sensor ages, hotspot, BLE, luminance and enable on one clock.
2. At 38 °C command 0.50, 0.5625 and 0.65 W demand with preventive limiting enabled. Verify entry cap ≤0.5625 W and hottest measured peak including lag, overshoot and uncertainty ≤41.0 °C. Stop heating at the limit.
3. Use electrical injection for emergency states. Exercise each channel separately with the other at 38 °C, then both. Step below, at and above each comparator using the smallest representable increment. Record actual decoded values and first crossing. Use exact digital vectors for thresholds between sensor codes.
4. At 41.5 °C verify BLE only, one 50% dim, 5–15 nits at night and blank below 5. At 42.3 °C verify display off and only eligible audio below 0.20 W. At 43.0 °C verify shutdown stays latched through cooling.
5. Inject open, short, stale and >8 °C disagreement. Require safe inhibition. Check deliberate reset only with valid inputs, contact ≤39 °C and ambient ≤38 °C after verified soak survival.

## D2 optical extinction

1. Shield the optical path. Fix a nonsaturating calibrated diode at the brightest eyebox position. Scope fault trigger, watchdog output, display enable and diode on one clock at ≥1 MS/s. Record dark noise, lit plateau, channel skew and detector response.
2. Exercise full brightness and night settings. Interrupt heartbeat, replay stale data and stall renderer and CPU separately. Check 150 ms exactly and just beyond. Inject an independent critical fault with CPU stalled.
3. Mark zero at first age or loss >150 ms, watchdog trip for stalls, or critical crossing. Keep last reception and actual stall onset in the trace. Measure through final return to the calibrated dark band (dark mean + 3σ, require band below 1% of lit excursion) with no rebound while fault persists.
4. Require worst optical interval plus uncertainty <15 ms. Reject stuck light, unobserved trigger or software-only disable. Confirm independent enable removal and controlled restart.

## RF

1. In a shielded fixture calibrate VNA extenders at reference planes. Save empty through, reflection standard and repeatability. Fix gap, polarization, incidence, water temperature and alignment. Use an isolated catch tray.
2. Sweep 77–81 GHz at 0.05 GHz increments. Record complex S11 and S21 for bare and coated control and matched windows, then at each installed slope. Save dry baseline before wetting.
3. Apply 0.2, 0.5 and 1.0 mm uniform films with controlled spacers and a blank carrier reference. Verify volume per area. Repeat with equal-volume discrete beads and spray. Photograph coverage and drainage. Repeat after ageing and dry recovery.
   Include Run 10 residual-film controls at 5, 10, 25, 50 and 100 µm.
   At 15° measure both polarizations with the drip edge open and deliberately
   obstructed. Match incident water volume and flux. Document retained water,
   uncertainty, rewetting and raw SNR. Keep the blocked case in the evidence.
4. Compute reciprocal two-way loss −40 log10 |S21_sample / S21_empty| where the denominator is the empty fixture S21. Record worst frequency, phase and uncertainty. Require dry S11 ≤−10 dB and two-way loss ≤1.5 dB throughout. Compare wet results to the [specification](../../docs/WET_RADOME_MITIGATION_SPEC.md).
5. With authorized shielded radar and fixed reflector, capture matched SNR, boresight, false and missed tracks. Replay drops around 2 dB and at 8 dB. Require wet flag and radar inhibition at ≥2 dB and critical fault with concurrent vision loss. Hold wet release pending qualified track limits.

## D6 relative yaw

1. Rigidly mount one IMU on the brow and one on the chassis pod. Record extrinsics, lever arms and encoder zero. Map PPS and data-ready edges to common monotonic µs. Sample both at 200 Hz, require skew <1 ms.
2. Estimate stationary bias independently. With X forward, Y left and Z up, rotate into body axes, correct lever arms and unwrap positive-left yaw. Capture stationary, common ±90° turns, brow-only ±30° and return-to-zero traces across temperature.
3. Subtract encoder relative yaw from brow-minus-pod yaw. Log peak absolute error, endpoint offset and least-squares stationary slope in °/s. Common motion must cancel within calibrated uncertainty. Compare to a preapproved drift budget. Leave open if none is approved.
4. Inject age >10 ms, skew ≥1 ms, excessive drift and remount. Verify suppression of dependent guidance until clock, bias and alignment are valid again. Check removal revokes alignment and automatic verification is required after remount.

## Run 10C structured screens

Copy wet.csv or wet.json for the shedding trial and glare.csv or glare.json
for the dark-room sweep. Use one file per device, exposure and replicate.
Provide run ID, trace URI and a signed criteria reference for each row.
Run `python -m validation.bench_stage1_5.inspect_log wet path/to/log.csv`
or substitute `glare` and a filled JSON array. Empty forms are invalid.
A failed screen or incomplete sweep returns nonzero. PHYSICAL_GATE_OPEN.

- For a 15° downward normal and 1 mm drip bevel, measure static contact
  ≥150°. Begin at 200 µm equivalent film and measure retained mass divided
  by density and aperture area. Flag outside the 10–25 µm study band for
  review, including drier samples. Hold target, range, polarization and gain
  fixed. Log dry minus wet corner-reflector SNR against the preapproved
  delta_limit_db. Do not infer SNR from film thickness.
- Black out the chamber. Baseline dark noise and a clear control at each
  eyebox position. Shield operators. Sweep a calibrated 40,000 cd LED
  through 2°, 4°, 6°, 8°, 10° relative to sight line. Archive raw images,
  subtract dark signal, record worst stray luminance in cd/m² and mark
  rainbow_visible 1 for a detected halo, 0 for absent. Apply a preapproved
  straylight limit. Record VLT and haze with calibrated photometry against
  the project limits of ≥85% and ≤3%. Confirm ISO 12312-1 applicability
  and test method with the optical lab before any conformity claim.

Use uncertainty-guarded inputs and the approved limits for that run.
The parser checks arithmetic and completeness. Review trace identity,
uncertainty, calibration and the signed limits independently.
