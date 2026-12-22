# ICD-08 — Safety supervisor to HUD

| Contract field | Requirement |
| --- | --- |
| Producer | Local independent watchdog and software safety supervisor |
| Consumer | Direct MicroLED display-enable gate |
| Units | Light output in nits, angular position in degrees, fault and optical extinction times in µs |
| Clock domain | Independent hardware timebase. Start the deadline at the critical fault or the crossing of the 150 ms loss or observation-age threshold. |
| Validity flags | Default OFF at boot. Require authenticated fresh data, healthy thermal path and progress from both safety and rendering tasks. A live radio alone cannot service the gate. |
| Failure/inhibition behavior | Watchdog directly disables light on lost progress even when Zephyr stalls. Require photodiode extinction <15 ms. Keep central 5° blank, centres 6–10°, stroke extent ≤1°, illuminated night output 5–15 nits. Blank on invalid geometry or low post-derating output. |
| Version/compatibility policy | 1.0 frozen. Reject unknown major versions and undeclared semantics. Review additive changes against the vectors before enabling them. |
| Traceability | C-02, C-06, C-08, C-09 · D2 · [RTM](../RTM_V2.csv) |

### Executable golden vectors

Measured or simulated trigger-to-extinction µs → timing pass. Only measured evidence qualifies hardware. Run `python -m pytest tests/test_icd_contracts.py -k ICD-08`. These are interface acceptance examples.

```json
[
  {"input":[14999],"expected":true},
  {"input":[15000],"expected":false},
  {"input":[16667],"expected":false}
]
```
