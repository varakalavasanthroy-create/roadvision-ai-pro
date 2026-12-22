# Architecture C system requirements

Baseline for the software prototype. All mass, optical, power, mounting and
physical timing entries require representative hardware measurements.

| ID | Requirement | Verification |
| --- | --- | --- |
| C-01 | Complete nominal eyewear ≤44 g, ≤0.65 W active | Precision balance and worst-case electrical burst measurement |
| C-02 | Clear-state VLT ≥85%, haze ≤3%, red Q ≥0.80, other signal Q ≥0.60 | Gate 1 spectrophotometry |
| C-03 | Temple ≤41.0 °C at 38 °C cabin | Dual calibrated contact probes, thermal soak, worn fixture |
| C-04 | Removable exterior pod ≤340 g, IP67, independent secondary retention at 120 km/h | Gate 2 ingress, pull, vibration and aerodynamic tests |
| C-05 | 12 V/24 V protected supply, with reverse polarity, fused current and transient immunity | Gate 2 supply/load-dump tests |
| C-06 | Sensor-to-alert ≤120 ms with sensor capture convention and ≥60 Hz display | Timestamped end-to-end injection plus photodiode |
| C-07 | Delivery <10 ms in the qualified RF envelope, pod PPS-aligned timestamps span <1 ms | Synchronized over-the-air and hardware trigger captures |
| C-08 | Loss or age >150 ms or critical state → binary blank in <15 ms | C 5 ms service model plus HIL pin/photodiode |
| C-09 | ≥6° and ≤10° glyph centers and ≤1° stroke extent, no graphics within 5°, 5–15 nits at night | C rendering coordinates plus measured eyebox and luminance |
| C-10 | ≥41.5 °C 50% dim + BLE preference, ≥42.3 °C audio only, ≥43 °C latched shutdown | Inject measured and open/short TMP112 conditions, scope blank and power-enable lines |
| C-11 | Trajectory FCW needs P(TTC < 4 s) >0.90 and ≥3 consecutive matched closing radar frames | Radar/camera replay, scenario truth and threshold boundary tests |
| C-12 | LDW off <45 km/h, non-imminent FCW off <20 km/h, visual pothole off >45 km/h | Table-driven replay and speed transitions; GPS map is advisory |
| C-13 | Only consented road-facing, redacted imagery with zero raw cabin audio in shadow logging | Detector validation, consent audit and data-flow inspection |
| C-14 | 77–81 GHz bounded occupied spectrum and configured power mask, no 6 GHz Wi-Fi channels | Configuration regression, conducted/radiated RF tests and India equipment approval |

## Modeling decisions

- The 100 m two-way rain regression uses a 100 m target range, for 200 m total propagation. ITU-R P.838-3 horizontal table data at 77 GHz give about 3.76 dB at 50 mm/h. The 2.25 dB figure in the feasibility study uses different coefficients. [ITU-R P.838-3](https://www.itu.int/rec/R-REC-P.838-3-200503-I/en)
- Optical MOR uses a 5% transmission convention. Fog radar retention additionally depends on liquid-water content and temperature. The 50 m dense-fog regression assumes 2.2 µm monodisperse droplets and 293.15 K. Chamber trials need measured liquid-water and droplet distributions. [ITU-R P.840-9](https://www.itu.int/rec/R-REC-P.840-9-202308-I/en)
- Arch C gives 41.12 °C at 38 °C with 0.65 W and 4.8 K/W. C-03 stays open until the physical design meets it. The lumped model implies ≤4.615 K/W at full dissipation or ≤0.625 W at 4.8 K/W. At 45 °C the model requires passive operation and yields 48.12 °C under continuous full load.
- The 450 mm visor and 15 mm spectacle estimates are angular limits derived from pupil diameter and plane distance. The pothole bound uses an ideal planar ground model. The wet SSD example uses 2.5 s reaction time and explicit effective friction for each scenario. The Horne relation is an aviation tire screening model.
- A 4 GHz chirp at 20 Hz provides 3.75 cm theoretical range-bin separation. Hardware ramp, chirp ambiguity, Doppler resolution, measured occupied spectrum and margins require EVM evidence. Nominal fog replay posits a detectable target in the ego path. Retained propagation power alone cannot establish detectability.
- A 4 s alert horizon and an imminent threshold of 2 s are explicit prototype assumptions. Capture scheduling and tracking provide the three independent radar frames. Production 50 Hz heartbeat is an independent cadence from the radar's 20 Hz frames.
- Packet time assumes an already aligned monotonic timebase. The byte CRC addresses accidental corruption. Authenticate both bearers using reviewed platform security, bind the authenticated session to a clock and sequence reset, and isolate the MCU receiver from untrusted peers for deployment.
