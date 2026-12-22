# ICD-12 — Mount to calibration controller

| Contract field | Requirement |
| --- | --- |
| Producer | Keyed exterior mount and alignment estimator |
| Consumer | Assistance eligibility controller |
| Units | Mount class ID, attachment generation, yaw and pitch residual in degrees and reference range m |
| Clock domain | Monotonic attachment generation and synchronized pose epoch. |
| Validity flags | Require supported class, keyed registration and independent secondary retention qualified at 120 km/h equivalent. Check both residuals automatically after each remount. Prototype absolute limit ≤0.5° per axis pending Stage 5.5 vehicle-specific path-assignment tests. |
| Failure/inhibition behavior | Removal immediately invalidates prior calibration. Inhibit warnings on generation mismatch, unknown class, missing lock, poor observability or excessive residual. Guide repositioning and repeat alignment before enabling. |
| Version/compatibility policy | 1.0 frozen. Reject unknown major versions and undeclared semantics. Review additive changes against the vectors before enabling them. |
| Traceability | C-04, C-11 · D5, D6 · [RTM](../RTM_V2.csv) |

### Executable golden vectors

Supported keyed mount, retention, current generation verified, yaw and pitch residuals → calibration eligible. Run `python -m pytest tests/test_icd_contracts.py -k ICD-12`. These are interface acceptance examples.

```json
[
  {"input":[true,true,true,0.5,0],"expected":true},
  {"input":[true,true,true,0.51,0],"expected":false},
  {"input":[true,true,false,0,0],"expected":false},
  {"input":[true,false,true,0,0],"expected":false}
]
```
