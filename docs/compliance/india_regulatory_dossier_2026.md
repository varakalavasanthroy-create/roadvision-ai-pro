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

[11 June 2026, G.S.R. 468(E), rules 3–5 and Schedule, pp. 6–9](https://www.dot.gov.in/static/uploads/2026/06/d44ff2aec0505d538d9f3d51eba88936.pdf#page=6)
provides a conditional licence exemption for short-range automotive radar systems.
Use is non-exclusive, without interference or protection. Apply for equipment
type approval (ETA) under Rule 4(3) for each applicable type or document
existing coverage. For the exception, retain the portal's published approval
for a similar type and an independent comparison to the actual installation.
Check standards under Rule 4(4) and record who will act on interference
directions under Rule 4(5), including any order to stop operation.
Check notified safety requirements and the fallback national or international
standards under [Rule 5, p. 7](https://www.dot.gov.in/static/uploads/2026/06/d44ff2aec0505d538d9f3d51eba88936.pdf#page=7).
Confirm the removable installation, applicant and
variant with WPC. Use the [application schedule](../../validation/eol/wpc_eta_schedule.json)
for A1–4 applicant, B5–20 transmitter and C21–30 receiver, plus declaration.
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

[BIS Reg/2026/G-01, 13 August 2026, paragraphs 2–4](https://www.crsbis.in/BIS/app_srv/tdc/gl/docs/Guidance_on_product_categories_under_Compulsory_Registration_Scheme_%28CRS%29.pdf) requires separate licences for the specified product names. Under [MeitY FAQ 85–86](https://www.meity.gov.in/static/uploads/2026/10/8c8f6f301ae3f9b6b069d0b382d104b3.pdf#page=14) review each functional variant and the exterior camera separately, including whether the camera supports remote video monitoring.

| Glasses as supplied | Filing path and release check |
|---|---|
| Through-lens advisory overlay, with or without camera | Extended Reality Products → AR Glasses → AR Glasses. Retain the AR filing when C-10 or darkness temporarily disables the display. |
| Separate wireless audio model with microphone, speaker and qualifying audio functions | Wireless Earphones and Headphones → Audio Glasses → Audio Glasses. Require a separate licence. Confirm an alert-only design with BIS before assigning this category. |
| Camera glasses without overlay | Smart Glasses under Digital Camera for stills only or Video Camera for photos and video. No substitution for the AR licence. |

### CMVR vehicle obligations

Use the final [MoRTH G.S.R. 834(E), 11 November 2025, pp. 5–6](https://egazette.gov.in/WriteReadData/2025/267610.pdf#page=6) together with [corrigendum G.S.R. 862(E), 21 November 2025, p. 2](https://egazette.gov.in/WriteReadData/2025/268009.pdf#page=2). The earlier G.S.R. 184(E) was a draft. The five rows below apply to **M2, M3, N2 and N3**. Dates are manufacturing thresholds. Check model status, amendments and any subsequent BIS replacement with the vehicle manufacturer and test agency for each application.

| CMVR provision and vehicle function | New models | Later phase | Boundary for RoadVision |
|---|---|---|---|
| 96(12) as corrected · IS 11852:2019 vehicle stability function **and** AIS-162 advanced emergency braking | 1 Jan 2027 | 1 Oct 2027, all models | C-06/C-11 measure FCW timing. No stability or braking actuator. |
| 98(6) · AIS-188 lane departure warning | 1 Oct 2027 | 1 Jan 2028, existing models | C-12 logs eligibility and lane loss. No certified LDWS. |
| 125Q(1) · AIS-184 driver drowsiness and attention warning | 1 Oct 2027 | 1 Jan 2028, existing models | D6 reports head motion only. No qualified driver-state inference. |
| 125Q(2) · AIS-186 blind spot information | 1 Oct 2027 | 1 Jan 2028, existing models | G4 must quantify side blind zones. Frontal tracks confer no side coverage. |
| 125Q(3) · AIS-187 moving off information | 1 Oct 2027 | 1 Jan 2028, existing models | G4 must measure near-field gaps. No accredited moving-off function. |

Corrected Rule 93(1)(B)(i) addresses overall-width measurement for specified equipment, including ADAS sensors with casing, subject to any dimensions in the applicable standards. Obtain a fitment assessment for the actual pod and bracket. This provision alone cannot authorize mounting, establish retrofit duties or approve use on a passenger car. Keep OEM systems intact. Document unsupported functions explicitly in the [fleet record](../DAY1_FLEET.md).

### Accident data and local reporting

The [source inventory](../../research/analysis/corpus_coverage_report.json) records the local editions and SHA-256 digests. Use these distinct denominators when designing S01/S03/S05 exposure.

| Evidence | Interpretation |
|---|---|
| REG-004 · MoRTH, *Road Accidents in India 2024*, PDF pp. 28, 34–35 and Table 4.4. [Lok Sabha question 6401](https://sansad.in/getFile/lsapps/loksabhaquestions/annex/187/AU6401_nGr7Bk.pdf?source=lsapps#page=1) corroborates crashes and deaths. | Calendar 2024 recorded **4,87,707 accidents, 1,77,175 deaths and 4,71,441 injuries**. The sum of pedestrian (36,526), bicycle (4,161) and two-wheeler (81,780) deaths is 122,467, or 69.1% of all deaths. This three-group share is a project calculation. |
| REG-005 · MoRTH, *Annual Report 2024–25*, PDF pp. 17, 76 and 84. See also [MoRTH 2023–24 annual report, PDF p. 83](https://morth.gov.in/backend/documents/uploaded/1755600919_AR-MoRTH_Annual%20Report_2023-24_English.pdf#page=83). | **64.0%** adds two-wheelers (44.5%) and pedestrians (19.5%) among **2022 deaths**. The 71.2% overspeeding share is a separate attribution for 2022. Avoid projecting either percentage onto 2024 counts or adding overlapping groups. |
| [MoRTH, Rajya Sabha question 2008, 17 December 2025](https://sansad.in/getFile/annex/269/AU2008_xBnoNR.pdf?source=pqars#page=1) | **13,795 NH blackspots** identified, with short-term work completed at 12,289. The inventory count supplies no coordinates, directions or current hazard status. |

For a reviewed route, the 50 m match is advisory only. Require map currency, direction, location confidence, visibility and priority checks. Keep live outputs suppressed in G5. Never record coordinates or use proximity to confirm FCW. The [S12 context schema](../incident_context.schema.json) covers weather and coarse proximity only. Keep it separate from the [encrypted incident envelope](../../pod/telemetry/incident.schema.json). Follow the [fleet procedure](../DAY1_FLEET.md#local-incident-review) for human review against [iRAD/eDAR terminology](https://edardemo.parivahan.gov.in/downloads/iRAD_MANUAL_May_2024.pdf#page=13). A braking sample alone cannot establish an accident. No automatic filing, enforcement evidence or transfer is authorized. Review [G.S.R. 575(E) on electronic monitoring](https://morth.gov.in/sites/default/files/notifications_document/GSR%20575%20Electronic%20Monitoring.pdf#page=7) and any AIS-100/140/145 applicability separately with the authority before expanding the product scope.

**NH inventory as reported in FY 2024–25.** Annual Report §2.16 and printed p. 74 record 13,795 identified, 9,525 with short-term measures and 4,777 with permanent rectification. These measures may overlap. The inventory is separate from the CY 2022 and CY 2024 crash totals. No coordinates or counts were seeded into the software.

A reviewed local landmark can raise an advisory within the existing 50 m map radius when the fix is fresh, visibility is adequate and no higher-priority warning is present. Never record coordinates or use the geofence to confirm FCW. The [encrypted JSON schema](../../pod/telemetry/incident.schema.json) carries only an authenticated frozen record. Authorized local review can prefill duration, speed, braking, FCW level and glare for eDAR/iRAD reconciliation. Require human verification of actual event, time, place, case identity and lawful disclosure in the authorized system. The project has no verified government submission API or automatic reporting. A braking sample alone cannot establish an accident.

### Deployment context and programme review

REG-007, [NITI Aayog, *Scenarios Towards Viksit Bharat and Net Zero*, Transport, vol. 3, PDF pp. 69 and 86–89](https://www.niti.gov.in/sites/default/files/2026-02/Scenarios-Towards-Viksit-Bharat-and-Net-Zero-Sectoral-Insights-Transport.pdf#page=69), distinguishes vehicle types and powertrains. For S08 compare authorized combustion and electric hosts across supported car, taxi, bus and freight installations. Record the actual low-voltage supply, converter behaviour, cabin and bracket geometry. Projections supply neither a fleet sampling weight nor evidence that a particular installation is safe.

REG-008, *Startup Schemes Playbook*, June 2026, is indexed by [Startup India](https://www.startupindia.gov.in/) and identified by digest in the source inventory. Use [synthesis §07](../RESEARCH_SYNTHESIS_35_PAPERS.md) for the programme shortlist. These are review leads only.

| Reference | Action before relying on a programme or facility |
|---|---|
| RV-02 | Review NIDHI-PRAYAS 2.0, SISFS and SAMRIDH for prototype or validation support. Preserve the independent C-06 timing trial. |
| RV-15 | Review C2S for chip design, NM-ICPS for cyber-physical systems and SIPP for IP support. Check eligibility, ownership, disclosure terms, supplier licences and D4/IP-011 restrictions. |
| RV-23 | Obtain written confirmation of the CTL scope below. Record the accredited method, configuration, severity and independent witness. |

Verify each live call, eligibility route and obligations independently. No application, award, clearance or new HARA risk ID follows from this directory.

### ICAT Manesar environmental plan · RV-23

REG-006, *ICAT Manesar Component Test Lab (CTL)*, scanned PDF pp. 2–3, lists a 1,000 kgf shaker with a 1 m × 1 m × 1 m chamber (−60 to +200 °C), a separate cyclic temperature/humidity chamber (−40 to +180 °C), dust chamber with IP55/65 references, water and salt spray chambers and an Atlas Ci4000 xenon weathering instrument. Confirm current accreditation, fixtures, simultaneous capability and severity directly with [ICAT](https://icat.in/). Use the [G2 evidence plan](../VALIDATION_5GATES.md).

| Sequence | Collect before and after exposure |
|---|---|
| Combined vibration and thermal cycling | Mount retention, tether, fastener torque, connector continuity, IMU drift and radar extrinsics |
| Dust and spray | Seal condition, moisture, insulation and radar insertion loss. Qualify IP67 immersion separately |
| Salt and Xenon weathering | Corrosion, adhesion, coating wettability, optical transmission and RF loss against dry controls |

Archive specimen ID, calibration, preconditions, exposures and uncertainty. Confirm the exact spray severity independently. The shaker rating is equipment capacity, never an applied test load.
