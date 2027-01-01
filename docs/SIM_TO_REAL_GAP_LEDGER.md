# Stage 10A simulation-to-real gap ledger

**SIL_HARNESS_PASS** covers deterministic replay only. The offline adapter makes no CARLA connection. Run `python -m simulation.scenarios.scenario_runner` from the checkout after a clean firmware build. The JSON includes case inputs, truth, injected faults, host configuration digest, actual C outputs and state transitions. Optical measurements remain null. Preserve outputs and their digests with each reviewed revision.

| Gate | Simplification in the trace | Evidence still required |
| --- | --- | --- |
| G1 optics | Numeric luminance and simulated enable delay. A 6000 K source sets a glare flag. | Measure waveguide diffraction rainbows, ghosts, contrast, transmission, Rx variation and physical photodiode response. |
| G2 environment and RF | A calibrated reference loss stands in for a wet radome. Packet faults use deterministic clocks and delays. | Measure real monsoon multipath clutter, spray, droplets, water film, thermal drift, RF coexistence, recovery and sealing in installed configurations. |
| G3 human factors | No driver or perception of the cue is modeled. | Measure real driver glance variability, reaction, lane control, workload and sickness under an approved paired protocol. |
| G4 closed track | Known targets, path assignments, signed speed and synthetic measurement noise. | Instrument misses, identity swaps, occlusion, target reflectivity, stopping surfaces, remount shifts and actionable detection range. |
| G5 passive fleet | Eight scripted classes and four states exclude prevalence and geographic sampling effects. | Compare labeled, authorized passive observations by route, vehicle and weather. Audit privacy, nuisance rates and rare misses. |

The three mode variants map operational consequences to H-01–H-05 and RV-01–RV-10. Mapping RV-06 and RV-10 to a rejected configuration does not establish licensing, patent or regulatory clearance. Speed-breaker scenes exercise lane suppression. ICD-07 now carries separate speed-breaker, D40 and D20 glyphs. Gate 1V checks six desktop surface layouts in addition to 30 companion FCW layouts. Verify mixed-version rejection, optical visibility, sound, 5 GHz loss detection and BLE handoff on hardware (PHYSICAL_GATE_OPEN). Missed-target replay expects silence and records the present target as ground truth. Silence is a detection gap. Qualify detection independently before advancing.

G1 and G2 precede G3. G3 precedes G4, then G5 and independent review. Keep every physical gate open until the relevant sample evidence and review are complete.

## Run 8 visibility and surface boundaries

- **PAPER-001** pp. 15 and 17 identifies water-vapour absorption features at 1340–1440 nm and 1910–1950 nm. Exclude those ranges from comparative atmospheric windows. **PAPER-002** pp. 1 and 5–6 explains how different droplet distributions can share one MOR. The 550 nm proxy models attenuation only.
- **PAPER-003** pp. 7–8 and **PAPER-005** p. 8 motivate cross-modal degradation tests and exterior thermal-window comparisons. **PAPER-006** p. 24 sets a 90% detection criterion. The 18° camera reached that limit at 13 m MOR and the 30° camera at 14 m MOR in the experiment. MOR describes visibility. Camera-to-target distance is a separate variable. No LWIR credit is assigned to the current pod.
- **PAPER-011** p. 8 reports an AZ31B coupon comparison. See the [coating specifications](COATING_VERIFICATION.md) for the AZ91D frame, clear camera window and ASA cover.
- **PAPER-012** PDF p. 9, printed p. 5, equations 4 and 5, gives approximately 9√p knots or 10.35√p statute mph for p in psi. Equation 5 converts to 94.22 km/h at 32 psi. The source discusses runway water depth, tread and tire pressure. The RoadVision stress fixture starts earlier at 58.55 km/h. At this earlier trigger, wet friction changes from 0.35 to 0.32 for sensitivity analysis. Preserve the 150 m range inhibit. Neither threshold is a safe driving speed.
- **PAPER-018** and **PAPER-019** motivate glare, camera jitter and roadside-clutter replay. **PAPER-016** and **PAPER-019** datasets remain restricted to R&D sandbox evaluation pending separate rights review. **PAPER-020** is an offline research reference. Use the measured camera stream for health checks. No restored video enters the live display.
