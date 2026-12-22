# ICD-10 — Update service to both devices

| Contract field | Requirement |
| --- | --- |
| Producer | Authorized firmware and model update service |
| Consumer | Pod and glasses boot managers |
| Units | Signed package identity, hardware ID, compatibility set, build version and monotonic security counter |
| Clock domain | Protected persistent counter and boot epoch independent of wall time. |
| Validity flags | Verify signatures and approved model lineage, compatible hardware and device pair, payload digest and rollback floor before activation. Write the inactive A/B slot and verify it before selection. |
| Failure/inhibition behavior | Reject unsigned, incompatible and older images. Interrupted writes retain the last verified slot. Commit the new rollback floor only after health confirmation. Fail over only to an approved compatible slot or disable assistance. |
| Version/compatibility policy | 1.0 frozen. Reject unknown major versions and undeclared semantics. Review additive changes against the vectors before enabling them. |
| Traceability | C-05, C-08 · D2, D4 · [RTM](../RTM_V2.csv) |

### Executable golden vectors

Signature valid, compatible, candidate counter, floor, health confirmed → slot decision. Run `python -m pytest tests/test_icd_contracts.py -k ICD-10`. These are interface acceptance examples.

```json
[
  {"input":[true,true,4,4,true],"expected":"commit"},
  {"input":[true,true,3,4,true],"expected":"reject"},
  {"input":[false,true,5,4,true],"expected":"reject"},
  {"input":[true,false,5,4,true],"expected":"reject"},
  {"input":[true,true,5,4,false],"expected":"recover"}
]
```
