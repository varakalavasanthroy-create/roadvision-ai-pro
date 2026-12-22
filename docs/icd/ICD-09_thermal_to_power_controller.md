# ICD-09 — Thermal supervision to power controller

| Contract field | Requirement |
| --- | --- |
| Producer | Dual TI TMP112 and preventive thermal model |
| Consumer | Wearable power controller |
| Units | Contact and ambient °C, uncertainty °C, power W and effective resistance K/W |
| Clock domain | Independent local monotonic clock. Validate both samples on each safety tick. |
| Validity flags | Use the hotter calibrated sample. Reject stale, missing or invalid readings and disagreement >8 °C. Derate before 41.0 °C using predicted contact plus uncertainty. At 38 °C include sensor lag and overshoot. |
| Failure/inhibition behavior | 41.5 °C dims once by 50% and forces BLE-only. Blank below 5 nits at night. At 42.3 °C allow only eligible audio below 0.20 W. At 43.0 °C latch shutdown. A 60–75 °C parked soak inhibits restart until verified survival, contact ≤39 °C and ambient ≤38 °C with deliberate reset. These recovery limits require bench validation. |
| Version/compatibility policy | 1.0 frozen. Reject unknown major versions and undeclared semantics. Review additive changes against the vectors before enabling them. |
| Traceability | C-01, C-03, C-05, C-10 · D2 · [RTM](../RTM_V2.csv) |

### Executable golden vectors

Valid left and right readings at entry → emergency mode independent of preventive power limiting. Run `python -m pytest tests/test_icd_contracts.py -k ICD-09`. These are interface acceptance examples.

```json
[
  {"input":[41.5,39],"expected":"ble_dim"},
  {"input":[42.3,40],"expected":"audio"},
  {"input":[43,40],"expected":"off"},
  {"input":[40,29],"expected":"off"},
  {"input":[39,39],"expected":"normal"}
]
```
