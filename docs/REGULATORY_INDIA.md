# India regulatory track

## Section 4.4 applicability review

The references below come from the supplied material and the [approved plan](ROADVISION_AI_PRO_MASTER_PLAN_V2.0.md). They are inputs to an applicability review. Verify the authoritative text, amendment, effective date, product category and testing conditions before relying on any legal conclusion. Record the authority, reviewer, test method, sample, firmware, applicant and approval identifier.

| Domain | Candidate authority or standard | Required verification | Stage |
| --- | --- | --- | --- |
| 77–81 GHz radar | DoT/WPC G.S.R. 468(E) | Follow the Rule 4(3) Schedule below for each applicable type. Verify installed emissions and approval status. | 1.25, 8.5 |
| 5 GHz wireless | G.S.R. 1048(E) | Verify sub-bands, channel widths, vehicle use, conducted power, antenna gain, DFS and transmit-power-control obligations. | 1.25, 6.5 |
| Lower 6 GHz | G.S.R. 47(E) | Confirm legal scope separately. The unconditional project exclusion remains in force. | 6 |
| Multi-radio assembly | WPC ETA and applicable approval route | Test co-located radar, Wi-Fi, BLE and representative antenna configurations. | 8.5, 12 |
| Wearable electronics | BIS CRS, IS 13252 and applicable IS/IEC 62368-1 designation | Lock Extended Reality Products → AR Glasses → AR Glasses. Review control unit, modules, charger and standard edition separately. | 1.25 |
| Rechargeable battery | IS 16046 Part 2 | Match the exact cell, curved pack, protection, enclosure and charger to the required evidence. | 8, 12 |
| Battery transport | UN 38.3 | Check the actual shipping configuration, qualification and documents. | 12 |
| Vehicle supply | ISO 7637-2 and ISO 16750-2 | Confirm the proper editions and test basis for load dump, reported 5a/5b profiles, cold crank, polarity reversal and other transients on 12/24 V platforms. | 8.5 |
| Automotive EMC | AIS-004, CISPR 25 and applicable ISO 11452 methods | Determine aftermarket scope, emissions and immunity methods for the installed pod. | 8.5, G2 |
| Installation and sightline | CMVR, including Rule 100 applicability | Confirm permitted attachment, visibility, external projections and vehicle-specific restrictions independently of eyewear transmission. | 1.25, 5.5 |
| Optical transmission | ISO 12312-1 | Verify scope, applicable edition, night-use and signal recognition provisions. Measure the full assembly. | G1 |
| Photobiological exposure | IEC 62471 | Obtain qualified laboratory classification under the actual viewing geometry, radiance and exposure conditions. | G1 |
| Environmental sealing | IEC 60529 | Document assembled pod IP67 qualification. | G2 |
| Functional safety | ISO 26262 | Establish applicability, item definition, hardware/software hazards, safety concept and independence evidence. | 0.75 onward |
| Safety of the intended functionality (SOTIF) | ISO 21448 | Map performance limits, foreseeable misuse, triggering conditions and residual uncertainty. | 0.75 onward |
| Cybersecurity | ISO/SAE 21434 | Record threat analysis, security requirements, maintenance and recovery evidence. | 0.75 onward |
| AI safety | ISO/PAS 8800 | Assess scope, data assurance and model evidence. | 4 onward |
| Driver monitoring and lane warning | AIS-184 and AIS-188 | Confirm vehicle classes, retrofit applicability and intended product claims. | 1.25 |
| Crash SOS | AIS-140 and applicable telecom requirements | Distinguish local, phone-relayed and cellular variants before approving any external call path. | 1.25 |
| Privacy | India DPDP Act and applicable rules | Verify processing basis, notice, data rights, retention, breach response and responsibilities before fleet collection. | 3, G5 |

The supplied radar screening limits are ≤50 dBm average EIRP, ≤55 dBm peak EIRP, ≤4 GHz emission bandwidth and ≤−30 dBm/MHz unwanted emissions. These limits match REG-001 pp. 6–7. The installed system still needs measurement under the specified detector and bandwidth conditions. A nominal 77–81 GHz sweep uses the entire stated band. Measure occupied spectrum, tolerance, drift and margin before approving a profile. Check the [radar configuration](../pod/radar_fmcw.py) against measured evidence.

For Wi-Fi, exercise interference, dynamic frequency selection (DFS), channel availability checks, disconnection, reconnect and fallback. Do not assume that the entire 5.15–5.875 GHz design range is available under a single operating rule. Keep the Lower 6 GHz exclusion at configuration, firmware and release levels.

## Local reference leads

The following links are inherited screening material. The [local audit](RUN_8_SOURCE_AUDIT.md) identifies the supplied primary texts checked in Run 8. Confirm current applicability independently for each variant. Record decisions by variant and block release on unresolved applicability.

| Reference | Application and evidence |
| --- | --- |
| [DoT G.S.R. 468(E), 11 June 2026](https://www.dot.gov.in/static/uploads/2026/06/d44ff2aec0505d538d9f3d51eba88936.pdf) | Installed short-range radar at 77–81 GHz, ≤4 GHz emission bandwidth, ≤50 dBm average, ≤55 dBm peak and ≤−30 dBm/MHz unwanted emissions with the rule's measurement conditions. Record measured spectra and retain model approval evidence. Shipping a nominal 4 GHz chirp requires a measured margin and assessment of start/end tolerances. |
| [DoT G.S.R. 47(E), 20 January 2026](https://www.dot.gov.in/static/uploads/2026/02/88f0ac8c74eb6f6907934d17d0015ab5.pdf#page=6) | The rules exempt eligible low-power and very-low-power systems under stated conditions and prohibit indoor use on land vehicles. Architecture C conservatively blocks all occupied-band overlap with 5925–6425 MHz in the software policy, including the exterior pod. |
| [DoT G.S.R. 1048(E), 18 October 2018](https://upload.indiacode.nic.in/showfile?actid=AC_CEN_37_58_00003_188513_1523273054156&filename=gsr_1048%28e%29_5_ghz_delicensing_october_2018.pdf&type=rule) | The local SIL allowlist uses 20 MHz channels centered at 5180, 5200, 5220, 5240, 5745, 5765, 5785, 5805 or 5825 MHz. Review conducted power, antenna gain, power density, DFS/TPC where applicable, antenna installation and approval for exactly the selected equipment. Lock the production country code and disable unsupported bands in RF firmware. |
| [BIS Reg/2026/G-01](https://www.crsbis.in/BIS/app_srv/tdc/gl/docs/Guidance_on_product_categories_under_Compulsory_Registration_Scheme_%28CRS%29.pdf) | Apply the AR Glasses filing path below and verify control unit configuration and current standard with the testing lab. Confirm if particular separately supplied modules require their own registration. |
| [IS 16046 (Part 2):2018](https://www.pib.gov.in/PressReleaseIframePage.aspx?PRID=2326978) | Track rechargeable lithium cells and battery evidence for the actual pack/model and applicable CRS scope. Test with the final charger and enclosure configuration. |
| [CMVR Rule 100](https://morth.gov.in/sites/default/files/CMVR-chapter5.pdf#page=23) | Addresses vehicle safety glazing. Discuss mounting/visibility with the test house and treat ≥85% eyewear VLT as a product requirement. |
| [AIS-184 and AIS-188](https://www.araiindia.com/centre-of-excellence/intelligent-vehicle-technology-coe) | Drowsiness/attention warnings and lane departure warnings. Confirm applicability, removal/retrofit scope and each intended vehicle class with ARAI. |
| [MeitY DPDP Rules 2025](https://www.meity.gov.in/documents/act-and-policies/digital-personal-data-protection-rules-2025-gDOxUjMtQWa?pageTitle=Digital-Personal-) | Shadow data requires reviewed notice and consent or other reviewed basis as applicable, role/access controls, redaction quality measurements, retention rules, withdrawal/deletion and a breach response process. Treat redaction failures as suppression events. |

Validate RF, optical and battery requirements against the product sample and
legal classification. Record authority reference, effective date, measurement
report, serial number, applicant and approval owner. The software tests cover
configuration and policy outcomes.

## Run 8 · Source-checked India controls

`REGULATORY_LOCKED` identifies the project configuration. These citations refer to the [local PDF inventory](../research/analysis/corpus_coverage_report.json). Before filing, check amendments, accreditation, model scope and portal status. This review grants no approval.

### BIS product filing

REG-003, BIS Reg/2026/G-01 of 13 Aug 2026, pp. 1–2, clauses 2–4. The overlay visible through the lenses fixes RoadVision's filing path as **Extended Reality Products → AR Glasses → AR Glasses**. The category covers Augmented Reality, Virtual Reality, Mixed Reality Etc.

| Function | Product category | Sub-category | Product name |
| --- | --- | --- | --- |
| Wireless audio | Wireless Earphones and Headphones | Audio Glasses | Audio Glasses |
| Photographs only | Digital Camera | Smart Glasses | Smart Glasses |
| Photographs and video | Video Camera | Smart Glasses | Smart Glasses |
| RoadVision overlay | Extended Reality Products | AR Glasses | AR Glasses |

Clause 4 requires separate licences for each product name. A future audio-only SKU needs its own Audio Glasses filing. Confirm companion equipment scope independently.

### Installed radar

REG-001, G.S.R. 468(E), 11 June 2026, F. No. R-11014/03/2025-NT, pp. 6–9. Rule 4 makes the exemption conditional on non-interference, non-protection and non-exclusivity. Check applicable notified standards or relevant international standards where none have been published. Retain the interference response procedure.

| Parameter | Screen | Method |
| --- | --- | --- |
| Band and emission bandwidth | 77–81 GHz and ≤4 GHz | Include installed tolerances and operating modes |
| Average EIRP | ≤50 dBm | 1 MHz RBW average detector, integrated over total emission bandwidth |
| Peak EIRP | ≤55 dBm | 1 MHz RBW peak detector across entire emission bandwidth without integration |
| Unwanted emissions | ≤−30 dBm/MHz | Record the highest measured result and uncertainty |

Rule 4(3) uses a portal application per equipment type. Its exception refers to a previously approved **similar equipment type** published there. Require documented technical matching, portal reference and independent review before claiming that exception. A BOM match or simulated spectrum alone is insufficient.

### WPC ETA Schedule · Rule 4(3)

The printed numbering is A 1–4, B 5–20 and C 21–30. B has 16 numbered entries. Preserve the subfields under 11 and 26. The [machine-readable form](../validation/eol/wpc_eta_schedule.json) and [local completeness check](../validation/eol/wpc_eta.py) are for preparation only. Use one record per equipment type. No application is submitted by the software.

#### Section A — Details of applicant · p. 8

- [ ] 01 · Name of manufacturing agency applying for equipment type approval
- [ ] 02 · Postal address of manufacturing agency
- [ ] 03 · Name and address of Indian agency applying for the type approval
- [ ] 04 · Name of product and the product identification (model number etc.)

#### Section B — Details of transmitter · p. 8

- [ ] 05 · Frequency range
- [ ] 06 · Number of preset switchable channels
- [ ] 07 · Number of voice/data/television channels (In case of multi-channel equipment)
- [ ] 08 · Tx-Rx channel separation (In case of duplex/multi-channel equipment)
- [ ] 09 · Adjacent channel separation (In case of multi-channel equipment)
- [ ] 10 · Frequency stability
- [ ] 11 · Spurious/harmonic radiations · (a) Carrier suppression (In case of carrier suppressed systems) · (b) Unwanted side band suppression (In case of single side band systems) · (c) 2nd harmonic radiations · (d) 3rd harmonic radiations
- [ ] 12 · Maximum frequency deviation
- [ ] 13 · Mode of emission
- [ ] 14 · Bandwidth of emission
- [ ] 15 · Test tone deviation
- [ ] 16 · Base band frequency (In case of multi-channel equipment)
- [ ] 17 · Type of modulation to be required
- [ ] 18 · Pre-emphasis
- [ ] 19 · Power output (At the input of antenna)
- [ ] 20 · Any other information

#### Section C — Details of receivers · p. 9

- [ ] 21 · Frequency range
- [ ] 22 · Mode of reception
- [ ] 23 · Spurious response of receiver
- [ ] 24 · Sensitivity
- [ ] 25 · Frequency stability
- [ ] 26 · (a) Effective noise temperature · (b) Threshold input level
- [ ] 27 · Intermediate frequency
- [ ] 28 · De-emphasis
- [ ] 29 · Selectivity
- [ ] 30 · Any other particulars

**Declaration** · Signature of the applicant, place and date. Keep the executed original outside version control. Treat the technical checklist separately from the signed unit inspection.

### Spectrum exclusion and fallback

REG-002, G.S.R. 47(E), 20 Jan 2026, F. No. 24-04/2025-UBB, pp. 7–8. An indoor location needs RF-opaque enclosing walls and ceiling or roof, with the specified opening exceptions. Rule 5 expressly excludes indoor use on land vehicles. The indoor and outdoor rows below are reference data only.

| Device class | Maximum PSD | Maximum EIRP | Maximum emission bandwidth | Outside-band limit |
| --- | --- | --- | --- | --- |
| Low power indoor | 11 dBm/MHz | 30 dBm | 320 MHz | −27 dBm/MHz |
| Very low power outdoor | 1 dBm/MHz | 14 dBm | 320 MHz | −27 dBm/MHz |

Rule 6 specifies −20 dB at 1 MHz outside the channel edge, −28 dB at one channel bandwidth from centre and −40 dB at 1.5 bandwidths from centre. Interpolate linearly between breakpoints and maintain at least 40 dB suppression beyond the last point. Retain 1 MHz energy integration at the band edge.

RF-002 blocks any overlap with 5925–6425 MHz across both devices, recovery and updates. Use the non-DFS 5 GHz allowlist under the G.S.R. 1048(E) review, BLE 5.4 or USB-C fallback, subject to the existing capacity and latency checks.

### National baseline and context

REG-004, MoRTH, *Road Accidents in India 2024*, PDF pp. 28 and 34–35, records **4,87,707 accidents**, **1,77,175 fatalities** and **4,71,441 injured** for calendar 2024. REG-005 is the Ministry's separate 2024–25 annual report. Neither establishes product efficacy. REG-006 is a scanned ICAT facilities lead for G4 and Stage 12. Confirm current accreditation and scope. REG-007 is transport context and REG-008 is a programme directory. Neither supports a technical acceptance decision.
