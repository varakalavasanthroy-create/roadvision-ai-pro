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

### Surface priority

Use the [NHTSA DOT HS 812 360 human factors guidance, PAPER-021](../RUN_8_SOURCE_AUDIT.md)
as the design rationale. This project gives confirmed FCW (including critical
VRU) precedence across both sides and modalities. Process it before road
surface cues regardless of slot order. Suppress all surface strokes and soft
audio during FCW. D40 uses a depression, speed breaker a raised bump, D20 a
zigzag. Centre strokes at ±8°. Allow a soft cue only for a visible surface
in nominal thermal and fusion state. Pod and C supervisor inhibit surfaces
above 45 km/h or in heavy rain. The supervisor also inhibits standing water.
The desktop expects pod-qualified inputs. D2 and the watchdog always win.
Companion and Phase 2 FCW-only endpoints remain restricted.

### Executable golden vectors

Measured or simulated trigger-to-extinction µs → timing pass. Only measured evidence qualifies hardware. Run `python -m pytest tests/test_icd_contracts.py -k ICD-08`. These are interface acceptance examples.

```json
[
  {"input":[14999],"expected":true},
  {"input":[15000],"expected":false},
  {"input":[16667],"expected":false}
]
```
