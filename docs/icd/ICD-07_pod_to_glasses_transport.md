# ICD-07 — Pod to glasses transport

| Contract field | Requirement |
| --- | --- |
| Producer | Pod safety supervisor |
| Consumer | One glasses receiver shared by all bearers |
| Units | 64-byte little-endian v2 snapshot. All times in common monotonic µs except age in ms. |
| Clock domain | ICD-03 mapped session clock. The first confirming capture starts the ≤120 ms alert deadline. Validate transmission and original observation timestamps independently. |
| Validity flags | Require authenticated session, CRC-32, supported version, valid fields and strictly increasing sequence and TX time. Accept only complete snapshots. |
| Failure/inhibition behavior | Reject unauthenticated, stale, malformed and replayed frames without refreshing the watchdog. At age or loss >150 ms signal ICD-08. An empty snapshot withdraws all hazards. |
| Version/compatibility policy | 2.0 frozen. Reject unknown major versions and undeclared semantics. Review additive changes against the vectors before enabling them. |
| Traceability | C-06, C-07, C-08, C-14 · D1, D2 · [RTM](../RTM_V2.csv) |

### Wire offsets and bearer contract

| Bytes | Encoding |
| --- | --- |
| 0–3 | Nonzero u32 session ID from trusted pairing. Version 2 replaces v1 magic. |
| 4 | Version 2. Reject v1 and unknown versions. |
| 5 | State bits 0–1 (nominal 0, vision degraded 1, radar blocked 2, critical 3). Count 0–4 in bits 2–4. High bits zero. |
| 6 | Low four flags in order fog, rain, optical obscuration and wet radome. High bits zero. |
| 7 | u8 age = ceil((TX µs − oldest contributing observation µs) / 1000). Reject age >150 or timestamp underflow. |
| 8–11 | u32 sequence. Re-pair before rollover. |
| 12–19 | u64 TX µs. Recompute age from the unchanged source observation when retransmitting. |
| 20–59 | Four 10-byte slots. Zero unused slots. Kind u8 (FCW 1, lane 2, pothole D40 3, sign 4, speed breaker 6, surface crack D20 7), confidence u8 percent, signed i16 centidegrees, u16 decimetres, signed i16 cm/s closing, u16 TTC ms. |
| 60–63 | Little-endian CRC-32 over bytes 0–59 for corruption detection. |

The simulator authenticates the entire application frame with a separate 32-byte HMAC-SHA256 tag under the paired session key and the ASCII domain `RoadVision/ICD07/v2`. The firmware receiver takes authenticated session metadata from the trusted bearer adapter. Never derive trust from the in-band ID. Production pairing, key storage, transport verification and recovery need independent qualification. Create a fresh key and session on restart. Rebinding from a received packet is forbidden.

Use one sequence and freshness history across WPA3-SAE non-DFS 5 GHz Wi-Fi 6 (20 MHz channels 36, 40, 44, 48, 149, 153, 157, 161, 165 subject to approval), BLE 5.4 and USB-C. Block occupied-band overlap with 5925–6425 MHz. Thermal BLE-only excludes Wi-Fi and USB-C. Use a fallback for warnings only when qualified. Replace the whole snapshot on acceptance, including omitted slots. Do not regress the observation watermark. Equal-time copies can retain the same hazards or withdraw them. Reject a delayed copy after withdrawal regardless of bearer. Empty snapshots carry a fresh status observation.

A 50 Hz service opportunity no longer implies 50 full frames/s. Coalesce unchanged membership to a 40 ms heartbeat (25 Hz). Dispatch safety changes, withdrawals, direction and imminence transitions immediately. With four additional events per second the payload is 29 × 64 × 8 = 14,848 bps versus 25,600 bps previously. Safety bursts may exceed the nominal target. Meter actual emitted payload separately from tags and supplied bearer framing. Record retransmissions and measured bearer overhead at qualification. SIL / MOCKED VERIFICATION uses strict ceilings of 8 ms on Wi-Fi and USB-C and 12 ms on BLE, including declared retry delay. Confirm fallback limits against the remaining end-to-end budget on hardware. Revalidate India policy on normal entry, recovery and updates. Refuse weaker authentication.

### Surface extension and BLE Central handoff

Value 5 is local VISION LIMITED only. Reject it and unknown wire values even
with a valid CRC. Slot tags `GLYPH_POTHOLE_D40` (3), `GLYPH_SPEED_BREAKER` (6)
and `GLYPH_SURFACE_CRACK_D20` (7) share the existing pod surface vetoes.
Enable 6/7 only on a coordinated sender/receiver rollout. Legacy receivers
reject the entire unknown snapshot. Keep extension transmission disabled on
mixed versions by retaining the legacy sender until peers are upgraded.
[ICD-08](ICD-08_safety_supervisor_to_hud.md) defines priority.

The pod Central keeps a paired BLE 5.4 GATT path ready. A qualified opportunity
means authenticated association, capacity and deadline including retries and
age. Route the same due snapshot to BLE at the first known Wi-Fi loss.
Latch BLE after two consecutive losses with standby ready. Probe Wi-Fi and
switch back on the third consecutive qualified result. Another loss resets
the recovery count. On BLE loss, use qualified Wi-Fi immediately if permitted.
Thermal BLE-only overrides normal selection. Without a qualified route inhibit
and let the independent watchdog clear the display. No resequencing or age reset.
`BleCentral.route` and `rv_central_route` consume link health from the adapter.
The SIL outage is known at dispatch. Undetected over-air loss, probing, GATT
connection intervals, post-send ACK loss and RF timing remain PHYSICAL_GATE_OPEN.

### Executable golden vectors

Sequence, TX µs, observation µs, FCW present → exact wire hex for session 0x01020304. FCW fields in order are 1, 100, 0, 100, 200, 500. Run `python -m pytest tests/test_icd_contracts.py -k ICD-07`. These are interface acceptance examples.

```json
[
  {"input":[1,1000000,1000000,false],"expected":"04030201020000000100000040420f0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000003102ed2b"},
  {"input":[2,2000000,1990000,true],"expected":"040302010204000a0200000080841e0000000000016400006400c800f401000000000000000000000000000000000000000000000000000000000000f2252fa8"}
]
```
