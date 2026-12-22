# ICD-01 — Road camera to perception

| Contract field | Requirement |
| --- | --- |
| Producer | OX08B40 or IMX585 capture driver |
| Consumer | Perception ingest |
| Units | Frame ID (u64), exposure midpoint (µs), image dimensions (px), pixel format and stride (bytes) |
| Clock domain | ICD-03 monotonic pod µs. Timestamp the actual exposure midpoint, including the selected HDR integration reference. |
| Validity flags | Frame complete, calibrated, valid midpoint, HDR mode, LED flicker mitigation (LFM) capability and active state. Declare the negotiated pixel format and mode for each sensor. |
| Failure/inhibition behavior | Reject repeated or decreasing IDs and invalid timing or format. Report a gap when an ID jumps, drop missing evidence and reset temporal continuity. Never fabricate a frame. An unsupported LFM mode must be explicit. |
| Version/compatibility policy | 1.0 frozen. Reject unknown major versions and undeclared semantics. Review additive changes against the vectors before enabling them. |
| Traceability | C-06, C-11 · D3 · [RTM](../RTM_V2.csv) |

### Executable golden vectors

Previous ID, incoming ID, valid timing and format → disposition. Run `python -m pytest tests/test_icd_contracts.py -k ICD-01`. These are interface acceptance examples.

```json
[
  {"input":[10,11,true],"expected":"accept"},
  {"input":[10,10,true],"expected":"reject"},
  {"input":[10,14,true],"expected":"gap"},
  {"input":[10,11,false],"expected":"reject"}
]
```
