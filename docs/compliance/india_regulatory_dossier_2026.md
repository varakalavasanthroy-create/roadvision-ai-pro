# India field-readiness dossier · Architecture C

**PHYSICAL_GATE_OPEN** for every approval, installation, road trial and human test.
The offline check is `python -m tools.verify_india_compliance_gates`. It checks the
three exact command sequences and design inputs. Release remains disabled.
Record the applicant, manufacturer, model, firmware, test configuration, lab,
report number, certificate, validity and independent reviewer before release.

## DoT WPC · 77–81 GHz

[11 June 2026, G.S.R. 468(E), rules 3–5 and Schedule](https://www.dot.gov.in/static/uploads/2026/06/d44ff2aec0505d538d9f3d51eba88936.pdf)
provides a conditional licence exemption for short-range automotive radar systems.
Use is non-exclusive, without interference or protection. Apply for equipment
type approval (ETA) under Rule 4(3) for each applicable type or document
existing coverage. Confirm the removable installation, applicant and variant
with WPC. Use the [application schedule](../../validation/eol/wpc_eta_schedule.json).
Include BLE, Wi-Fi and co-location in separate reviews.

| Profile | Programmed sweep GHz | Span GHz |
|---|---|---|
| highway_long_range_150m | 77.100–77.364 | 0.264 |
| monsoon_wet_clutter | 77.100–77.364 | 0.264 |
| urban_dense_2w | 77.100–77.936 | 0.836 |

Measure occupied bandwidth (≤4 GHz) and band edges with tolerance, drift,
temperature and supply extremes, all TX modes, antenna orientations, installed
radome and vehicle bracket. Use 1 MHz RBW with average detector integrated
over the emission bandwidth for ≤50 dBm average EIRP. Use 1 MHz RBW peak
detector without integration for ≤55 dBm peak. With the lab, agree the
unwanted-emission scan, detector, edge treatment and noise floor. Record
calibrated per-MHz sweeps outside the wanted emission, including harmonics,
antenna corrections and uncertainty. Reject any result exceeding −30 dBm/MHz
including the guard band for measurement uncertainty. Preserve traces.
A programmed ramp cannot establish emissions compliance.

## MeitY and BIS CRS

See the [consolidated orders through October 2026](https://www.meity.gov.in/static/uploads/2026/10/7773bbbcfda87d4575f8e1c4533d2bfc.pdf).
S.O. 1248(E), 18 March 2021 is the principal order. S.O. 4997(E),
29 October 2025 clauses (iii)–(v) add **Sl. 65 Extended Reality Products**
and permit concurrent standards for this row only until 1 May 2026. Require
**IS/IEC 62368-1:2023** from 1 May 2026 for this project. IS 13252
(Part 1):2010 is superseded for Sl. 65. Do not apply the November 2028
transition for other products to XR.

[MeitY FAQ, 19 October](https://www.meity.gov.in/static/uploads/2026/10/94c3c044a1fd837e373fd6064ccf53f5.pdf)
was superseded by the [30 October 2026 FAQ](https://www.meity.gov.in/static/uploads/2026/10/8c8f6f301ae3f9b6b069d0b382d104b3.pdf).
Question 86(c) covers glasses with an overlay visible through the lenses.
Confirm the AR variant, production site, host, charger and critical components.
For portable sealed secondary lithium cells and packs obtain and match the
applicable BIS registrations before integration under **Sl. 20,
IS 16046 (Part 2):2018**. The principal schedule identifies Sl. 47 as
keyboards. It is not the battery row. Keep transport testing separate.

## CMVR and retention

Use a non-invasive suction or magnetic base, D5 key, independent structural
tether and removable fused accessory plug. No permanent wiring modifications.
Reject installations obstructing sightlines, controls, airbags or pedestrian
clearances. Check Rule 100, external projections, alteration, local fitment
and accessory classification with a competent authority for each vehicle.
Removability alone confers no exemption. See the [retention plan](../../hardware/mechanical/pod_tether_retention_spec.yaml).

## DPDP Act 2023 and Rules 2025

[Act commencement, G.S.R. 843(E)](https://www.meity.gov.in/static/uploads/2025/11/c56ceae6c383460ca69577428d36828b.pdf)
and [Rules, G.S.R. 846(E)](https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf)
are dated 13 November 2025 with electronic publication identifiers dated
14 November. Rule 1(4) specifies 18 months after publication for rules 3,
5–16, 22 and 23. Use **13 May 2027** as the conservative implementation
deadline for the main fiduciary duties. Confirm computation of the actual legal
date, corrections and phased provisions with counsel. Apply safeguards now.

* Before recording, show a standalone plain-language notice in the driver's
  chosen language. Itemise the data, purposes, processors, storage and
  consequences, with working links to withdraw, exercise rights, complain and
  contact the fiduciary. Record separate affirmative choices. A driver's
  permission alone cannot clear bystanders, children or third-party rights.
* The independently pinned capture plan carries a privacy receipt. See
  [the schema check](../../datasets/commercial/fleet_privacy.py) and
  [fixture](../../tests/test_day1.py). Keep the underlying notice and
  receipt locally, independently match both digests and recheck withdrawal
  before every use. No raw uploads. Run automated masking and blur on all
  reviewed face and plate regions offline. Missing reviews block ingestion.
  A human must verify coverage, incidental identifiers, labels, processing
  jurisdiction, processor agreements and the exact release independently.
  Neither blur nor a schema establishes irreversible anonymization.
* Enforce the earlier of purpose completion, withdrawal, expiry or the
  project limit of 30 days for capture review. Quarantine on withdrawal,
  revoke access, delete originals, derived copies and processor replicas,
  propagate erasure to backups, review affected models, record completion
  and segregate lawful holds and mandatory security-log retention. Keep
  incident metadata local, encrypted under a separate per-device key with
  separate authority and no images or precise locations. Apply expiry and
  key destruction to frozen records. D4 and IP-011 remain independent vetoes.
* On awareness of breach, record UTC, contain access, preserve minimal
  forensic evidence and involve the privacy lead immediately. Rule 7 requires
  notification **without delay** to affected principals in clear language
  and to the Board. Include scope, timing, likely impact, mitigation, safety
  advice and contact details. Submit details to the Board within **72 hours**
  of awareness unless extended on written request. Include facts, cause,
  harm reduction, identity findings, recurrence controls and notice records.
  Log delivery and follow up. Never wait 72 hours to give initial notice.
