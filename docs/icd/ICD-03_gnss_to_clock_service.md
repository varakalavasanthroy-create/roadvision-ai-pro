# ICD-03 — GNSS to clock service

| Contract field | Requirement |
| --- | --- |
| Producer | u-blox MAX-M10S and hardware 1 PPS capture |
| Consumer | Clock service and synchronized fusion |
| Units | Local and reference edges in µs, initial relative error e0 in ms, drift bound d in ppm and elapsed t in seconds |
| Clock domain | Monotonic common pod epoch. Fit the affine map using consecutive valid 1 PPS edges. Never step an active session clock backwards. |
| Validity flags | Require lock, calibrated worst-case relative drift and e(t) = e0 + d * t / 1000 < 1.0 ms. Check the bound at the time of use. |
| Failure/inhibition behavior | In tunnels, coast only inside the bound. Missing edges must not reset elapsed time. Inhibit at the boundary, on a discontinuity or an invalid drift bound. Reacquire with two consistent successive edges and invalidate evidence from the prior epoch. |
| Version/compatibility policy | 1.0 frozen. Reject unknown major versions and undeclared semantics. Review additive changes against the vectors before enabling them. |
| Traceability | C-07, C-08 · D1, D6 · [RTM](../RTM_V2.csv) |

### Executable golden vectors

e0, d, t → eligible for bounded holdover. Run `python -m pytest tests/test_icd_contracts.py -k ICD-03`. These are interface acceptance examples.

```json
[
  {"input":[0.2,20,39],"expected":true},
  {"input":[0.2,20,40],"expected":false},
  {"input":[0.2,20,41],"expected":false}
]
```
