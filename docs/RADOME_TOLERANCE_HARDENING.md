# Run 10C dry tolerance study

**Coupon proposal only · PHYSICAL_GATE_OPEN.** Use 0.900 mm ASA, 0.350 mm
unfilled PTFE, 5 µm insulating siloxane and a 1.900 mm air gap for a
comparison coupon. Preserve the production design and the Run 10 wet trial.
Thinner ASA needs independent mechanical, ingress and retention review.
Run 10's 1.4625/0.65 mm trial reached −9.342 dB and 1.612 dB at ±0.05 mm.

| Independent tolerance per layer and gap | Native worst S11 dB | Native worst two-way IL dB | Transfer matrix worst S11 dB | Matrix worst two-way IL dB |
|---|---:|---:|---:|---:|
| ±0.05 mm | −14.4331 | 0.6425 | −14.4076 | 0.6451 |
| ±0.10 mm | −11.4291 | 0.9971 | −11.4138 | 1.0030 |

Both discrete screens are inside S11 ≤−10 dB and two-way IL ≤1.5 dB.
At 0.2 mm water the nominal normal-incidence transfer matrix gives
**21.854 dB** versus 20.703 dB in the prior native trial. The dry margin
comes with a wet penalty. Retain the drainage controls and measured SNR
inhibition. No improved wet detection or process capability is claimed.

## Reproduction and numerical qualification

Run `python -m mechanical.ansys.rf_hfss_openems.harden NEW_DIRECTORY`
with openEMS and CSXCAD Python bindings. Capture stdout and stderr.
The design search minimizes worst S11 among loss-feasible thicknesses at
±0.10 mm, scanning 0.900–1.750 mm walls and 0.150–1.125 mm liners on a
25 µm grid with stack space reserved for both positive errors and coating
within 2.30 mm. The analytical screen combines nominal and both limits per
layer with 0°/15°, TE/TM and 4/6 µm coating. The gap shifts phase only
in the unloaded guide. No antenna loading or adhesive is included.

[Native results](RADOME_TOLERANCE_CORNERS.jsonl) cover eight independent
sign combinations per tolerance. Each row uses a same-grid empty reference
and loaded run with the Run 10 TEM fixture, 16-cell PML, 25 µm bulk grid,
5 µm surface step and nominal 5 µm coat. Each maximum spans 81 frequencies
from 77 to 81 GHz. max_delta_db compares both S-parameters at normal
incidence with the same coating and geometry.

Debian openEMS 0.0.35 and CSXCAD 0.6.2 were available in an isolated
Python 3.11 runtime. **All 32 simulations hit 60,000 steps before the
−100 dB stop** with a residual floor around −73 dB. Largest absolute
difference from the analytical amplitudes was 0.0623 dB. Treat these as
unconverged sensitivity results. Repeat with the Run 10 solver version
and mesh refinement before native sign-off. The college gates stay open.
