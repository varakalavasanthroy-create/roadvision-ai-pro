# RV-28 · WPC equipment type approval for the removable radar pod

**PHYSICAL_GATE_OPEN** · Filing draft · No emission or sale authorization

[DoT G.S.R. 468(E), 11 June 2026, R-11014/03/2025-NT](https://www.dot.gov.in/static/uploads/2026/06/d44ff2aec0505d538d9f3d51eba88936.pdf)
defines conditional, non-exclusive use without interference or protection.
Under Rule 4(3), seek ETA on the designated portal for each equipment type
using the Schedule. If relying on prior approval for similar equipment,
attach the portal publication and a signed configuration comparison.
Confirm applicability to the removable installation with WPC. Keep TX inhibited
outside an authorized test setup.

## Application index

Complete the [30-field Schedule](../../validation/eol/wpc_eta_schedule.json).
For an inapplicable field attach the applicant's rationale. Never enter zero as a substitute for a measurement.

| Section | Applicant evidence to attach | Record |
|---|---|---|
| A, 1–4 | Manufacturer, postal address, Indian agency details and authorization, commercial model, variants, hardware revision | Pending applicant |
| B, 5–20 | TX band, channels and separation, stability, spurs, harmonics, deviation, emission, modulation, antenna input power and applicable baseband fields | PHYSICAL_GATE_OPEN |
| C, 21–30 | RX band, mode, spurious response, sensitivity, stability, noise, threshold, IF, selectivity and other particulars | PHYSICAL_GATE_OPEN |

## RF report acceptance

| Test | Required limit and method | Measured result / report page |
|---|---|---|
| Edges and occupied bandwidth | Entire emission within 77–81 GHz, bandwidth ≤4 GHz including tolerances | PHYSICAL_GATE_OPEN |
| Mean EIRP | ≤50 dBm, 1 MHz RBW average detector integrated over emission bandwidth | PHYSICAL_GATE_OPEN |
| Peak EIRP | ≤55 dBm, 1 MHz RBW peak detector without integration | PHYSICAL_GATE_OPEN |
| Unwanted radiation | ≤−30 dBm/MHz. Agree scan limits, detector, harmonics and edge treatment with lab | PHYSICAL_GATE_OPEN |

- [ ] Freeze serials, software hashes, chirps, antenna gain, losses, radome, bracket, enclosure and installation photos. Include all three [configured profiles](../compliance/india_regulatory_dossier_2026.md), TX combinations, orientations and worst supply and temperature conditions.
- [ ] Attach signed calibrated plots, lab scope, equipment list, noise floor, uncertainties and decision rule. Hold any limit overlap for independent review. Programmed sweep checks cannot substitute for measured emissions.
- [ ] Review Wi-Fi, BLE and coexistence separately. Maintain the lower 6 GHz vehicle block.
- [ ] Attach applicant signature, place, date, portal receipt, application ID, queries and final certificate or refusal. Record model-change review and authorization owner before release.
