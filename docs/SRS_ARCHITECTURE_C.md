# Architecture C system requirements

Run 1 reconciles the software prototype with the [approved v2.0 plan](ROADVISION_AI_PRO_MASTER_PLAN_V2.0.md).
See the [traceability matrix](RTM_V2.csv) and [discrepancy register](DISCREPANCY_REGISTER_V2.md).
All mass, optical, power, mounting and physical timing entries require representative hardware measurements.

| ID | Requirement | Verification |
| --- | --- | --- |
| C-01 | Complete nominal eyewear ≤44 g, ≤0.65 W active | Precision balance and worst-case electrical burst measurement |
| C-02 | Clear-state VLT ≥85%, haze ≤3%, red Q ≥0.80, other signal Q ≥0.60 | Gate 1 spectrophotometry |
| C-03 | Preventively derate before 41.5 °C to keep the hottest skin contact ≤41.0 °C at 38 °C cabin ambient including measurement uncertainty, lag and overshoot | Dual calibrated contact probes, thermal soak, worn fixture |
| C-04 | Keyed removable pod ≤340 g, IP67, independent secondary retention at 120 km/h equivalent. Invalidate alignment on removal and inhibit assistance until each remount passes automatic verification | Gate 2 ingress, pull, vibration, remount and aerodynamic tests |
| C-05 | 12 V/24 V protected supply, with reverse polarity, fused current and transient immunity | Gate 2 supply/load-dump tests |
| C-06 | First relevant capture through visible alert including confirmation ≤120 ms, target ≤80 ms, ≥60 Hz display | Timestamped end-to-end injection plus photodiode |
| C-07 | Qualified 5 GHz delivery <8 ms, synchronized fusion timing error <1 ms including the D6 sensor pair when used | Synchronized over-the-air and hardware trigger captures |
| C-08 | Loss or age >150 ms or a critical fault triggers independent hardware disable with software supervision. Optical extinction <15 ms from the trigger | HIL stalled-renderer and processor tests with GPIO and photodiode |
| C-09 | ≥6° and ≤10° glyph centers and ≤1° stroke extent, no graphics within 5°, 5–15 nits at night | C rendering coordinates plus measured eyebox and luminance |
| C-10 | ≥41.5 °C enforce BLE-only and dim once by 50%. Apply the 5–15 nit night window after derating. Blank below 5 nits. ≥42.3 °C audio only at <0.20 W. ≥43 °C latched shutdown | Inject measured and open/short TMP112 conditions, scope blank and power-enable lines |
| C-11 | Trajectory FCW needs P(TTC < adaptive horizon) >0.90 and ≥3 consecutive matched closing radar frames | Radar/camera replay, scenario truth and threshold boundary tests |
| C-12 | LDW off <45 km/h, non-imminent FCW off <20 km/h, visual pothole off >45 km/h | Table-driven replay and speed transitions; GPS map is advisory |
| C-13 | Only consented road-facing, redacted imagery with zero raw cabin audio in shadow logging | Detector validation, consent audit and data-flow inspection |
| C-14 | 77–81 GHz bounded occupied spectrum and configured power mask, no 6 GHz Wi-Fi channels | Configuration regression, conducted/radiated RF tests and India equipment approval |

## Owner-approved decisions

- D1: Qualify faster radar profiles starting at 40 Hz (retaining 3 independent confirmation frames, <=120 ms E2E ceiling, <=80 ms target).
- D2: Independent hardware watchdog + software supervision with direct MicroLED display-enable disable (<15 ms optical extinction).
- D3: YOLOX as Hailo-8L deployment baseline; benchmark RT-DETR and RF-DETR (Nano–Large) on identical hardware/data.
- D4: Use reviewed CARLA and authorized edge-redacted fleet data. Allow [verified public data](RUN_10E.md) only for the six-class detector experiment with an independent registry pin. Keep RDD2022 and N-RDD2024 quarantined under IP-011.
- D5: Keyed mechanical registration + independent secondary retention (120 km/h equivalent) + automatic alignment verification after every remount (invalidate prior alignment on removal).
- D6: Dual 200 Hz TDK ICM-42688-P IMUs — one rigidly on glasses front brow, one on chassis-fixed pod.

Inhibit head-dependent functions on stale samples, invalid alignment or excessive clock uncertainty.
[ICD-04](icd/ICD-04_dual_imu_pose.md) defines axes, lever-arm conventions and suppression. [ICD-03](icd/ICD-03_gnss_to_clock_service.md) bounds holdover at the point of use.

## Modeling decisions

- The 100 m two-way rain regression uses a 100 m target range, for 200 m total propagation. ITU-R P.838-3 horizontal table data at 77 GHz give about 3.76 dB at 50 mm/h. The 2.25 dB figure in the feasibility study uses different coefficients. [ITU-R P.838-3](https://www.itu.int/rec/R-REC-P.838-3-200503-I/en)
- Optical MOR uses a 5% transmission convention. Fog radar retention additionally depends on liquid-water content and temperature. The 50 m dense-fog regression assumes 2.2 µm monodisperse droplets and 293.15 K. Chamber trials need measured liquid-water and droplet distributions. [ITU-R P.840-9](https://www.itu.int/rec/R-REC-P.840-9-202308-I/en)
- Arch C gives 41.12 °C at 38 °C with 0.65 W and 4.8 K/W. C-03 stays open until the physical design meets it. The lumped model implies ≤4.615 K/W at full dissipation or ≤0.625 W at 4.8 K/W. The [Stage 2.5 review](STAGE_2_5_FEASIBILITY_REVIEW.md) applies a preventive cap of 0.5625 W at 38 °C with a provisional 0.2 °C uncertainty and 0.1 °C reserve. Inhibit active use at 45 °C.
- The 450 mm visor and 15 mm spectacle estimates are angular limits derived from pupil diameter and plane distance. The pothole bound uses an ideal planar ground model. The actionable SSD sweep includes 2.5 s reaction and 0.12 s processing with explicit grade and friction. The Horne relation is an aviation tire screening model.
- A 4 GHz sweep provides 3.75 cm theoretical range-bin separation. Hardware ramp, chirp ambiguity, Doppler resolution, measured occupied spectrum and margins require EVM evidence. Nominal fog replay posits a detectable target in the ego path. Retained propagation power alone cannot establish detectability.
- [ICD-06](icd/ICD-06_fusion_to_safety_supervisor.md) uses 4 s as the floor for a speed, friction and grade dependent horizon. The imminent threshold is 2 s. Inhibit FCW when required SSD exceeds qualified radar range. The 20 Hz reference and D1 40 Hz candidate span 100 and 50 ms respectively from first through third observation. [ICD-07](icd/ICD-07_pod_to_glasses_transport.md) specifies a 25 Hz heartbeat plus immediate changes including withdrawals. Four additional events per second give 14.848 kbps application payload. Count authentication, retransmissions and bearer overhead separately.
- Packet time assumes an already aligned monotonic timebase. The byte CRC addresses accidental corruption. Authenticate all bearers using reviewed platform security, bind the authenticated session to a clock and sequence reset, and isolate the MCU receiver from untrusted peers for deployment.

## Field controls from the December 2026 audit

The [source inventory](RUN_8_SOURCE_AUDIT.md), [India dossier](compliance/india_regulatory_dossier_2026.md) and [engineering notes](compliance/research_controls.md) define the evidence boundaries. All five software screens use **VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)**. Preserve D1–D6, the four desktop release vetoes, D4 and IP-011.

| Requirement | Additional acceptance condition |
|---|---|
| C-02, C-03, C-09, C-10 | Require neutral optics with ≥85% VLT. Inhibit Z100 visuals at twilight, night or lost day permit. Test the independent audio path. Preserve D2 under every presentation mode |
| C-04, C-05, C-08 | Treat a rail fault as a latched inhibit. Preserve pending trial state across shutdown. RV-23 exposure testing remains open |
| C-06, C-07, C-14 | Reject invalid sweeps and diagnostic mismatches before use. Invalidate synchronization at ≥1 ms skew. Recheck bearer limits after a change |
| C-11, C-12 | Keep D1 confirmation and the 2 dB veto. Extend the early warning window only with wet evidence. Give FCW and vulnerable road users priority over D20 and D40 |
| C-13 | Only authorized encrypted incident metadata can enter local review. Keep maps and pupil samples out of incident records |

## v4 variant and interface requirements

These requirements refine the existing C identifiers. They leave D1–D6 unchanged. See the [research synthesis](RESEARCH_SYNTHESIS_35_PAPERS.md) §§01–07 and §§15–19. **PHYSICAL_GATE_OPEN** applies to every variant.

* **C-02, C-09, C-10 · S01/S04.** Preserve a passive clear path on power loss and zero intentional yellow tint. Measure the complete Rx stack. Reject 10% or 21% LCD transmission and any 75% screening result below 85%. Check mask leakage with measured magnification, pupil size and offset. No active mask may obscure a pedestrian. The 525 nm waveguide needs its own photometry. A retinal-scan contrast calculation at 521 nm cannot qualify it. Exclude the [Model 515](https://vuzix-website.s3.amazonaws.com/files/Content/developer-resources/User+Manuals/UltraliteUserManual--Z100.pdf#page=6) from twilight and night driving. Test audio separately without wearing that fixture.
* **C-02, C-10 · BIS.** File the overlay under Extended Reality Products → AR Glasses → AR Glasses. A separate qualifying Audio Glasses product needs a separate licence. Thermal audio fallback leaves the AR product classification unchanged. Bind product name, variant, production site, host, cell and pack evidence to the [dossier](compliance/india_regulatory_dossier_2026.md).
* **C-07, C-14 · S10/S11.** Reject operation outside the qualified 77–81 GHz envelope, including a 76.5 GHz start. Compare the installed antenna, radome and all profiles to the G.S.R. 468(E) limits and document Rule 4(3) coverage. Under G.S.R. 47(E) Rule 5(2) and the stricter project exclusion, reject any 5925–6425 MHz overlap on both devices, including recovery and updates. Require authenticated, fresh traffic after fallback. Expired or withdrawn hazards stay suppressed.
* **C-11–C-13 · S05/S09/S12.** Keep the system advisory. No brake, steering, driver-monitoring or certified blind-zone claims. Record the host vehicle category and applicable CMVR provision separately from device capability. Coarse context cannot create a hazard, grant storage permission or trigger a filing. See [fleet custody](DAY1_FLEET.md).

### Gen-2 pupil interface for C-09

The [volatile Pupil fixture](../glasses/optics/night.py) models laser feedback interferometry (LFI) with monotonic `timestamp_us`, `diameter_mm` and `confidence`. It accepts age from 0 to <40,000 µs, diameter 2.5–6.5 mm and confidence 0.90–1.00. Reject nonfinite values and unavailable contrast. Treat diameters above 4 mm as extrapolation from the [retinal-scan comparison](https://arxiv.org/abs/2412.00831v1). No physical emitter is controlled by this calculation.

Before connecting a [Meyer et al.](https://doi.org/10.1145/3530881) style sensor, require eye side, uncertainty in mm, validity, occlusion status and matching calibration epoch in the adapter. These fields remain proposed. Invalidate on refit, remount, wrong eye, stale or future samples, loss of confidence, occlusion or an unqualified range. Disable adaptation, use only a separately qualified fixed output or blank, and preserve the central 5° exclusion, D2 and thermal overrides. Never infer gaze or attention from D6. Keep pupil data volatile and outside the hazard packet, fleet records and incident storage. Require independent exposure, alignment, dropout and Rx testing before human use.
