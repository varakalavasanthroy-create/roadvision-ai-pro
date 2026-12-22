# ICD-05 — Perception to fusion

| Contract field | Requirement |
| --- | --- |
| Producer | Qualified object and lane models |
| Consumer | Fusion and optical health monitor |
| Units | Ontology IN-1, calibrated probability [0,1], capture time µs, observation age µs and image boxes in pixels. |
| Clock domain | ICD-03 exposure midpoint. Keep the original capture timestamp through inference. |
| Validity flags | Require approved model and ontology versions. IN-1 distinguishes vehicle, unlit tractor-trolley, two/three-wheeler, pedestrian, cattle, dog, barricade, pothole, speed breaker and lane. Optical health combines entropy, exposure, saturation and blur. |
| Failure/inhibition behavior | Reject stale, uncalibrated or incompatible records. Suppress vision-dependent warnings on invalid optical health. A low-texture road alone cannot establish obstruction. Never infer road safety from an empty set. |
| Version/compatibility policy | 1.0 frozen. Reject unknown major versions and undeclared semantics. Review additive changes against the vectors before enabling them. |
| Traceability | C-06, C-11, C-12 · D3, D4 · [RTM](../RTM_V2.csv) |

### Executable golden vectors

Calibrated probability, age µs, composite health valid → eligible input, subject to the separate alert deadline. Run `python -m pytest tests/test_icd_contracts.py -k ICD-05`. These are interface acceptance examples.

```json
[
  {"input":[0.9,150000,true],"expected":true},
  {"input":[1.1,0,true],"expected":false},
  {"input":[0.95,150001,true],"expected":false},
  {"input":[0.9,10,false],"expected":false}
]
```
