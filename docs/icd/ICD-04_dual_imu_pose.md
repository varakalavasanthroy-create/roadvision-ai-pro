# ICD-04 — Dual IMU to pose estimator

| Contract field | Requirement |
| --- | --- |
| Producer | Two 200 Hz TDK ICM-42688-P units, glasses front brow and chassis-fixed pod |
| Consumer | Relative pose estimator |
| Units | Right-handed body axes X forward, Y left, Z up. Gyro rad/s, acceleration m/s², lever arm from body origin to sensor in m. Positive yaw left. |
| Clock domain | Common monotonic µs after clock mapping. Align both streams with skew <1 ms, nominal interval 5 ms. |
| Validity flags | Both mounts calibrated, bias corrected, synchronized and current. Rotate measurements into body frames, compensate lever-arm acceleration and derive head orientation relative to chassis. No magnetometer reliance. |
| Failure/inhibition behavior | Suppress dependent functions on stale data, invalid calibration, drift or lost clock agreement. The prototype age limit is 10 ms. Requalify on remount. Independent body turn must not become head motion. |
| Version/compatibility policy | 1.0 frozen. Reject unknown major versions and undeclared semantics. Review additive changes against the vectors before enabling them. |
| Traceability | C-07, C-12 · D6 · [RTM](../RTM_V2.csv) |

### Executable golden vectors

Oldest sample age µs, absolute skew µs, calibration valid → pose eligible. Run `python -m pytest tests/test_icd_contracts.py -k ICD-04`. These are interface acceptance examples.

```json
[
  {"input":[5000,999,true],"expected":true},
  {"input":[10001,0,true],"expected":false},
  {"input":[5000,1000,true],"expected":false},
  {"input":[5000,0,false],"expected":false}
]
```
