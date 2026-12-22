# ICD-11 — Logger to commercial registry

| Contract field | Requirement |
| --- | --- |
| Producer | Edge redaction and consent controller |
| Consumer | Commercial evidence registry |
| Units | Purpose ID, consent status, expiry µs, retention deadline and approved artifact digest |
| Clock domain | Trusted consent expiry mapping to monotonic capture and persistence clocks. |
| Validity flags | Check approved shadow-mode purpose and consent before collection and again before persistence. Raw road imagery stays volatile only. Require valid detector health, verified face and plate redaction and zero raw cabin audio. |
| Failure/inhibition behavior | Drop on revoked or expired consent, uncertain redaction, detector failure or prohibited audio. Purge volatile buffers. Enforce retention expiry and authorized deletion through derived records and record the disposition. Stage 3 must prove enforcement at every sink. |
| Version/compatibility policy | 1.0 frozen. Reject unknown major versions and undeclared semantics. Review additive changes against the vectors before enabling them. |
| Traceability | C-13 · D4 · [RTM](../RTM_V2.csv) |

### Executable golden vectors

Purpose and consent at capture, still authorized at write, verified redaction, raw audio present → permit persistence. Run `python -m pytest tests/test_icd_contracts.py -k ICD-11`. These are interface acceptance examples.

```json
[
  {"input":[true,true,true,false],"expected":true},
  {"input":[false,true,true,false],"expected":false},
  {"input":[true,false,true,false],"expected":false},
  {"input":[true,true,false,false],"expected":false},
  {"input":[true,true,true,true],"expected":false}
]
```
