# Stage 1.5 • bench handoff

**CLOUD_PREP_COMPLETE** for inputs and procedures. **PENDING_COLLEGE_DESKTOP_EXECUTION**
for the [Fluent assembly](../mechanical/ansys/thermal_cfd/README_RUN_FLUENT_26_1.md)
and [MAPDL deck](../mechanical/ansys/structural_fea/pod_mount_120kmh_full_assembly.mac).
**PHYSICAL_GATE_OPEN** for all bench work. Follow the
[Architecture C requirements and D1–D6](SRS_ARCHITECTURE_C.md).
Keep RDD2022 and N-RDD2024 quarantined under IP-011. Use synthetic stimuli.

## Procurement and receipt

For each line record vendor, order reference, board revision, serial/lot,
datasheet revision, pinout, supply limits, interface cable, received quantity,
self-test trace and disposition in the [receipt log](../validation/bench_stage1_5/receipt.csv).
Confirm driver and host OS compatibility before ordering.

- [ ] One TI AWR2944 EVM with compatible capture interface, clock trigger, SDK and controlled profile export. Check D1 40 Hz candidate and three independent observations.
- [ ] Two TDK ICM-42688-P breakout boards with data-ready lines, rigid brow and pod fixtures and measured lever arms.
- [ ] One MAX-M10S evaluation board, antenna or GNSS simulator feed and accessible PPS.
- [ ] Two TMP112 boards with independent addresses and contact pads, one VEML7700 evaluation board and calibrated illumination source.
- [ ] One OX08B40 or IMX585 evaluation kit with matched lens, trigger, serializer/receiver or CSI adapter, capture host and synthetic chart.
- [ ] One JBD4UM480P engine with driver and accessible hardware enable, one compatible Dispelix devkit, coupler, alignment jig, light trap and interlock.
- [ ] MCU development board, independent watchdog, BLE and qualified 5 GHz links, logic-level adapters, capture PC, fused current-limited supplies and emergency disconnect. Use a battery emulator until pack review.
- [ ] Instrumented headform, chamber, contact probes, power analyzer, scope, logic analyzer, photodiode/TIA, luminance meter, common clock, encoder table, RF fixture, calibrated VNA/extenders, absorber, matched windows, pipettes and goniometer.

## Access tracker

Local request IDs cross-reference the [supplier register](../research/manifest/evidence_register_v2.json).
The NDA and STD labels are proposed bench aliases. Confirm scope with the
owner. Store restricted files in approved storage. Log ticket, rights,
revision, page, reviewer and disposition here before use.

| Request | Owner | Evidence to obtain | Ticket / revision / review |
|---|---|---|---|
| NDA-001 | Display | PORTAL-002 JBD enable, reset and optical decay | OPEN |
| NDA-002 | Optics | PORTAL-003 Dispelix coupling, eyebox and transmission | OPEN |
| NDA-003 | Camera | PORTAL-004 OX08B40 or selected Sony timing, HDR and driver access | OPEN |
| NDA-004 | Radar | PORTAL-005 TI installed antenna, profile, ambiguity and spectrum | OPEN |
| PORTAL-001 | Power | Curved LiPo protection, cell provenance and assembly dossier | OPEN |
| STD-001 | Safety | Licensed IEC 62471 edition and lab applicability review for actual optical geometry | OPEN |

Track PORTAL-006 compiler compatibility separately before inference trials.
No supplier approval, standard compliance or purchase is implied.

## Desktop and lab release checklist

- [ ] For MAPDL 2026 R1 use a fresh directory and job. Read the full assembly macro once via File → Read Input From. Archive log, result file, stress PNGs and assembly_fos.csv. Require two converged steps, balanced reactions, no pivot warnings and ten rows. IDs 1–5 denote AZ91D, TR90, ASA, steel strap and steel bolts. Check the peak equivalent stress and yield ratio independently. Treat −1 as unresolved.
- [ ] Confirm clamp force against the 150 N per-shank target. The assembly uses bonded contact, thermal contraction and a taut solid strap with an ideal fixed end. The second step releases the primary support. No slack capture, frictional slip, fatigue or random response is qualified. Replace surrogate geometry, strength assumptions and illustrative PSD with reviewed drawings, certificates and measurements. Refine hot spots and test remount alignment before D5 acceptance.
- [ ] Inspect polarity, ground isolation, fuse settings and interlocks with power off. Review lab RF authorization and laser/optical safety. No human subject, road use or unshielded RF. Stop on unsafe current, temperature, exposure, liquid ingress or failed cutoff.
- [ ] Complete the [four lab sheets](../validation/bench_stage1_5/sheets.md) and [measurement log](../validation/bench_stage1_5/measurements.csv). Preserve original traces and independent review. Missing data, uncertified equipment or any failure holds the gate.
