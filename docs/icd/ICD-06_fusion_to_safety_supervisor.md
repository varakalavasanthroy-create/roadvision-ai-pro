# ICD-06 — Fusion to safety supervisor

| Contract field | Requirement |
| --- | --- |
| Producer | Path and TTC tracker |
| Consumer | Cortex-M7 safety supervisor |
| Units | Closing m/s, range m, TTC seconds, speed km/h, probability [0,1] and signed track azimuth |
| Clock domain | ICD-03 synchronized observation epoch. Preserve earliest relevant capture for alert latency. |
| Validity flags | Require valid speed and track freshness. FCW requires an in-path, closing track, three independent matches and P(TTC < H) >0.90. For positive ego speed v in m/s use H = max(4 s, SSD/v) with signed grade and qualified friction. Use the 4 s floor at standstill. Use TTC ≤2 s for imminent classification. |
| Failure/inhibition behavior | Inhibit driving cues until ICD-12 passes for this attachment. Suppress FCW outside 5 m through the qualified limit (≤150 m). Report ODD_SPEED_EXCEEDS_ACTIONABLE_RANGE locally and inhibit FCW when SSD exceeds that limit. LDW off below 45, non-imminent FCW off below 20, visual potholes off above 45 km/h or on standing water/heavy rain. Limit visual qualification to ≤40 pending evidence. NOMINAL_FUSION uses qualified functions. VISION_DEGRADED allows radar FCW only, RADAR_BLOCKED allows qualified vision lane/sign only, CRITICAL_FAULT inhibits all. For overlaps use FCW, lane, pothole, sign then earliest TTC. |
| Version/compatibility policy | 1.1 frozen. The adaptive eligibility rule replaces fixed 4 s qualification. Reject unknown major versions and undeclared semantics. Review additive changes against the vectors before enabling them. |
| Traceability | C-11, C-12 · D1, D3, D5 · [RTM](../RTM_V2.csv) |

### Executable golden vectors

Kind, speed, imminent → speed gate only. All other eligibility checks still apply. Run `python -m pytest tests/test_icd_contracts.py -k ICD-06`. These are interface acceptance examples.

```json
[
  {"input":["LANE",44,false],"expected":false},
  {"input":["LANE",45,false],"expected":true},
  {"input":["FCW",19,false],"expected":false},
  {"input":["FCW",19,true],"expected":true},
  {"input":["POTHOLE",46,false],"expected":false}
]
```
