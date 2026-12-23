# Stage 10A simulation-to-real gap ledger

**SIL_HARNESS_PASS** covers deterministic replay only. The offline adapter makes no CARLA connection. Run `python -m simulation.scenarios.scenario_runner` from the checkout after a clean firmware build. The JSON includes case inputs, truth, injected faults, host configuration digest, actual C outputs and state transitions. Optical measurements remain null. Preserve outputs and their digests with each reviewed revision.

| Gate | Simplification in the trace | Evidence still required |
| --- | --- | --- |
| G1 optics | Numeric luminance and simulated enable delay. A 6000 K source sets a glare flag. | Measure waveguide diffraction rainbows, ghosts, contrast, transmission, Rx variation and physical photodiode response. |
| G2 environment and RF | A calibrated reference loss stands in for a wet radome. Packet faults use deterministic clocks and delays. | Measure real monsoon multipath clutter, spray, droplets, water film, thermal drift, RF coexistence, recovery and sealing in installed configurations. |
| G3 human factors | No driver or perception of the cue is modeled. | Measure real driver glance variability, reaction, lane control, workload and sickness under an approved paired protocol. |
| G4 closed track | Known targets, path assignments, signed speed and synthetic measurement noise. | Instrument misses, identity swaps, occlusion, target reflectivity, stopping surfaces, remount shifts and actionable detection range. |
| G5 passive fleet | Eight scripted classes and four states exclude prevalence and geographic sampling effects. | Compare labeled, authorized passive observations by route, vehicle and weather. Audit privacy, nuisance rates and rare misses. |

The three mode variants map operational consequences to H-01–H-05 and RV-01–RV-10. Mapping RV-06 and RV-10 to a rejected configuration does not establish licensing, patent or regulatory clearance. Speed-breaker scenes exercise lane suppression. ICD-07 has no dedicated speed-breaker glyph. Missed-target replay expects silence and records the present target as ground truth. Silence is a detection gap. Qualify detection independently before advancing.

G1 and G2 precede G3. G3 precedes G4, then G5 and independent review. Keep every physical gate open until the relevant sample evidence and review are complete.
