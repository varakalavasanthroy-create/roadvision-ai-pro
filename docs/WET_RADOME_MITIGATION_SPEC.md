# Wet ASA window • PHYSICAL_GATE_OPEN

[Run 9 comparison](RUN_9_COMBINED_VIRTUAL_SIGN_OFF.md) gives maximum
two-way loss across 77–81 GHz of 0.408 dB dry and 22.779 dB under a
continuous 0.2 mm film on the 1.10 mm ASA control. The matched 1.50 mm
wall with 0.65 mm liner still reaches 20.763 dB wet. Keep both controls
and the 1.90 mm midpoint gap in the fixture. Preserve antenna alignment.
Check edge clearance and reject any interference after rotation.

The [Run 10 comparison](RUN_10_FINAL_SYNC.md) keeps equal-film RF results
separate from conditional runoff. Use the 15° coupon for the next physical
screen. The earlier 25° concept exceeded both dry limits in the oblique
analytical check on the matched stack. No production slope is approved.

## Screening calculation

Run `python mechanical/ansys/rf_hfss_openems/wet_radome_mitigation.py`.
Tilt is the downward angle of the window normal from horizontal. The top edge projects forward. Gravity along the face scales with the cosine of tilt. A spherical cap has
volume πR³(2 − 3 cos θ + cos³ θ)/3. Divide initial film volume by 5 µL
per bead and use the projected disk πR² per bead at normal incidence.
Compare downhill weight with surface tension × contact width ×
(cos receding − cos advancing), assuming 10° hysteresis, 72 mN/m and
1000 kg/m³. A ratio above one suggests motion. No runoff is deducted.

| Slope | Contact angle | Projected coverage | Gravity / pinning | Two-way proxy |
|---|---|---|---|---|
| 15° | 110° | 17.2% | 1.83 | 1.22 dB |
| 30° | 150° | 14.3% | 6.35 | 1.07 dB |

The proxy weights dry and continuous-film **linear powers** by uncovered
and covered fractions. It ignores phase, incidence changes, bead lensing,
coalescence, wind and multiple scattering. These values cannot establish
a radar range or certify improvement. Keep atmospheric path loss separate.

## Proposed production controls pending qualification

Follow [coating verification](COATING_VERIFICATION.md). PAPER-011 p. 8
reports 159.4° on AZ31B. The 110° minimum and 150° target below are
engineering proposals for ASA. No magnesium result transfers to ASA.

1. Screen 15°, 20°, 25° and 30° drainage coupons. The [test coupon](../mechanical/cad/opensource/run10_drainage_coupon.scad)
   uses a 15° downward fixture angle with a 1.0 ±0.1 mm, 45° lower drip bevel
   outside the aperture and no retaining lip. Verify beam clearance across the installed
   field of view before freezing any slope. Reject pooling or seal intrusion.
2. Clean with neutral detergent, DI rinse and filtered air. Mask seal,
   mating and key lands. Apply nonmetallic insulating siloxane topcoat to
   the exterior only. Require supplier-approved ASA adhesion and cure
   record with product ID, lot, surface preparation and cure profile.
   Hold production until the formulation and process are approved.
3. Inspect every window under 10× magnification. Reject cracks, conductive
   filler, bubbles, bare spots, runs or overspray. Measure dry thickness by
   calibrated optical profiling at center and four quadrants, all 5 ±1 µm.
   Trace three witness coupons per lot to the same substrate and cure.
4. At 23 ±2 °C measure 5 µL DI drops at five fresh sites per witness.
   Require every static angle ≥110°, target ≥150°, advancing minus receding
   ≤10° and roll-off ≤10°. Use a level goniometer then tilt at 1°/s.
   Reject any continuous film remaining across the aperture after drainage
   at both tilt extremes. Record video, droplet distribution and wetted area.
5. Run the [RF sheet](../validation/bench_stage1_5/sheets.md#rf) on each
   witness and assembled lot sample before and after qualified UV, wipe,
   abrasion and thermal cycles. Hold the lot on missing exposure profiles,
   dry S11 >−10 dB, dry two-way loss >1.5 dB at any sample, coating failure,
   or unqualified wet performance. Require measured track and installed
   RF acceptance before release, including wet-state suppression.

## Drainage witness and rejection conditions

Use the original matched wall and the refined 1.4625 mm ASA coupon with
the same 0.65 mm inner sheet. Include paired coated and uncoated controls.
Record topcoat thickness, contact angle, advancing and receding angles,
roll-off, film area, pinned droplets and the residual thickness map over the
illuminated aperture. Use a calibrated optical thickness method and a catch
tray for mass balance. A surface-wide mean cannot rule out a local puddle.
Photograph runback, re-entry at the lower edge and any masking by the housing.
A 10 µm equivalent uniform residual is a test target, never an inferred outcome.
Keep the measured SNR gate active regardless of the coating or drainage model.
Do not release a coupon with inadequate dry margin, a blocked drip edge,
compromised sealing or missing installed wet evidence.

## Host and native simulator telemetry

Append calibrated dry and observed SNR in dB to each standard HIL input
line for `build/glasses/hil_bridge --snr`. The last output field is
`RADAR_WET_DEGRADED` for a drop ≥2 dB (pod wet onset), even without a
rain bit. Missing or nonfinite inputs yield `RADAR_REFERENCE_INVALID`.
Both force radar unavailable on supervision, including below the pod's
8 dB blockage threshold. Combined vision loss forces critical fault.
Zero means no additional flag. Existing faults retain priority.
Never infer an empty roadway. This is per-sample host telemetry outside
ICD-07 v2. Supply fresh calibrated same-target samples or mark invalid.
Validate reference stability, thresholds and recovery on hardware.
