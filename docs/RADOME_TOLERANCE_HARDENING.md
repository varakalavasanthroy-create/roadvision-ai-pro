# Run 10C • converged dry and wet tolerance screens

**Coupon trials only · PHYSICAL_GATE_OPEN.** For a process capable of
±0.05 mm per layer, compare **1.500 mm ASA / 0.675 mm PTFE** against the
original 0.900 / 0.350 mm dry design. At ±0.10 mm, compare **0.900 /
0.425 mm**. Keep the 1.900 mm nominal air gap and 5 µm siloxane. These
are separate proposals for different processes. No production change.

| ASA / PTFE mm | Tolerance mm | Dry S11 dB | Dry two-way IL dB | 200 µm film two-way IL dB | Wet reduction vs dry design dB |
|---|---:|---:|---:|---:|---:|
| 0.900 / 0.350 | ±0.05 | −14.440 | 0.642 | 22.096 | — |
| 1.500 / 0.675 | ±0.05 | −11.004 | 1.256 | 20.916 | 1.180 |
| 0.900 / 0.350 | ±0.10 | −11.431 | 0.997 | 22.261 | — |
| 0.900 / 0.425 | ±0.10 | −10.294 | 1.202 | 21.985 | 0.276 |

These are separate maxima over the fine-grid normal-incidence samples.
The reductions compare maxima. None establishes a guaranteed improvement
at every frequency or tolerance combination. All remain above 20 dB
with a continuous film. Keep the drainage trials, calibrated SNR
monitor and wet-state FCW inhibition. Antenna loading, adhesive layers,
mechanical strength, ingress and manufacturing capability remain open.

## Sample coverage and selection

Each row sweeps the eight combinations of independent positive and
negative errors in wall, liner and gap. The eight-corner wet maxima, in
table order, were 22.043, 20.916, 22.182 and 21.826 dB. The transfer matrix
also predicted a higher wet loss at nominal wall and minimum liner for
rows 1, 3 and 4. A native check at nominal gap for those points raised
the reported maxima. The unloaded air gap only changes analytical phase.
Neither method bounds the entire continuous tolerance range.

The dry design minimizes worst reflection on the original grid. The wet
search uses a 25 µm pitch from 0.900 to 2.000 mm ASA and 0.125 to
1.275 mm liner. It reserves space for both positive deviations and the
coating inside 2.30 mm. Require dry S11 ≤−10 dB and two-way IL ≤1.5 dB
for nominal and both limits on each layer, at 0° and 15°, both TE/TM and
4/6 µm coating. Minimize worst normal-incidence 0.2 mm wet loss on the
three-level grid at 5 µm coating. The original Run 10 trial at 1.4625 /
0.650 mm missed the ±0.05 mm dry screen at −9.342 dB and 1.612 dB.

| Wet proposal | Worst analytical dry S11 dB | Worst analytical dry IL dB | Worst analytical wet IL dB including tilt |
|---|---:|---:|---:|
| ±0.05 mm | −10.189 | 1.425 | 21.253 |
| ±0.10 mm | −10.167 | 1.236 | 22.420 |

The small dry margins warrant independent material and tilt measurements.
The ±0.10 mm proposal trades over 1 dB of native dry reflection margin
for a modest wet improvement. Retain the dry design as the control.

## Numerical evidence and reproduction

The [initial 32 solves](RADOME_TOLERANCE_CORNERS.jsonl) stopped at 60,000
steps near −73 dB. Those dry records are retained for comparison only.
The [review sweep](RADOME_CONVERGED.jsonl) used Debian openEMS 0.0.35
and CSXCAD 0.6.2. **All 210 solves reached −100 dB**, with the highest
terminal energy at −102.06 dB and the largest step count 150,960.
There are 35 geometry checks × two meshes × empty, dry and wet runs.
Each evidence row includes both grids' native step counts and energies.

The [source implementation](https://github.com/thliebig/openEMS/blob/a9edb66a835673aaa89dabaa2284d6c1adbed343/FDTD/excitation.cpp#L151-L179)
truncates the Gaussian at ±9/(2πfc). Set fc to 9 × 79 GHz / (16.5π)
so the carrier crosses zero at the truncation edges. This reduced the
residual floor without relaxing the energy threshold. This solver version
[updates the stopping ratio periodically](https://github.com/thliebig/openEMS/blob/a9edb66a835673aaa89dabaa2284d6c1adbed343/openems.cpp#L1116-L1167),
so step counts can vary with CPU scheduling. Reject missing terminal
energy, disagreement with final iteration count and the 400,000-step cap.

Run `python -m mechanical.ansys.rf_hfss_openems.harden NEW_DIRECTORY`
with these native bindings. The solver uses one thread per process,
two uniform transverse cells per axis for the TEM mode, PML16, and
25/12.5 µm bulk and 5/2.5 µm surface cells. Compare the 81 frequencies
from 77 to 81 GHz at 50 MHz spacing for both S11 and S21 magnitudes
in dB. Largest grid change was 0.0670 dB and largest fine-grid
transfer-matrix discrepancy was 0.0265 dB rounded up. Both pass the
0.25 dB numerical check. Keep the per-solve logs, probes, spectra and
corners.jsonl. The checked fine.jsonl is generated after validation.
These results do not close HFSS or installed radar release gates.
