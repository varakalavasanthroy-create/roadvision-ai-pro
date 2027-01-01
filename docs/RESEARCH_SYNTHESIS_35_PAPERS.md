# RoadVision AI Pro · Architecture C research synthesis

**Scope** — The “35 papers” brief has 31 numbered topics covering **40 distinct works**. The crosswalk below counts the 21 PAPER, ten DS and eight REG items in the [Run 8 catalog](RUN_8_CORPUS_CALIBRATION.md), plus the final MoRTH vehicle rule in §04. Subletters separate works in a shared topic. Amendments, device errata and supporting references appear alongside the relevant work.

**Evidence boundary** — This is a design review. A passing simulation can support only `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)`. The [India dossier](compliance/india_regulatory_dossier_2026.md) and [traceability matrix](RTM_V2.csv) govern follow-up. A publication value, operating assumption or proposed check below is never a measured RoadVision result. Recheck the applicable Gazette, product configuration, silicon revision and current supplier advisories at design freeze. The December 2026 search cannot establish that every future filing or variant is covered.

## Decisions that affect the test results

| Question | Engineering decision | How to detect a misleading pass |
|---|---|---|
| Is 58.55 km/h the hydroplaning speed at 32 psi? | The NASA result is **58.55 mph ≈ 94.22 km/h**. The proactive wet-policy trigger at 80% is 75.38 km/h. | Assert the converted speed, units and wet precondition separately. See §21. |
| Can fog or wet-film tests prove all-weather coverage? | Separate visibility, droplet size, two-way rain loss, film loss and radar health. | A received-power deficit must permit inhibition even if the programmed chirp is legal. See §§22–26. |
| Can a depth network restore radar FCW? | Keep relative scene ordering available for research. Suppress unqualified metric TTC. | Inject blocked radar with good monocular segmentation and verify that no metric range is synthesized. See §14. |
| Can a hot-soak run meet the active skin limit? | Require thermal protection and inhibited restart during soak. | An uncooled RC network with positive dissipation cannot maintain a steady temperature below all surrounding heat sinks. See §20. |
| Can a paper authorize training? | Data, labels, model weights and deployment code each need their own rights review. | Archive, evaluation, training and cloud permissions remain distinct. See §§08–14. |

## A · Indian regulations, transport evidence and lab scope

### 01 · REG-001 · Automotive radar

[DoT G.S.R. 468(E), 11 June 2026, rules 3–5 and Schedule](https://egazette.gov.in/WriteReadData/2026/273377.pdf#page=6). Apply the 77–81 GHz band to the occupied spectrum, including tolerances. Maximum bandwidth is 4 GHz. At 1 MHz RBW, integrate the average detector over the emission bandwidth for the 50 dBm mean EIRP limit. The 55 dBm peak limit uses the peak detector without integration. Screen unwanted emissions against −30 dBm/MHz. Preserve equipment type approval evidence or the documented published-type exception under rule 4(3). The [ETA form](../validation/eol/wpc_eta_schedule.json) has 30 numbered entries including A1–4, B5–20 and C21–30.

**S11** — Check both edges in [the radar model](../pod/radar_fmcw.py) and [MATLAB](../sim/matlab_twin/rv4_radar.m). Reject 76.5 GHz even though the silicon can tune there. For a linear sweep, `B = |slope| × ramp duration` and ideal range resolution `ΔR = c/(2B)`. The programmed spans in the dossier give 0.568 m for 264 MHz and 0.179 m for 836 MHz. For the actual [profile inputs](../config/radar_profiles/), replace the ramp time by the sampled interval N/Fs. The 512 samples at 30 MS/s and 11 MHz/µs give 187.73 MHz and 0.798 m. The urban 256 at 24 MS/s and 44 MHz/µs give 469.33 MHz and 0.319 m. Use these latter values in the twin. A 0.0375 m full-band claim would overstate resolution. The chamber must include the antenna, enclosure, offsets and spurs.

### 02 · REG-002 · Cabin wireless

[DoT G.S.R. 47(E), 20 January 2026, rule 5(2)](https://egazette.gov.in/WriteReadData/2026/269488.pdf#page=7). Indoor operation is prohibited on land vehicles and boats. The aircraft exception concerns flight above 10,000 ft. The indoor limits are 30 dBm EIRP and 11 dBm/MHz PSD. Very-low-power limits are 14 dBm and 1 dBm/MHz. Neither category is enabled in Architecture C.

**S10** — [Transport](../protocol/link_transport.py) and [Gate 2V](../virtual_gates/gate2v_pod_radio.py) must reject any occupied interval overlapping 5925–6425 MHz, including recovery attempts. Pin qualified 5 GHz channels and fall back to BLE only while observation age and capacity allow it. Replay a late duplicate after withdrawal. A fresh bearer must never revive a stale hazard.

### 03 · REG-003 · Separate registration by product function

[BIS Reg/2026/G-01, 13 August, clause 4](https://www.crsbis.in/BIS/app_srv/tdc/gl/docs/Guidance_on_product_categories_under_Compulsory_Registration_Scheme_%28CRS%29.pdf), [consolidated MeitY order](https://www.meity.gov.in/static/uploads/2026/10/7773bbbcfda87d4575f8e1c4533d2bfc.pdf) and [30 October FAQ 86](https://www.meity.gov.in/static/uploads/2026/10/8c8f6f301ae3f9b6b069d0b382d104b3.pdf). Separate product names require separate licences. Distinguish audio glasses, still camera, video camera and through-lens AR overlay. Route the AR product to Extended Reality Products → AR Glasses, Sl. 65, IS/IEC 62368-1:2023 from 1 May 2026. Check the lithium cell and pack separately under Sl. 20, IS 16046 (Part 2):2018.

**S01** — A display disabled after dark remains physically present. Keep a distinct audio-only product filing and check each variant, host and factory against [the SRS](SRS_ARCHITECTURE_C.md).

### 04 · Vehicle functions and the fleet boundary

[MoRTH G.S.R. 834(E), 11 November 2025, p. 6](https://egazette.gov.in/WriteReadData/2025/267610.pdf#page=6), read with the [corrigendum, p. 2](https://egazette.gov.in/WriteReadData/2025/268009.pdf#page=2), supersedes reliance on the draft 184(E). Use the corrected vehicle classes, exceptions and new-model versus all-model dates. The corrected AEBS provision for M2/M3/N2/N3 specifies 1 January and 1 October 2027 respectively.

| Fleet function | RoadVision observable | Evidence still needed |
|---|---|---|
| AIS-162 emergency braking | FCW timestamp and driver advisory | Vehicle braking intervention and homologation remain outside the advisory device. |
| AIS-184 drowsiness | Quality and dropout of brow motion | No eyelid or gaze inference from an outward-facing camera. |
| AIS-186 blind spot, AIS-187 moving off | VRU range and azimuth inside validated coverage | Test side and close-in blind zones separately. |
| AIS-188 lane departure | Lane quality, speed and suppression | Missing markings inhibit the advisory. No steering control. |

Tie **S05, S09** to [fleet scope](DAY1_FLEET.md) and the RTM. Vehicle obligations cannot be fulfilled by a telemetry field alone.

### 05 · REG-004 · National crash baseline

MoRTH, *Road Accidents in India 2024*, `1781177676_V1gUW8tJWT.pdf`, PDF pp. 28, 34–35, [local evidence reference](REGULATORY_INDIA.md). CY 2024 recorded **4,87,707 crashes, 1,77,175 deaths and 4,71,441 injured people**. Use these as national context for **S01, S03 and S05**. Evaluating the device requires exposure denominators such as kilometres and eligible encounters. National totals cannot estimate device efficacy.

### 06 · REG-005 · Historical strata and geofences

MoRTH, *Annual Report 2024–2025*, `1755600919_Annual-Report-English-with-Cover.pdf`, PDF pp. 17, 76 and 84. The two-wheeler and pedestrian shares are **2022 deaths**, 44.5% + 19.5% = 64.0%. The same year has 71.2% of deaths attributed to overspeeding. The 13,795 NH blackspots identified for rectification by 2024–25 are a separate inventory. Never multiply those historical shares by §05 totals as measured CY 2024 counts.

**S05, S12** — A geofence needs a dated, approved segment map, direction and valid GNSS. Disable it on uncertain localization. Retain only [reviewed incident categories](incident_context.schema.json) and coarse context. Crosswalk field meanings with eDAR/iRAD before interchange. Electronic monitoring under G.S.R. 575(E) and AIS-100/140/145 applicability need independent review. No automatic transmission or raw incident footage. Apply the [DPDP controls](compliance/india_regulatory_dossier_2026.md) before collection.

### 07 · Deployment context, programme leads and labs

* **07a · REG-007** — [NITI Aayog, Transport sectoral scenarios, vol. 3](https://www.niti.gov.in/sites/default/files/2026-02/Scenarios-Towards-Viksit-Bharat-and-Net-Zero-Sectoral-Insights-Transport.pdf). Keep fleet mix and electrification as scenario axes. Test different accessory supplies and installation geometry in **S08**. Projections do not establish sensor reliability.
* **07b · REG-008** — [Startup India, June 2026 playbook](https://www.startupindia.gov.in/content/dam/startupindia/homebanners/Startup-Schemes-Playbook-June-2026.pdf). Route prototype and validation leads NIDHI-PRAYAS 2.0, SISFS and SAMRIDH to RV-02. Route C2S, NM-ICPS and SIPP to RV-15 for silicon, cyber-physical systems and IP review. Verify live calls, applicant eligibility and IP conditions separately.
* **07c · REG-006** — ICAT Manesar, `facilities_1-1.pdf`. The local catalog identifies an image-only scan. Treat the cited 1,000 kgf shaker, −60 to +200 °C combination, salt spray, dust, xenon and IP55/65 capabilities as leads requiring confirmation by the lab. Record fixture mass, applicable frequency and thermal limits, water exposure and accreditation under RV-23 in [validation](VALIDATION_5GATES.md). Spray ratings cannot prove immersion at IP67.

## B · Perception under adverse conditions

For **S01–S06** score held-out capture groups, match predictions to ground truth one-to-one, and log false positives on unlabeled backgrounds separately from known clean negatives. For a fixed confidence and IoU, `recall = TP/(TP+FN)` and `precision = TP/(TP+FP)`. Report undefined denominators explicitly. A class with no real labels cannot receive a recall pass. Keep ThirdEye evaluation-only, IndiaScene365 quarantined and all seven local ZIPs off the cloud. [Dataset audit](DATASET_PROVENANCE_AUDIT.md).

### 08 · PAPER-017 · Road damage

[Arya et al., RDD2022, v1, p. 4 and class tables](https://arxiv.org/abs/2209.08538v1). India contributes 7,706 train + 1,959 test = **9,665 images**. The 6,831 training annotations partition as 3,187 D40 potholes, 2,021 D20 alligator cracks, 1,555 D00 longitudinal and 68 D10 transverse. These counts describe annotations, so treating them as independent positive images would bias sampling.

**S06** — Use separate D40 and D20 outputs to prevent fissures becoming imminent collision alerts. Water reflections can hide cavities, and a vertical IMU impulse arrives after the encounter. Apply the visual speed and heavy-rain veto in [Gate 3V](../virtual_gates/gate3v_human_factors.py). The [original dataset](https://doi.org/10.6084/m9.figshare.21431547), its mirrors and [relabel](https://doi.org/10.17632/27c8pwsd6v.5) remain subject to IP-011. Keep `21431547.zip` at `PENDING_LOCAL_PROVENANCE_AUDIT`. Exercise [the head](../ml/training/surface_v4.py) with approved synthetic examples only.

### 09 · PAPER-019 · RoadscapesQA

[Iyer et al., RoadscapesQA, v1, pp. 1–2](https://arxiv.org/abs/2602.12877v1). Roughly 9,000 monocular frames span southern Indian urban and rural roads. Windshield reflections, camera jitter and night lighting can make confident scene labels unreliable. Visual question answering and automatically expanded labels do not supply validated detection boxes.

**S01, S04, S05** — Stratify replay by illumination, reflections and motion. Measure unmatched alerts per reviewed frame and persistence across consecutive frames. Require image and annotation rights plus capture-group IDs before enabling a reader. No model-training or cloud clearance inferred.

### 10 · PAPER-018 · GLARE

[Gray et al., GLARE, v2, p. 1](https://arxiv.org/abs/2209.08716v2) and [project repository](https://github.com/NicholasCG/GLARE_Dataset). The authors report 2,157 traffic-sign images from 33 videos. Average AP over IoU 0.50–0.95 changes from 19.4 to 42.3 under the reported training conditions. Keep correlated video frames together. The sign result cannot predict a pedestrian gain.

**S04** — Vary direct sun position, saturation, bloom radius and exposure recovery on authorized synthetic frames. Test real signs, bright clutter without signs and a small pedestrian crossing the glare patch separately. Compare recall and false alerts at the same operating point. Dataset reuse remains unapproved.

### 11 · PAPER-020 · Reward-guided deraining

[Chen et al., CVPR 2026, RGSUD, pp. 1–4](https://openaccess.thecvf.com/content/CVPR2026/papers/Chen_Unpaired_Image_Deraining_Using_Reward-Guided_Self-Reinforcement_Strategy_CVPR_2026_paper.pdf). The method ranks intermediate restorations using visual quality feedback, detaches selected rewards from gradient flow and reuses them for self-reinforcement with degradation estimation.

**S03** — In an offline study, retain original and candidate frame IDs, quality and object-level deltas. Reject a visually pleasing restoration that deletes thin spokes or small pedestrians, changes edges near a sign or inserts a hazard. Keep the original paired split intact. The repository may study this recipe independently of the authors' code and weights. No synthesized roadway display or online deraining dependency.

### 12 · PAPER-016 · ACDC

[Sakaridis et al., ACDC, v5](https://arxiv.org/abs/2104.13395v5) pairs 4,006 adverse scenes across fog, night, rain and snow with normal-condition correspondences and invalid-region masks. Respect the [non-commercial research terms](https://acdc.vision.ee.ethz.ch/license). Keep both views of a place in the same group and exclude restricted data from commercial processing.

**S02, S03** — For a validation-only mask check define eligibility before prediction. Report `TP_valid/(TP_valid+FN_valid)`, excluded support and any cross-boundary objects. Fully uncertain regions cannot supply clean negatives. A score on the valid subset alone can conceal nearly complete abstention. Use [the weather evaluator](../validation/weather_v4.py) with synthetic mask fixtures.

### 13 · PAPER-003 · Fusion under asymmetric degradation

[Bijelic et al., CVPR 2020, pp. 5–6](https://openaccess.thecvf.com/content_CVPR_2020/papers/Bijelic_Seeing_Through_Fog_Without_Seeing_Fog_Deep_Multimodal_Sensor_Fusion_CVPR_2020_paper.pdf#page=6) use local measurement entropy to inform feature fusion. For normalized histogram frequencies, `H = −Σ pᵢ log₂(pᵢ)` over nonzero bins. The study uses 16 × 16 pixel neighborhoods. RoadVision must normalize modalities consistently, register their timestamps and mask unavailable inputs before combining features.

**S02, S04, S11** — [Camera health and fusion](../pod/vision_entropy.py) should distinguish flat glare, genuine night darkness and high-entropy noise using exposure, clipping and temporal evidence. A global grayscale score alone cannot reproduce the paper’s learned fusion. Assert radar-only operation on optical failure, reject blocked radar and inhibit on dual loss. Keep original datasets outside training.

### 14 · PAPER-015 · Depth Anything V2

[Yang et al., NeurIPS 2024, v2](https://arxiv.org/abs/2406.09414v2) and [authors’ variant terms](https://github.com/DepthAnything/Depth-Anything-V2#license). The Small relative model has about 25M parameters. The paper’s V100 timing is specific to its inference setup. Only the Apache-2.0 Small variant is a candidate under D4, subject to exact artifact and lineage checks. [Metric fine-tuning](https://github.com/DepthAnything/Depth-Anything-V2/tree/main/metric_depth) is a separate release.

**S03, S11** — Compare stable depth ordering against healthy radar under glare, reflections and glass. Under blockage, an unknown scale and shift permit many possible metric distances for the same relative map. Preserve `relative_cue_only` in [perception](../pod/perception/). Withhold metric FCW and log the blockage. A scale fit on the evaluation route would leak ground truth.

## C · Optics, pupil feedback and human factors

### 15 · PAPER-007 · Out-of-focus light leakage

[Hu et al., Smart Dimming Sunglasses for Photophobia, v4, eqs. 6–8 and p. 8](https://arxiv.org/abs/2304.07013v4). The eye-camera image is a convolution of the mask with a normalized disk, `h(ρ) = 1/(πr²)` for `ρ ≤ r`, zero outside. In the large-distance limit `r ≈ a/2`, so a 3.8 mm pupil gives 1.9 mm radius. Spatial expansion and Gaussian edge smoothing are image-scale dependent. A 21-pixel setting cannot be transferred without the original magnification. The reported panel transmits 21% after power-on and 10% with polarizer.

**S01** — In [Gate 1V](../virtual_gates/gate1v_optics_heat.py), test boundary leakage with a unit-energy kernel, calibrate mm per pixel, and count all energized glyph pixels within 5°. Both reported transmission values fail even a 75% screening floor. Retain Architecture C’s ≥85% VLT requirement and passive optical path. Enlarging a glare mask can obscure another road user.

### 16 · PAPER-004 · Night tint and glare

[Hwang, Tuccar-Burak and Peli, JAMA Ophthalmology, 2019](https://doi.org/10.1001/jamaophthalmol.2019.2893). The local PDF is the supplement. The trial found no statistically significant improvement in pedestrian detection with yellow lenses versus clear lenses, including under headlight glare. The adverse glare effect in older participants warrants age-stratified testing. A null finding cannot prove exactly zero effect for every driver.

**S01** — Require zero intentional yellow-filter bias and retain the night tint exclusion in the SRS. Record glare and no-glare paired response times with verified lens transmission. Do not use tint as a substitute for an inhibited unsafe display.

### 17 · PAPER-013 · Apparent brightness

[Rutz et al., retinal-scan AR, v1, eqs. 14–17](https://arxiv.org/abs/2412.00831v1). Their ratio is `ACR_RS = L_RS/(τ_C × L_A)` with combiner transmittance τ_C, ambient luminance L_A and display luminance at the eye L_RS. For fixed admitted display flux, pupil area scales as D² and equivalent luminance scales as 1/D². The 521 nm experiment used pupils in the 2.5–4.0 mm range. Converting headlamp candela to illuminance also requires range and angle, `E = I cos θ / d²` in the point-source limit.

**S01, S04** — Flag extrapolations to 5–6.5 mm night pupils, a 525 nm waveguide and near-zero ambient luminance. Require calibrated eye-box measurements before predicting readability. Follow the [Z100 Model 515 manual, p. 6](https://vuzix-website.s3.amazonaws.com/files/Content/developer-resources/User+Manuals/UltraliteUserManual--Z100.pdf#page=6). Exclude this fixture from twilight and night driving. Test audio-only fallback independently of wearing the fixture. For an eligible future display, apply the 5–15 nit night window after derating and blank on underflow.

### 18 · PAPER-014 · Laser feedback interferometry

[Meyer, Schlebusch and Kasneci, 2022](https://doi.org/10.1145/3530881) report 1.62° gaze accuracy in their retinal projection prototype. Ambient robustness does not guarantee tracking through every prescription insert or alignment offset.

**S01, S09** — A Gen-2 research interface would carry monotonic sample time, eye identity by side only, pupil diameter in mm, estimated uncertainty, validity and calibration epoch. Reject occlusion, stale measurements, remounts and unsupported pupil ranges. Disable adaptive brightness when invalid and preserve the fixed foveal exclusion. D6 brow motion only describes head motion. Retain no raw eye imagery in telemetry.

### 19 · PAPER-021 · Warning urgency and distraction

[Campbell et al., DOT HS 812 360, chapters 4, 6 and 7](https://www.nhtsa.gov/sites/nhtsa.gov/files/documents/812360_humanfactorsdesignguidance.pdf). Use staged urgency, limit display clutter and pair critical warnings with a distinguishable auditory cue. The flashing guidance on printed pp. 6-12–6-13 supports the project’s 3–4 Hz urgent window. Treat two-second glance guidance as context, without relaxing [the G3 protocol](G3_HFE_PREREGISTERED_PROTOCOL.md).

**S01, S04, S05** — Check periodicity from successive rising edges, avoid counting both edges, and verify chime availability when the visual path is inhibited. Preserve mean glance <1.0 s, maximum <1.5 s and paired improvement ≥250 ms as project endpoints. [Gate 3V](../virtual_gates/gate3v_human_factors.py) exercises the harness. Simulated reactions cannot establish driver acceptance.

## D · Thermal, traction, fog, thermal cameras and radar loss

### 20 · PAPER-008 · Dual-temple heat paths

[Matsuhashi, Kanamoto and Kurokawa, Sensors 20, 1446, 2020](https://doi.org/10.3390/s20051446). Their model compares separate changes to ear-region temperature rise. Splitting dissipation between sides reduced it by 51.4%, moving high-power devices away from the ear by 11.1%, and combining low-conductivity temples and tips with high-conductivity rims by 65.3% relative to all-high-conductivity materials. The comparisons have different controls. Neither summing nor multiplying the reductions predicts the assembled product.

**S07** — [Bilateral thermal solver](../sim/matlab_twin/rv4_temples.m) and [Gate 1V](../virtual_gates/gate1v_optics_heat.py). For each node use `Cᵢ dTᵢ/dt = Pᵢ + Q_solar,i + Σⱼ (Tⱼ−Tᵢ)/Rᵢⱼ`, `R = length/(k × area)` and `C = mass × specific heat`. Bound the hotter temple with uncertainty. A separate steady-state screen gives `38 + 0.5625 × 4.8 + 0.3 = 41.0 °C`. This screen has no additional solar headroom. Preserve preventive derating and the [firmware](../glasses/firmware_c/src/thermal_guard.c) thresholds of 41.5, 42.3 and 43.0 °C. The paper discusses injury risk even at 43 °C. It supplies no guaranteed safe exposure duration. At 48 °C cabin or 85 °C storage, test shutdown, latch and recovery rather than assuming active cooling.

### 21 · PAPER-012 · Dynamic hydroplaning and warning range

[Horne and Dreher, NASA TN D-2056, 1963, printed p. 5, eq. 5](https://ntrs.nasa.gov/citations/19640000612). The pressure correlation is `Vp_mph = 10.35 √p_psi`. [The unit conversion used by fusion](../sim/physics/geometry_ssd.py) multiplies by **1.609344** for km/h. At 32 psi the result is 94.2246 km/h. Tire construction, tread state, water depth and pavement drainage limit transfer to a specific vehicle.

**S03** — The RoadVision margin is an engineering rule. Add zero lead in dry conditions or at `v ≤ 0.8 Vp`. Above that threshold on a wet road, add 0.8 s. When pressure is unavailable, use 1.0 s for a moving vehicle on a wet road, as specified by the [wet lead policy](../sim/physics/geometry_ssd.py). The tire model does not prescribe this margin. Reject nonpositive or nonfinite tire pressure.

| Flat wet road, μ = 0.35 | Added lead at 32 psi | Stopping distance | Interpretation |
|---|---:|---:|---|
| 80 km/h | 0.800 s | 130.16 m | First eligible return at 150 m gives 148.89 m after a 50 ms lock and 18.73 m nominal reserve. |
| 95 km/h | 0.800 s | 170.58 m | Required distance exceeds the 150 m qualified radar limit. Flag the operating-domain exceedance. |

These are calculations from `SSD = u × (2.5 + 0.12) + u²/(2 × 9.80665 × μ)` for speed u in m/s, constant deceleration and a stationary target. Keep timing origins explicit. The extra lead cannot recover missing range or create an earlier lock. At 40 Hz, three independent frames take two frame intervals. A 20 Hz comparison takes 100 ms.

### 22 · Thermal imaging through fog and glass

* **22a · PAPER-005** — [Jobert et al., Windshield Integration of Thermal and Color Fusion, 2024](https://arxiv.org/abs/2410.04928v1). Very low illuminance constrains visible-camera performance. Ordinary windshield glazing attenuates the 8–14 µm band. A compatible insert or exterior window needs measured spectral transmission, defrost, sealing and optical alignment. Use a sub-0.2 lux, 60 km/h run as a study case, without inferring an AEB result for an advisory product.
* **22b · PAPER-006** — [Rivera Velázquez et al., J. Imaging 8, 306, pp. 21–25](https://doi.org/10.3390/jimaging8110306). At the study’s approximately 90% pedestrian detection criterion the visibility thresholds differ by camera. The reported 18° angle of view reaches 13 m MOR and the 30° unit 14 m. MOR measures atmospheric visibility. Camera-to-target distance is a separate variable. Preserve that distinction in **S02**. At 13 m, crediting both cameras would overstate evidence.

### 23 · Candidate LWIR hardware

* **23a · DS-006** — [Teledyne FLIR Boson](https://www.oem.flir.com/products/boson/). Compare 320 and 640 cores with a 24–32° horizontal field of view and 30–60 Hz operating mode for a future exterior pod. Verify lens, grade, NETD, power including startup and shutter events, frame-rate restrictions and thermal integration for the exact part. A 600 mW budget and a sub-40 mK target require a matched part record before use. They are not guaranteed across the family.
* **23b · DS-007** — [Teledyne FLIR Lepton](https://www.oem.flir.com/products/lepton/), local 3/3.5 sheet. For 160 × 120, 57° and 8.7 unique frames/s the horizontal sampling is about 0.356° per pixel. At 40 km/h a vehicle travels 1.28 m per frame, and two intervals consume about 230 ms. Exclude this path as the primary highway FCW sensor.

**S01, S02** — Compare `object pixels ≈ N_x × 2 atan(w/(2R))/HFOV_rad` for width w at range R, with the same crop, window and lux/MOR strata. This small-angle screening approximation omits distortion, MTF and thermal contrast. Neither camera is an installed or qualified fallback.

### 24 · Visibility and droplet-size distributions

* **24a · PAPER-002** — [Duthon, Colomb and Bernardin, Atmosphere 11, 596](https://doi.org/10.3390/atmos11060596). Small- and medium-droplet populations can differ at the same MOR. For a distribution n of diameters D, estimate extinction with `β(λ) = ∫ Q_ext(λ,D) πD² n(D) dD / 4`. Convert diameters to metres for absolute attenuation. When diameters are in µm, compare dimensionless ratios normalized at a common reference wavelength.
* **24b · PAPER-001** — [Duthon et al., Applied Sciences 9, 2843](https://doi.org/10.3390/app9142843). At a 5% transmission threshold, `β_ref = −ln(0.05)/MOR` and direct transmittance `T(d) = exp(−βd)`. Exclude the 1340–1440 and 1910–1950 nm water-vapor bands in comparisons. The reported small 905 versus 1550 nm extinction difference does not establish equivalent detector performance.

**S02** — Sweep 10–1000 m MOR with both droplet regimes in [optics](../sim/matlab_twin/rv4_optics.m). The twin uses illustrative 1 and 10 µm diameter medians, normalizes to 550 nm and compares the resulting spectral ratios. At 13 m MOR the reference β is approximately 0.2304 m⁻¹. A direct-only model lacks multiple scattering, veiling luminance and headlight backscatter. Check limits as visibility improves and avoid double-counting MOR and DSD extinction.

### 25 · PAPER-011 · Wetting and durability

[Bai et al., Coatings 11, 116, 2021](https://doi.org/10.3390/coatings11020116). Screen for water contact angle above 150° and sliding angle below 10°. Cassie–Baxter wetting gives `cos θ* = f_s(cos θ + 1) − 1` for solid fraction f_s. Wenzel wetting gives `cos θ* = r cos θ` for roughness ratio r. Abrasion and UV exposure can increase pinning. An apparently large static angle can coexist with poor drainage.

**S03, S11** — In the [coupon plan](COATING_VERIFICATION.md) compare new, aged, abraded and contaminated surfaces. The reported AZ31B corrosion-potential shift from −1.577 to −1.526 V cannot be credited to AZ91D or ASA. A 0.5 mm film with 4–8 dB round-trip loss is a **stress input**. Preserve more adverse openEMS cases and measured wet sweeps. A coating contact angle supplies no RF attenuation value. Veto on observed blockage even when a nominal film calculation predicts less loss.

### 26 · Frequency selection and weather loss

* **26a · PAPER-010** — [ETSI TR 104 096 V1.1.1](https://www.etsi.org/deliver/etsi_tr/104000_104099/104096/01.01.01_60/tr_104096v010101p.pdf). Vehicular applications in the 300–400 GHz and 600–700 GHz windows bring passive-service coexistence questions. This report grants no Indian automotive allocation.
* **26b · PAPER-009** — [Liao et al., Electronics 12, 1684](https://doi.org/10.3390/electronics12071684). The 0.1–1 THz analysis is sensitive to droplet scattering, absorption, frequency and path length. Keep THz outside Architecture C and avoid transferring the paper’s loss figures to 77 GHz.

**S03, S11** — Apply [ITU-R P.838-3](https://www.itu.int/rec/R-REC-P.838-3-200503-I/en) at the actual radar frequency and polarization. For rain rate R in mm/h use `γ = k R^α` in dB/km and `L_rain = 2 d_m γ / 1000` dB. At 77 GHz, horizontal polarization and zero elevation, [the propagation model](../sim/physics/atmosphere.py) uses k = 1.1320 and α = 0.7177. At 50 mm/h this gives 3.752 dB over a 200 m round trip. At 100 mm/h it gives 0.03085 dB/m. Add film and spray contributions once per specified path. In the monostatic radar equation `P_rx = P_tx G_tx G_rx λ² σ / ((4π)³ d⁴ L)`, loss L is linear. Convert total dB with `10^(L_dB/10)`. Loss also shortens range, by a factor `10^(−L_dB/40)` at fixed SNR, before clutter and interference are considered.

## E · Silicon and board integration

### 27 · DS-001 · AWR2944 and power sequencing

[TI SWRS273E, February 2026, pp. 1–3 and supply tables](https://www.ti.com/lit/ds/symlink/awr2944.pdf), [SWRZ102C silicon errata](https://www.ti.com/lit/er/swrz102c/swrz102c.pdf) and [LP87745-Q1](https://www.ti.com/lit/ds/symlink/lp87745-q1.pdf). Match the actual silicon revision against the advisory table before release. The 76–81 GHz device has four transmit and four receive channels. Use 13.5 dBm TX and −95 dBc/Hz at 1 MHz offset across the full device band. The narrower 76–77 GHz phase-noise line is irrelevant here. Noise figure is a ratio in dB. Treat the front-page 12 dBm printing as a unit discrepancy and verify the 12 dB model input against the applicable RF test conditions.

**S08, S11** — In [KiCad](../hardware/kicad/) compare the 12 × 12 mm, 0.65 mm pitch package, 1.2 V core and SRAM, 1.8 V clock and I/O and applicable 3.3 V I/O option to the populated design. Distinguish a carrier using a module from an actual BGA breakout. Check PMIC rail configuration, sequence, reset, watchdog and fault output. An unpopulated reference, label or ERC pass cannot prove those nets. Treat the upper 140 °C junction value as grade-dependent. Lockstep-capable R5F, C66x DSP, HWA 2.1, interference detection and security options require explicit firmware configuration. Component safety capability alone cannot demonstrate system ASIL or secure boot.

For **S08**, a capacitor supplying an approximately constant load has idealized reserve `t = η C (V_hi²−V_lo²)/(2 P_load)`. Subtract the ESR step `I × ESR` and account for efficiency and regulator dropout before crediting any hold-up. The 2.8 V, 50 ms crank and 53.60 s reserve are project stimuli and target, respectively. Verify the minimum regulated rail through cold crank, load dump and shutdown. Bench-test current limit, inrush and thermal derating separately.

### 28 · Alternative radar devices

* **28a · DS-004** — [TI IWR6843, Rev. F](https://www.ti.com/lit/ds/symlink/iwr6843.pdf), 60–64 GHz, three TX and four RX. Short-range industrial sensing is a separate integration path. The AWR2944 RF configuration, antenna and permitted band cannot be reused.
* **28b · DS-005** — [Infineon BGT60TR13C](https://www.infineon.com/assets/row/public/documents/30/49/infineon-bgt60tr13c-datasheet-en.pdf), approximately 58–63.5 GHz with one TX and three RX in an antenna-in-package device. A future in-cabin study would require separate coverage, interference and privacy review.

**S11** — Both alternatives fall outside §01. Retain AWR2944 for the exterior application and use [profile verification](../scripts/hardware/validate_radar_profiles.py) on the actual commands. Distinguish a 40 Hz frame cadence from chirp repetition. For a repeating TX, `|v_max| = λ/(4 T_repeat)` and Doppler bin spacing `Δv = λ/(2 N T_repeat)`. Time-multiplexed transmitters extend T_repeat. Consecutive samples from one frame cannot establish D1 confirmation.

### 29 · DS-002 · ICM-42688-P synchronization

[TDK InvenSense document 000347](https://www.invensense.tdk.com/documents/inertial-sensors/datasheet-product-brief/ds-000347-icm-42688-p-datasheet.pdf), local v1.6, electrical tables and external-clock timestamp notes. Gyro noise is 2.8 mdps/√Hz, offset temperature sensitivity ±5 mdps/°C, and acceleration noise 65/65/70 µg/√Hz. For equivalent noise bandwidth B use `σ² = density² × B` in consistent units. A rectangular 100 Hz noise bandwidth gives 0.028 °/s gyro RMS per IMU. Independent sensor variances add for the relative estimate. Thermal bias can be correlated and requires calibration.

**S06, S09** — Verify the input function on the shared INT2/FSYNC/CLKIN pin and the clock source on both boards. With external-clock scaling, `200 × 32.768/32 = 204.8 Hz`. Confirm the configured ODR and FIFO timestamp units, then align both streams to the D6 200 Hz timebase in [time synchronization](../pod/time_sync.py). Decode the correct FIFO format and sign extension before filtering. Resolve rigid transforms and lever arms before subtracting chassis motion from brow motion. During the 11 s remount test, insufficient motion or independent geometry must keep calibration invalid even after the timer expires.

### 30 · DS-003 · MAX-M10S

[u-blox UBX-20035208 R08, 30 January 2026, pp. 4–10](https://content.u-blox.com/sites/default/files/MAX-M10S_DataSheet_UBX-20035208.pdf#page=9). Pin 4 TIMEPULSE connects **internally** through 1 kΩ to pin 18 SAFEBOOT_N, Table 10 note 15. A separately fitted series resistor is a board design choice. Check reset loading, startup low levels, signal edges and timestamp capture. Typical low-power tracking and position accuracy cannot bound synchronization error.

**S05, S09, S12** — Capture the pulse against monotonic time. During loss use `e_ms(t) = e₀_ms + drift_ppm × t_s/1000`. Inhibit dependent fusion before the bound reaches 1 ms. Reject clock steps, require stable reacquisition and never refresh a stale measurement with the transmit timestamp. Geofence availability must reflect position validity separately from the time bound.

### 31 · Compute migration and wearable constraints

| Work | Published capability | Decision and verification |
|---|---|---|
| **31a · DS-010** · [Rockchip RK3588](https://www.rock-chips.com/a/en/products/RK35_Series/2022/0926/1660.html), local datasheet v1.3 | NPU up to 6 TOPS | Compare conversion coverage, memory traffic and sustained power in the exterior pod before migration. |
| **31b · DS-009** · [MediaTek Genio 700](https://genio.mediatek.com/genio-700) | 4 TOPS and a [ten-year programme listing](https://www.mediatek.com/iot-longevity) | Verify the exact SKU and availability horizon. A supplier programme cannot guarantee a particular board’s availability. |
| **31c · DS-008** · [Qualcomm Snapdragon AR1 Gen 1 platform](https://docs.qualcomm.com/doc/87-86507-1/87-86507-1_REV_A_Snapdragon_AR1_Gen_1_Platform_Product_Brief.pdf), local brief Rev. B, linked edition Rev. A | Wi-Fi 7, Bluetooth 5.4 and binocular display options | Reconcile vendor revisions before using display limits. Disable every disallowed radio mode and require measured temple and optical margins. |

**S07, S08, S10** — The [Pi 5 AI HAT+](https://www.raspberrypi.com/products/ai-hat/) Hailo-8L variant advertises 13 TOPS. Compare equivalent precision, sustained end-to-end latency, operator fallbacks, wall power, thermal throttling and dropped packets on the same workload. No measured TOPS-to-FPS conversion or DFC acceptance follows from these briefs. Preserve the low-power glasses boundary.

## Evidence handoff

| Cases | Primary falsification check | Missing physical evidence |
|---|---|---|
| S01–S04 | An optical outage cannot create valid metric depth, hide a confirmed radar threat or authorize night display use. | Headlamp geometry, fog chamber, optical transmission, haze and driver studies |
| S05–S06 | Cut-ins and road defects need independent track history, surface confidence and correctly timed motion. | Instrumented track, calibrated shocks and real lane/road conditions |
| S07–S08 | Heat or rail faults must inhibit output even when the application remains active. | Contact thermometry, MOSFET and photodiode timing, surge and hold-up traces |
| S09–S10 | A stale calibration or duplicate cannot restore a warning. | Remount repeatability, radio coexistence and packet loss on the target |
| S11–S12 | Reject off-band chirps and unverifiable updates. Suppress persistence on consent or redaction failure even with encryption enabled. | Installed RF scan, boot-chain and rollback tests, independent privacy and release review |

Read the [virtual test suite](../scripts/ci/run_virtual_5gate_suite.py) alongside the [validation plan](VALIDATION_5GATES.md). Any missing lab, human, hardware, WPC, BIS or ARAI evidence remains **PHYSICAL_GATE_OPEN**.
