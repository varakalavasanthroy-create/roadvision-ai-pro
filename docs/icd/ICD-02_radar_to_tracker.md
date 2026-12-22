# ICD-02 — Radar to tracker

| Contract field | Requirement |
| --- | --- |
| Producer | TI AWR2944 radar DSP |
| Consumer | Pod tracker |
| Units | Range m, azimuth degrees positive right, closing velocity m/s positive approaching, covariance in corresponding squared and cross units. Forward Z, right X, down Y. |
| Clock domain | ICD-03 chirp reference µs. D1 primary qualification candidate 40 Hz, comparison baseline 20 Hz. |
| Validity flags | Positive range, calibrated axes, finite positive-definite measurement covariance, independent frame ID, blocked and ambiguous flags clear. |
| Failure/inhibition behavior | Reject blocked, ambiguous or invalid measurements. Reset closing streak on gaps and inhibit radar-dependent FCW if radar is unavailable. Receding targets never confirm closing. |
| Version/compatibility policy | 1.0 frozen. Reject unknown major versions and undeclared semantics. Review additive changes against the vectors before enabling them. |
| Traceability | C-06, C-11, C-14 · D1 · [RTM](../RTM_V2.csv) |

### Executable golden vectors

Frame rate, matched closing frames, blocked, ambiguous → confirmation span in ms or null. Run `python -m pytest tests/test_icd_contracts.py -k ICD-02`. These are interface acceptance examples.

```json
[
  {"input":[40,3,false,false],"expected":50},
  {"input":[20,3,false,false],"expected":100},
  {"input":[40,3,true,false],"expected":null},
  {"input":[40,3,false,true],"expected":null}
]
```
