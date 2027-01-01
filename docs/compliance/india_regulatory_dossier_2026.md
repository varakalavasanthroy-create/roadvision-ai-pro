# India field-readiness dossier · Architecture C

**PHYSICAL_GATE_OPEN** for every approval, installation, road trial and human test.
The offline check is `python -m tools.verify_india_compliance_gates`. It checks the
three exact command sequences and design inputs. Release remains disabled.
Record the applicant, manufacturer, model, firmware, test configuration, lab,
report number, certificate, validity and independent reviewer before release.

### Submission files

Use [RV-28 WPC](../filings/WPC_ETA_77_81GHZ_GSR468E_CHECKLIST.md),
[RV-27 BIS](../filings/BIS_CRS_WEARABLE_BATTERY_CHECKLIST.md),
[RV-23 ICAT](../filings/ICAT_MANESAR_CTL_TEST_PLAN.md) and
[RV-02 PRAYAS](../filings/NIDHI_PRAYAS_2_0_GRANT_DOSSIER.md).
Applicant signatures, test evidence and decisions remain outstanding.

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

## December 2026 evidence review

Each row below remains **PHYSICAL_GATE_OPEN**. The [software tests](../../tests/test_research_hardware.py) exercise the limits with fixtures. An accepted configuration cannot substitute for ETA, certification, conformity testing or legal review.

### Radio link and radar

* [DoT G.S.R. 47(E), 20 January 2026, Rule 5(2)](https://www.dot.gov.in/static/uploads/2026/02/88f0ac8c74eb6f6907934d17d0015ab5.pdf#page=7) prohibits indoor use on land vehicles including cars and trains. Rule 4 sets the outdoor VLP caps at 14 dBm EIRP and 1 dBm/MHz. RF-002 blocks the entire 5925–6425 MHz range including exterior equipment, recovery and updates. The additional VLP power check never enables a lower-6-GHz channel.
* [G.S.R. 468(E), 11 June 2026](https://www.dot.gov.in/static/uploads/2026/06/d44ff2aec0505d538d9f3d51eba88936.pdf#page=6) supplies the mask above. Compile-time MHz and tenths-of-dB checks supplement Python validation of the original and outgoing sweeps. Keep RF transmission inhibited on the bench. Obtain signed antenna gain, installed spectrum and regional power evidence. Nominal CLI values cannot prove EIRP.
* Primary transport uses approved 20 MHz channels in the 5 GHz band. The fallback target is BLE 5.4. The reference board builds the BLE peripheral role only. [ICD-07](../icd/ICD-07_pod_to_glasses_transport.md) adds the pod Central handoff contract and paired standby fault injection in Python and native C. Verify the controller, central, coexistence and authenticated delivery in hardware. The ICD payload remains 64 bytes plus a separate 32-byte tag. The simulation checks both bearers.

### BIS categories and vehicle applicability

[BIS Reg/2026/G-01, 13 August 2026, paragraphs 2–4](https://drive.google.com/file/d/1F3LZkcb5Kb34jerIPWyetJBeTklbb6yc/view) requires separate licences for the specified product names. Classify wireless audio-only glasses under Wireless Earphones and Headphones. Camera glasses go under Digital Camera for stills or Video Camera for photo and video capability. An overlay visible through the lens is an XR product, including AR Glasses even without a camera. Do not transfer a licence from Audio Glasses or Smart Glasses. Verify Sl. 20 lithium registrations separately under IS 16046 (Part 2):2018.

The [MoRTH notification index](https://morth.gov.in/backend/api/gazettes-notifications?per_page=500) and the [G.S.R. 184(E) draft of 20 March 2025](https://morth.nic.in/backend/old_files/notifications_document/1-GSR%20184%28E%29%20dated%20the%2020th%20March%202025%20reg%20advanced%20driver%20assistance%20systems%20applicable%20to%20MHCVs.pdf) support this engineering crosswalk for commercial vehicle categories M2, M3, N2 and N3. The reported **G.S.R. 834(E), 11 November 2025** remains **PRIMARY_TEXT_PENDING**. The ministry index search did not produce a signed final PDF. [eGazette](https://egazette.gov.in/) requires manual retrieval after the online lookup failed. Search Part II, section 3(i), Ministry of Road Transport and Highways, by number and date. Archive the signed PDF, publication identifier, SHA-256, subsequent amendments and category exceptions. Have the regulatory reviewer compare each commencement provision with the applicable model and date of manufacture before recording any mandate.

**Draft dates only.** For M2, M3, N2 and N3 the March draft proposes 1 April 2026 for new models and 1 October 2026 for all models under the AEBS provision, or existing models for LDWS, DDAWS, BSIS and MOIS. See draft clauses 9, 10 and 12. Effective dates for all five remain unverified. A removable advisory aid cannot be credited as an OEM compliance system.

| AIS reference | Function | RoadVision boundary |
|---|---|---|
| AIS-162 | Advanced emergency braking | FCW advice only. No brake actuation |
| AIS-184 | Driver drowsiness and attention warning | No qualified driver-state monitoring |
| AIS-186 | Blind spot information | No credited side coverage |
| AIS-187 | Moving off information | No credited near-field coverage |
| AIS-188 | Lane departure warning | Advisory cues require independent tests |

### Accident data and local reporting

| Crash year | National counts | Fatality categories and denominator |
|---|---|---|
| CY 2022 | 4,61,312 accidents, 1,68,491 deaths, 4,43,366 injured | Two-wheelers 44.5% plus pedestrians 19.5% = 64.0% of deaths using the published rounded shares. Bicycles are a separate 2.9%. |
| CY 2024 | 4,87,707 accidents, 1,77,175 deaths, 4,71,441 injured | Two-wheelers 81,780 plus pedestrians 36,526 = 1,18,306 (66.8%). Including 4,161 bicycles gives 1,22,467 / 1,77,175 = 69.1%. |

Sources are the [MoRTH Annual Report 2024–25, Road Accidents in India and Appendix 12](https://morth.gov.in/backend/documents/uploaded/1755600919_Annual-Report-English-with-Cover.pdf), [2022 crash report](https://morth.gov.in/backend/documents/uploaded/1755600426_RA_2022_30_Oct.pdf) and [2024 crash report, national totals and Table 4.4](https://morth.gov.in/backend/documents/uploaded/Road%20Accidents%20in%20India%20-%202024.pdf). Use the same categories for comparisons. The 64.0% and 69.1% shares use different definitions.

**NH inventory as reported in FY 2024–25.** Annual Report §2.16 and printed p. 74 record 13,795 identified, 9,525 with short-term measures and 4,777 with permanent rectification. These measures may overlap. The inventory is separate from the CY 2022 and CY 2024 crash totals. No coordinates or counts were seeded into the software.

A reviewed local landmark can raise an advisory within the existing 50 m map radius when the fix is fresh, visibility is adequate and no higher-priority warning is present. Never record coordinates or use the geofence to confirm FCW. The [encrypted JSON schema](../../pod/telemetry/incident.schema.json) carries only an authenticated frozen record. Authorized local review can prefill duration, speed, braking, FCW level and glare for eDAR/iRAD reconciliation. Require human verification of actual event, time, place, case identity and lawful disclosure in the authorized system. The project has no verified government submission API or automatic reporting. A braking sample alone cannot establish an accident.

### ICAT Manesar environmental plan · RV-23

[ICAT Component Test Lab brochure, pp. 2–3](https://drive.google.com/file/d/1kI7kB3r7z6Dh_skNBj6P-KVWeBjP6KMM/view) lists a 1,000 kgf combined shaker with thermal chamber, dust chamber with IP55/65 references, water spray chamber, salt spray chamber and Atlas Ci4000 Xenon Arc Weather-O-Meter. Confirm current accreditation, fixtures, simultaneous chamber capability and severity with the lab.

| Sequence | Collect before and after exposure |
|---|---|
| Combined vibration and thermal cycling | Mount retention, tether, fastener torque, connector continuity, IMU drift and radar extrinsics |
| Dust and spray | Seal condition, moisture, insulation and radar insertion loss. Qualify IP67 immersion separately |
| Salt and Xenon weathering | Corrosion, adhesion, coating wettability, optical transmission and RF loss against dry controls |

Archive specimen ID, calibration, preconditions, exposures and uncertainty. Confirm the exact spray severity independently. The shaker rating is equipment capacity, never an applied test load.
