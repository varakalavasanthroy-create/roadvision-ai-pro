# KiCad and datasheet audit · RV-22

**Fabrication hold · PHYSICAL_GATE_OPEN.** [PR #53](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/pull/53) merged at [ce4448b](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/commit/ce4448be071c9cef6bef7cb2f1e599c4e33c84e2) with 17 unresolved references and 23 open connections. Fourteen vendor-dependent blocks remain. One protection block now has seven discrete candidates, and two antenna boundaries are checked as keepouts. All placed connections are routed. Procurement, stencil release, fabrication and assembly remain on hold. The separate carrier design is outside this change.

The [historical Run 9 inputs](../validation/virtual_lab/run9_inputs/) retain their original SHA-256 values for reproducibility. The [Run 9 evidence](../validation/virtual_lab/run9_kicad.json) applies only to the original empty boards. The current KiCad evidence below binds the new input files separately.

**Pod D1 is on SURGE_HOLD.** [PR #55](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/pull/55) supplied the routed review geometry. The [voltage screen](#pod-d1-surge-hold) excludes every bidirectional variant in ST DS6928 on this rail. No substitute was selected. The 14 Bucket B references below still require released interfaces. D1 is an additional electrical blocker on a placed part.

## Reproduce the review

Run `python scripts/hardware/kicad_audit_v4.py` with KiCad CLI 10.0.9 on PATH. It copies the projects and local footprint library to `build/twin_v4/pcb/`, exports XML and KiCad positions, checks all severities and includes schematic parity in DRC. Compare the [reviewed summary](reports/twin_v4/kicad.json) and the two manifests against the generated files. The command records KiCad's nonzero DRC exit codes. A completed audit can still block fabrication.

| KiCad check | [Pod](../hardware/kicad/pod_awr2944_ro4350b/) | [Glasses](../hardware/kicad/glasses_rigid_flex/) |
|---|---:|---:|
| XML references / placed / keepout only / missing | 19 / 11 / 1 / 7 | 12 / 4 / 1 / 7 |
| Named nets / explicit NC nets | 37 / 17 | 21 / 5 |
| Keepouts / tracks / vias | 2 / 59 / 10 | 3 / 46 / 8 |
| ERC violations / exit code | 0 / 0 | 0 / 0 |
| Geometry violations | 0 | 0 |
| Open connections / missing footprints / other parity issues | 0 / 7 / 0 | 0 / 7 / 0 |
| Standalone / parity DRC exit code | 0 / 5 | 0 / 5 |

KiCad MCP independently found 11 pod placements and four glasses placements. The native parity check still fails on the seven missing footprints on each board. Standalone DRC checks the geometry present on the board. Only ERC and the checked geometry qualify as **VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)**. Most pins are still passive, including the aggregate supplies. ERC cannot prove power sequencing, control polarity or driver sufficiency. No ERC/DRC violations were waived and no power flags were added. See the JSON for KiCad's ignored check categories.

The [pod BOM](../hardware/kicad/pod_awr2944_ro4350b/BOM.csv), [placement CSV](../hardware/kicad/pod_awr2944_ro4350b/review_cpl.csv) and [pin manifest](../hardware/kicad/pod_awr2944_ro4350b/footprint_manifest.json) have corresponding [glasses BOM](../hardware/kicad/glasses_rigid_flex/BOM.csv), [placement CSV](../hardware/kicad/glasses_rigid_flex/review_cpl.csv) and [pin manifest](../hardware/kicad/glasses_rigid_flex/footprint_manifest.json) files. Each manifest includes the SHA-256 of each assigned library file with LF line endings. CSV coordinates are millimetres in KiCad's front-side position convention, with Y negated from the PCB editor. All rotations are degrees. These preliminary locations permit spacing review only. The CSV includes the through-hole header for reference.

## Disposition of the 17 blocks from PR #53

Bucket A contains one input stage and two geometry constraints. Bucket B means **BLOCKED_VENDOR_MPN_REQUIRED**. This includes known IC families whose board configuration and pin assignments have not been released. A library land pattern alone does not resolve an electrical block.

| Board | Original ref | Bucket | Implemented change or evidence required to proceed |
|---|---|---|---|
| Pod | D1 | A | Split into D1, Q1, U8, C1, C2, C3 and TP1. Pin mappings and remaining surge limits are below. |
| Pod | AE2 | A | Bind the existing 12 × 10 mm keepout at (143, 50) to the XML port. ANT_RF and GNSS_RF stay separate. Neither feed has a qualified matching network. |
| Glasses | AE1 | A | Bind the existing 12 × 10 mm keepout at (177, 50) to the temple RF port. Antenna selection, head loading and tuning remain open. |
| Pod | U1 | B | Release converter input rating and surge protection, PMIC OTP suffix, inductor values, power sequencing, thermal lands and per-rail current budget. |
| Pod | U2 | B | Freeze the radar SKU, ball-by-ball supplies, ground escapes, oscillator, boot straps, SPI and RF channel map. The 16 aggregate terminals cannot be assigned by ordinal to 266 balls. |
| Pod | AE1 | B | Obtain signed stack, feed launches, array dimensions, reference copper and aperture geometry for each radar channel. Keep the radar aperture exclusion. |
| Pod | U3 | B | Select camera sensor or module, CSI lane order, controls, supply rails, FPC pitch, contact side and retention drawing. |
| Pod | U4 | B | Select module or bare processor and revision, supply sequencing, I/O banks, pin mux and pad or mating connector drawing. |
| Pod | J2 | B | Require accelerator key, card length, stacking height, standoff datum, sidebands, PCIe lane polarity and connector pin table. |
| Pod | U7 | B | Require radio module MPN, power and host bus pin map, RF reference layout, height and shield clearance. |
| Glasses | BT1 | B | Require protected pack MPN, envelope, lead exit, keyed connector, polarity and NTC curve. Energy alone does not define contacts. |
| Glasses | U1 | B | Select charge profile, gauge and power path for that pack. Require thermistor bias, limits, VDD, passives and package drawings. |
| Glasses | U2 | B | Confirm exact MCU or module, VDD domains, package, clocks, debug pins and progress and reset GPIO pin map. |
| Glasses | U3 | B | Require two independent edge monitors, worst-case timeout, startup blanking, recovery latch, output polarity and reset network. See timing check below. |
| Glasses | Q1 | B | Require independent default-off logic, thermal trip polarities, driver enable thresholds, load current, isolation and discharge path. Six signals cannot be mapped to three FET pads. |
| Glasses | U4 | B | Require the optical engine driver ordering code, drawing, power rails, enable timing and flex contact table from the vendor. |
| Glasses | U9 | B | Freeze module, host pins, RF port and shield / antenna exclusion drawing for the temple. |

The two keepout records have quantity zero and no MPN. Neither is counted as an installed antenna. The schematic excludes only those two logical ports from procurement and placement. The audit checks for an all-copper-layer zone prohibiting tracks, vias, pads, pours and footprints, and retains the port endpoints in the exported netlist. No DRC rule or missing-footprint check was disabled.

### Input-stage pin review

| Ref | Candidate and primary drawing | Electrical mapping and land pattern in mm |
|---|---|---|
| D1 | [ST SM15T39CAY, Table 2 and Fig. 18](https://www.st.com/resource/en/datasheet/sm15t39cay.pdf#page=8) | Bidirectional SMC. Equivalent terminals 1 VIN and 2 GND. Two 1.54 × 3.14 lands with a 5.11 gap. |
| Q1 | [ST STD105N10F7AG, p. 1 and Fig. 20](https://www.st.com/resource/en/datasheet/std105n10f7ag.pdf#page=12) | DPAK A2 rotated with leads left. Gate 1 REV_GATE and source 3 VIN have 2.9 × 1.5 lands on 4.572 centres. Drain 2 VPROT is the 6.5 × 6.3 tab only. |
| U8 | [TI LM74700QDBVRQ1](https://www.ti.com/product/LM74700-Q1/part-details/LM74700QDBVRQ1), [Fig. 5-1 and §10.1.1.2.3](https://www.ti.com/lit/ds/symlink/lm74700-q1.pdf#page=3) | DBV SOT-23-6, 0.95 pitch. 1 VCAP to CHARGE_PUMP, 2 ground, 3 EN tied to 6 ANODE at VIN, 4 CATHODE to VPROT, 5 GATE to REV_GATE. |
| C1 | [TDK CGA3E3X7R1H224K080AB](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=CGA3E3X7R1H224K080AB) | 220 nF 50 V X7R, 0603. 1 CHARGE_PUMP to 2 VIN. TDK reflow PA/PB/PC = 0.7/0.7/0.7. |
| C2, C3 | [TDK CGA5L2X7R2A105K160AA](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=CGA5L2X7R2A105K160AA) | 1 µF 100 V X7R each, 1206. C2 pins 1/2 GND/VIN and C3 pins 1/2 VPROT/GND. Reflow PA/PB/PC = 2.2/1.1/1.5. |
| TP1 | [Keystone 5015](https://www.keyelco.com/product.cfm/Micro-Miniature/5015/product_id/1353) | One SHIELD probe contact, KiCad 5015 micro-mini 3.4 × 1.8 land. J1.4 remains isolated from signal ground pending a chassis bonding decision. |

### Pod D1 surge hold

**Do not assemble or energize the pod from these files.** J1 in the [schematic](../hardware/kicad/pod_awr2944_ro4350b/pod_awr2944_ro4350b.kicad_sch) and BOM specifies 9–32 V continuous. Neither a 12 V nor a 24 V nominal battery label changes the 32 V design point. D1 shunts VIN to ground. U8 pins 3 (EN) and 6 (ANODE) both connect directly to VIN. Reverse protection through Q1 does not clamp positive VIN.

The [TI LM74700-Q1 Rev G limits, §§6.1 and 6.3](https://www.ti.com/lit/ds/symlink/lm74700-q1.pdf#page=5) are ±60 V recommended and ±65 V absolute on ANODE. EN has a conditional absolute range. For positive ANODE, EN must be between −0.3 V and +65 V. For nonpositive ANODE, EN must be between ANODE and ANODE + 65 V. With EN tied to ANODE the project requires both pulse magnitudes strictly below 65 V. A separate 40 V positive buck screen remains in force pending the U1 design.

[ST DS6928 Rev 6, Table 2, notes 1–4 and Fig. 3](https://www.st.com/resource/en/datasheet/sm15t39cay.pdf#page=3) gives different rated peak currents for each waveform and part. Each clamp column reads **25 °C maximum → calculated 125 °C voltage at the listed current**. Voltages are in V, currents in A, and αT is in 10⁻⁴/°C.

| SMC bidirectional MPN | VRM | VBR min–max at 25 °C | αT | 10/1000 µs | 8/20 µs | Decision |
|---|---:|---:|---:|---:|---:|---|
| SM15T27CAY | 23.1 | 25.7–28.4 | 9.6 | 37.5 → 41.1000 at 40 | 48.3 → 52.9368 at 207 | Insufficient stand-off |
| SM15T30CAY | 25.6 | 28.5–31.5 | 9.7 | 41.5 → 45.5255 at 36 | 53.5 → 58.6895 at 187 | Normal input can exceed breakdown |
| SM15T33CAY | 28.2 | 31.4–34.7 | 9.8 | 45.7 → 50.1786 at 33 | 59.0 → 64.7820 at 169 | Insufficient stand-off |
| SM15T36CAY | 30.8 | 34.2–37.8 | 9.9 | 49.9 → 54.8401 at 30 | 64.3 → 70.6657 at 156 | Stand-off and hot clamp fail |
| **SM15T39CAY** | **33.3** | **37.1–41.0** | **10.0** | **53.9 → 59.2900 at 28** | **69.7 → 76.6700 at 143** | **Footprint retained for review only** |

The [executable screen](../scripts/hardware/rv22_tvs.py) applies ST’s temperature factor `1 + αT × (Tj − 25)` to VBR and VCL, with αT converted to per °C. At 125 °C D1 has calculated VBR 40.81–45.10 V. Its short-pulse clamp exceeds the absolute ceiling by 11.67 V. Its long-pulse clamp exceeds the buck screen by 19.29 V. All 12 lower-stand-off entries fail the continuous rail requirement. All six with sufficient stand-off exceed 65 V at their listed short-pulse current even at 25 °C. The KiCad audit regenerates the D1 margins and empty candidate list in the pod manifest. Run `python -m pytest tests/test_rv22_tvs.py` to check these results.

This calculation compares voltage limits. The hot values do not authorize applying the 25 °C peak current at 125 °C. ST derates allowable pulse power as initial junction temperature rises. The actual clamp depends on the source impedance, pulse, layout and current. Neither waveform establishes load-dump survival. Keep the BOM, CPL and assembly on hold pending a coordinated front end that limits voltage **ahead of U8** and protects U1. Verify both polarities, hot pulse energy, fuse coordination, ringing, inrush, Q1 safe operating area and the controller’s differential limits. Confirm effective input, output and charge pump capacitances under bias and temperature against TI’s 22 nF, 100 nF and 100 nF minima.

**Watchdog hold.** [The firmware budget](../glasses/firmware_c/include/hud_renderer.h) reserves 5 ms for progress detection, 1 ms for enable and 2 ms for optical decay. [TI TPS3435 §6.7](https://www.ti.com/lit/ds/symlink/tps3435.pdf#page=10) lists 4–6 ms for its nominal 5 ms option. The upper limit would consume 9 ms with the remaining delays. A faster part also requires verified progress cadence on both inputs before selection.

### RV-22 two-polarity redesign decision

**SURGE_HOLD remains active.** Keep the [PR #56](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/pull/56) D1/U8/Q1 review geometry unpopulated. No component change or additional net is released. The 14 vendor-dependent interfaces, fabrication and physical validation remain open. U1 has a 40 V design ceiling pending an exact converter MPN. On the 32 V rail require stand-off, allowing specified leakage only. Screen sustained −24 V per the [existing fixture](../hardware/spice/iso7637_power_protection.cir) and separately screen −32 V as a design sensitivity. Confirm the actual battery reversal voltage, duration, source impedance and recovery requirement before release.

#### Controller and device boundaries

Use **LTC4364HMS-2#WPBF** for further evaluation. [ADI Rev B, pp. 1–4](https://www.analog.com/media/en/technical-documentation/data-sheets/ltc4364-1-4364-2.pdf) lists the AEC-Q100 family, auto-retry -2, 16-lead MSOP, H grade −40 to +125 °C and a separate automotive #W ordering table. Exclude the proposed plain #PBF order code from the automotive BOM. The operating range is 4–80 V. VCC, SOURCE, UV, OV and SHDN have absolute bounds of −40 to +100 V. Check OUT and SENSE (−20 to +100 V), OUT−VCC and SENSE−SOURCE (±100 V), SENSE−OUT (±30 V), both gate pins relative to SOURCE (−0.3 to +10 V subject to Note 3), FB/TMR and logic pins separately. The [STD105N10F7AG](https://www.st.com/resource/en/datasheet/std105n10f7ag.pdf#page=3) has 100 V drain and ±20 V gate limits. Its switching ratings alone do not qualify it for linear regulation.

Signed margins below use the hot upper clamp bound at each ST test current. Positive means headroom. The held-output case assumes +32 V at OUT on reversal. Direct exposure assumes no protection credit from a filtered VCC pin or a body diode.

| Exposure or margin at 125 °C | 10/1000 µs | 8/20 µs |
|---|---:|---:|
| SM15T39CAY terminal voltage | ±59.29 V at 28 A | ±76.67 V at 143 A |
| Existing LM74700 ANODE vs ±65 V | +5.71 V | −11.67 V |
| Existing CATHODE−ANODE vs +75 V on reversal | −16.29 V | −33.67 V |
| Unregulated positive clamp vs 40 V buck | −19.29 V | −36.67 V |
| LTC4364 +100 V and off-state 100 V FET, discharged output | +40.71 V | +23.33 V |
| LTC4364 −40 V with symmetric TVS | −19.29 V | −36.67 V |
| Held OUT−VCC and conservative reverse FET span vs 100 V | 91.29 V (+8.71 V) | 108.67 V (−8.67 V) |
| Opposed SM15T39AY / SM15T30AY negative bound before mate VF | −45.5255 V at 36 A | −58.6895 V at 187 A |
| Best resulting margin to −40 V | −5.5255 V | −18.6895 V |

[TI Rev G §6.1](https://www.ti.com/lit/ds/symlink/lm74700-q1.pdf#page=5) also bounds EN relative to ANODE during reversal. The present tie keeps their difference at zero. The 75 V differential constraint still applies independently.

* **Opposed AY pair.** Each polarity adds the other device’s forward drop. The 39AY and 30AY have 33.3 and 25.6 V stand-off. Even granting zero forward drop, none of the 18 × 18 pairs qualifies under the table-current screen. The strongest reverse stand-off below the hot 40 V bound is 15.3 V (18AY, 35.36 V short pulse). The next 22AY reaches 42.9156 V. A −32 V requirement rules out the 30AY even at DC.
* **Matched-current sensitivity.** From [ST Table 2 notes 2–3](https://www.st.com/resource/en/datasheet/sm15t39cay.pdf#page=3), the 30AY requires `I < ((40 − VF) / 1.097 − 31.5) / RD`. With VF set to zero and RD of 0.278 or 0.12 Ω this gives limits of about 17.853 and 41.359 A, respectively. Even at 28 and 143 A the calculated bounds are 43.095 and 53.380 V. Lower actual currents could change this result. The connector pulse envelope must be specified.
* **Single 39AY.** It forward conducts on sustained reversal. With the illustrative 2 Ω source, a forward short draws 12 A at −24 V. An upstream fuse needs guaranteed clearing over source extremes, fault energy coordination with the diode and harness, and acceptance of service after reversal. None is established. ADI Figure 1 uses R4/D1 to protect VCC and separate D3/D4 input protection. Its 12 V, 27 V output example cannot be copied directly onto the 32 V rail.

#### Candidate circuit and ngspice evidence

Evaluate a coordinated high-energy input suppressor (39CAY as the voltage reference only), followed by **STTH802SFY** in series, then the automotive LTC4364 with common-source HGATE pass and DGATE blocking FETs, Kelvin sense and feedback, ahead of the 40 V converter. Keep all controller supply and divider feeds behind the series blocker. If U8 is retained, place it downstream of regulation. [STTH802SFY, pp. 1–2](https://www.st.com/resource/en/datasheet/stth802sfy.pdf) is AEC-Q101 with 200 V VRRM and 8 A average under specified conditions. Opposite 76.67 V peaks give a conservative 153.34 V reverse span before overshoot. At 8 A the 125 °C pulse VF maximum of 0.91 V leaves only 8.09 V from a 9 V supply before the FETs. Confirm low-line operation, cold VF, leakage, commutation, surge current, junction rise and clamp energy.

For a provisional 27 kΩ / 1 kΩ feedback divider (±0.1% total), 1.22–1.28 V reference and ±1 µA FB current, the static range is 34.0672–35.9362 V. This leaves **4.0638 V** to absorb overshoot. [ADI pp. 12–18](https://www.analog.com/media/en/technical-documentation/data-sheets/ltc4364-1-4364-2.pdf#page=12) requires at least 22 µF low-ESR electrolytic output bypass. The present C3 1 µF ceramic alone cannot serve this function. Size RSNS, TMR, OV/UV, gate network, capacitor ESR and the pass FET from actual load, inrush, hot linear SOA and repeated retry dissipation. Verify shorted pass-device containment.

Run `python -m scripts.hardware.rv22_ngspice` from the repo root with ngspice on PATH. Compare `build/rv22_ngspice/rv22_surge.json` with the [captured results](reports/twin_v4/rv22_surge.json). The [deck](../hardware/spice/rv22/hot_clamp.cir) reproduces ST voltage endpoints using piecewise linear shunts and forced peak currents. Buffered probes isolate the fixtures. The blocker uses an 8 A forward secant and ideal reverse isolation. The regulator comparison uses instantaneous limiting versus complete pass-through, a 50 mΩ path, 22 µF and an illustrative 200 Ω load. These bounds omit the controller dynamics, parasitics and self-heating.

| ngspice 47 candidate screen | 10/1000 µs | 8/20 µs |
|---|---:|---:|
| Ideal isolated minimum, including −24 V reversal | 0 V | 0 V |
| Instantaneous regulation, worst static setpoint | 35.9272 V | 35.9272 V |
| Loss of regulation | 59.1025 V | 70.1236 V |

The separate 174 V / 2 Ω automotive load-dump fixture needs **47 A** peak total sink current to cap the bus at 80 V. A 1 mΩ incremental shunt model gave 46.9765 A and 2.95858 C over that event. The ST 28 A, 10/1000 µs table point cannot establish survival here. Obtain a qualified load-dump clamp or specify an upstream disconnect rated for the raw transient. Verify both polarities at hot and cold corners with the actual wiring, charged output, MOSFET and buck before changing the board. **PHYSICAL_GATE_OPEN**.

### LM74800-Q1 common-source evaluation

**SURGE_HOLD.** The 24 V EVM TVS option and the 200 V application circuit cover different input conditions. [SLVUBU3A §2.9](https://www.ti.com/lit/ug/slvubu3a/slvubu3a.pdf#page=3) calls for a D3/D4 pair on the EVM. [SNOSD95C Fig. 10-25 and §§10.3.2.3–10.3.2.7](https://www.ti.com/lit/ds/symlink/lm7480-q1.pdf#page=29) instead show an input cutoff FET and a separate 10 kΩ feed with a VS-only shunt. For the latter, sizing the positive TVS to clamp at 60–77 V changes the unsuppressed load dump into a TVS energy absorption problem. A 65 V suppressed source is a separate fixture.

[LM74800QDRRRQ1](https://www.ti.com/product/LM7480-Q1/part-details/LM74800QDRRRQ1) is the AEC-Q100 grade 1 controller in 12-pin DRR WSON (3 × 3 mm). Use the project's +65 V ceiling. TI lists A at −65/+70 V absolute and −60/+65 V recommended, VS at −1/+70 V absolute and 0/+65 V recommended, and OUT−VS at −65/+16.5 V absolute. EN, OV and the other logic pins have input dependent limits. The VS zener alone cannot guarantee those differential or gate limits. See [SNOSD95C §§6–7.3](https://www.ti.com/lit/ds/symlink/lm7480-q1.pdf#page=4).

#### TVS and cutoff results

The ST values below use the published pulse currents, with VCL scaled to 125 °C. A positive margin is headroom. A conducting partner in an opposed pair adds forward voltage, so the analytical margins are upper bounds. Hot clamp voltage alone does not establish the current, duration or energy rating. See [ST DS6928 Table 2 and Fig. 3](https://www.st.com/resource/en/datasheet/sm15t39cay.pdf#page=3).

| Hot TVS endpoint | 10/1000 µs | 8/20 µs |
|---|---:|---:|
| Positive 39AY, 33.3 V stand-off | +59.29 V at 28 A | +76.67 V at 143 A |
| Raw margin to +65 V | +5.71 V | −11.67 V |
| Negative 30AY, 25.6 V stand-off | −45.5255 V at 36 A | −58.6895 V at 187 A |
| Raw margin to −65 V with 30AY | +19.4745 V | +6.3105 V |
| Negative 39AY, 33.3 V stand-off | −59.29 V at 28 A | −76.67 V at 143 A |
| Raw margin to −65 V with 39AY | +5.71 V | −11.67 V |

30AY has +1.6 V stand-off margin at −24 V and −6.4 V at −32 V. 39AY covers −32 V with +1.3 V stand-off margin, but the hot short-pulse endpoint exceeds the −65 V limit. With a 32 V held output that endpoint gives a 108.67 V conservative off-state span across the 100 V blocking path. The Vishay SM8S33A has 33 V stand-off and 53.3 V clamp at 124 A for 10/1000 µs. That table entry does not establish its 125 °C 8/20 µs clamp. See [Vishay SM8S electrical characteristics](https://www.vishay.com/docs/88387/sm8s.pdf#page=2).

Run `python -m scripts.hardware.rv22_ngspice` from the repo root. The [native ngspice 47 report](reports/twin_v4/rv22_surge.json) preserves the earlier LTC4364 surge screen and adds 13 LM74800 cases. The [new testbench](../hardware/spice/rv22/lm74800_cutoff.cir) uses a 125 °C voltage envelope, 10 kΩ/1 µF VS feed, common-source MOSFET body diodes, OV divider, a 4 µs RC gate response sensitivity and 47 µF/16 Ω load. The positive dump leaves the input shunt open through 200 V and compares a separately suppressed 65 V source. Pulse 1 is a −600 V / 50 Ω engineering fixture based on the TI level. Low-line and reversal runs include the 9 V rail and −24 V and −32 V cases. The reduced model covers OV cutoff and measures A, VS, OV, EN, OUT−VS, buck, gate and FET stress. Transient internal pin limits and clamp dynamics still require vendor models and hardware correlation.

| Native envelope at 125 °C | Positive 10/1000 | Positive 8/20 | 65 V dump | 200 V dump |
|---|---:|---:|---:|---:|
| VS peak | 32.444 V | 28.631 V | 65.000 V | 72.481 V |
| Buck peak | 31.487 V | 31.188 V | 37.127 V | 36.588 V |
| Q1 peak VDS | 43.612 V | 45.630 V | 64.998 V | 199.973 V |
| Q1 integrated VDS × ID over injection | 4.362 mJ | 2.167 mJ | 4.747 mJ | 7.529 mJ |

The modeled BZG03B62-M upper temperature sensitivity raises the 10 mA reference point to 71.46 V before incremental resistance. In the 200 V fixture VS is 7.48 V above the project ceiling and 2.48 V above TI's absolute maximum. OUT−VS reaches −72.48 V in that case. The simulated 30AY negative cases also exceed the −65 V OUT−VS differential limit even though their A pin stays above −65 V. The 39AY short pulse reaches −75.97 V at A, −104.41 V at OUT−VS and 103.54 V across Q2. Simulated Pulse 1 reaches −82.36 V at OUT−VS. These sensitivities show why each pin needs a separate hot/transient check. See [Vishay BZG03B-M, Table 1](https://www.vishay.com/docs/86573/bzg03b-m-serie.pdf#page=2).

The 100 V STD105N10F7AG fails as the input cutoff FET for unsuppressed 200 V. The AEC-Q101 250 V STD18NF25 screens with +50.027 V simulated Q1 voltage margin. A hot repetitive SOA margin remains undetermined. The plotted single-pulse SOA is specified with a 25 °C case, and the modeled pulse integral does not cover the simultaneous VDS/ID trajectory, transient junction heating, ringing or retry cycling. Evaluate the full gate/current envelope on the actual load before selecting a part. See [ST STD18NF25, Fig. 1 and 2](https://www.st.com/resource/en/datasheet/std18nf25.pdf#page=5).

Keep the existing D1/U8/Q1 review geometry under hold. Rework the VS clamp and negative differential path, then qualify the selected cutoff and reverse-blocking MOSFETs, pulse absorption and 9 V operation against the released U1 converter. The 14 vendor-dependent interfaces and fabrication remain **PHYSICAL_GATE_OPEN**.

### Copper review

Pod routes include the VIN and TVS return, reverse controller, shield probe, sensor supplies and grounds, and TIMEPULSE_RAW up to R1. Glasses SCL, SDA, VDD and return traverse both bends as straight traces. Vias remain on rigid islands. All 23 original unrouted connections are closed between placed pads. Single-ended stubs to unplaced parts are invisible to a ratsnest count. PCB release still needs the blocked parts, power planes, return paths, sensor bypass and pull-ups, conductor sizing, thermal and mechanical reviews, and controlled-impedance RF and differential routing. Repeat parity DRC after each expansion.

## Current assignment review

ERC reports the sheet result. **Placed** means the footprint, fields and net mapping match and geometry is clear. Antenna boundaries have no procurement item. **Missing** means no footprint was placed. The final column names the remaining selection or design step.

| Board | RefDes | Part number or block | Datasheet package | Assigned KiCad footprint | ERC | DRC | Remaining work |
|---|---|---|---|---|---|---|---|
| Pod | J1 | B4P-VH | JST VH, 4 poles, 3.96 mm pitch | RV:JST_B4P-VH_Vertical | Clear | Placed | Confirm mating harness, current and enclosure. Keep pin 3 isolated. |
| Pod | D1 | SM15T39CAY | SMC | RV:ST_SM15T39CAY_SMC | Clear | Placed | SURGE_HOLD. No approved drop-in. |
| Pod | Q1 | STD105N10F7AG | DPAK A2 | RV:ST_STD105N10F7AG_DPAK_A2 | Clear | Placed | Check SOA and tab heat spreading. |
| Pod | U8 | LM74700QDBVRQ1 | DBV | RV:TI_LM74700Q1_DBV | Clear | Placed | Verify reverse events and absolute ratings. |
| Pod | C1 | CGA3E3X7R1H224K080AB | 0603 | RV:C_0603_1608Metric | Clear | Placed | Check charge pump bias. |
| Pod | C2 | CGA5L2X7R2A105K160AA | 1206 | RV:C_1206_3216Metric | Clear | Placed | Check input bias. |
| Pod | C3 | CGA5L2X7R2A105K160AA | 1206 | RV:C_1206_3216Metric | Clear | Placed | Check output bias. |
| Pod | TP1 | 5015 | SMT | RV:Keystone_5015 | Clear | Placed | Confirm chassis bond. |
| Pod | U1 | Power tree | Multiple, LP87745-Q1 option | — | Clear | Missing | Separate upstream converter and PMIC, select OTP, map individual rails. |
| Pod | U2 | AWR2944 | ALT FCBGA-266 | — | Clear | Missing | Reconcile the 16 logical pins with the ball map, straps and individual RF channels. |
| Pod | AE1 | Rogers antenna | Etched array | — | Clear | Missing | Define stackup and feed geometry. The aperture is a keepout. |
| Pod | U3 | OX08B40 or IMX585 | Unselected | — | Clear | Missing | Select sensor or module and connector interface. |
| Pod | U4 | i.MX 8M Plus | Variant open | — | Clear | Missing | Resolve SoC or module and expand supply, SPI, CSI and PCIe pins. |
| Pod | J2 | Hailo-8L M.2 | Socket open | — | Clear | Missing | Choose key, height, retention and sideband pins. |
| Pod | U5 | ICM-42688-P | 14-LGA | RV:TDK_ICM-42688-P_LGA14 | Clear | Placed | Verify chassis axes and clock. |
| Pod | U6 | MAX-M10S | 18 LCC | RV:u-blox_MAX-M10S_LCC18 | Clear | Placed | Validate GNSS antenna path, stencil and PPS loading. |
| Pod | U7 | Wi-Fi + BLE | Module open | — | Clear | Missing | Select module, RF port and host pins. |
| Pod | AE2 | Shared antenna zone | Keepout | — | Clear | Zone | Specify separate GNSS and radio networks. |
| Pod | R1 | CRCW06031K00FKEA | 0603 / 1608 | RV:R_0603_1608Metric | Clear | Placed | Measure PPS edges. |
| Glasses | BT1 | 0.85 Wh cell | Pouch interface open | — | Clear | Missing | Specify cell, contacts, protection, polarity and NTC. |
| Glasses | U1 | Charger and fuel gauge | Multiple | — | Clear | Missing | Freeze charger, gauge and passives. |
| Glasses | U2 | Safety MCU | Variant open | — | Clear | Missing | Map clocks, supplies, peripherals and reset. |
| Glasses | U3 | Independent watchdog | Unselected | — | Clear | Missing | Split dual progress supervision from reset and timeout network. |
| Glasses | Q1 | Default-off display cut | Multiple | — | Clear | Missing | Six logic connections require gating and a physical switch. |
| Glasses | U4 | JBD4UM480P driver | Interface open | — | Clear | Missing | Obtain vendor pin map, flex and driver package. |
| Glasses | U5 | TMP112AIDRLR | DRL SOT-563 | RV:TI_DRL0006A_SOT563 | Clear | Placed | Left, ADD0 to ground. |
| Glasses | U6 | TMP112AIDRLR | DRL SOT-563 | RV:TI_DRL0006A_SOT563 | Clear | Placed | Right, ADD0 to VDD. |
| Glasses | U7 | VEML7700-TT | Top view SMD-4 | RV:Vishay_VEML7700_TT | Clear | Placed | Confirm lens window and field of view. |
| Glasses | U8 | ICM-42688-P | 14-LGA | RV:TDK_ICM-42688-P_LGA14 | Clear | Placed | Check rigid brow axes, flex strain and clock. |
| Glasses | U9 | BLE + Wi-Fi | Module open | — | Clear | Missing | Select exact module and define interface and antenna clearance. |
| Glasses | AE1 | Temple antenna | Keepout | — | Clear | Zone | Obtain antenna geometry and verify head loading. |

## Land patterns and pin decisions

[Project library](../hardware/kicad/footprints/RV.pretty/) dimensions below are in millimetres. Courtyards are explicit review envelopes in the library. Validate them against the assembler's rules before release. Inductors, oscillators, mounting holes and fiducials remain outside this review. Add these only after assigning real parts and mechanical datums.

* **J1 and R1.** [JST VH](https://www.jst-mfg.com/product/index.php?lang=2&series=786) vertical connector, centred origin, 1.7 drill and 2.7 copper. Compare KiCad `JST_VH_B4P-VH_1x04_P3.96mm_Vertical`. [Vishay D11](https://www.vishay.com/docs/74254/74254.pdf#page=10) 1 kΩ, nominal 0603 reflow pads 0.8 × 0.95 on 1.65 centres. R1 remains the numeric schematic alias of `R_PPS_1K`.
* **IMUs.** [TDK DS-000347, pp. 20, 55–56](https://product.tdk.com/system/files/dam/doc/product/sensor/mortion-inertial/imu/data_sheet/ds-000347-icm-42688-p-v1.6.pdf#page=20) gives a 3 × 2.5 body, 0.5 pitch and nominal 0.475 × 0.25 terminals. The proposed 1:1 lands need assembly review. Both IMUs use pin 7 grounded, pin 9 CLKIN and four separate SPI nets at pins 1, 12, 13 and 14. Interrupt 1 is unused in this polling configuration. The [SiT1533 drawing](https://www.sitime.com/datasheet/SiT1533#page=10) is a library alternative only. Do not parallel a second source with the controller clock.
* **GNSS.** [u-blox R05, Figs. 30–31](https://content.u-blox.com/sites/default/files/MAX-M10S_IntegrationManual_UBX-20053088.pdf#page=82) gives the 9.7 × 10.1 envelope, 1.1 pitch, four narrower outer pads and T-shaped stencil. The candidate uses a 3.3 V timing-only interface, no backup battery and open VIO_SEL. Validate stencil thickness and solder mask with the fabricator.
* **Temperature and ambient light.** [TI TMP112 Table 5-1](https://www.ti.com/lit/ds/symlink/tmp112.pdf#page=4) maps SCL, ground, ALERT, ADD0, supply and SDA to pins 1–6. Use the 0.5 pitch DRL package. The original two ground straps would collide at 0x48. U6 now selects 0x49. [Vishay 84286, pp. 1 and 10](https://www.vishay.com/docs/84286/veml7700.pdf#page=10) shows top-view 1.27 pitch with 0.7 × 1.6 lands. Add pull-ups, bypass components and thermal placement constraints after the rail and gate design is released.
* **Radar and PMIC.** A separate, unplaced [ALT0266A land pattern](https://www.ti.com/lit/ds/symlink/awr2944.pdf#page=91) records the 266-ball grid. Review [LP877451A1RXVRQ1](https://www.ti.com/product/LP87745-Q1/part-details/LP877451A1RXVRQ1) against the [RXV0028A package drawing](https://www.ti.com/lit/ds/symlink/lp87745.pdf#page=11). The unplaced `TI_RXV0028A_VQFN-HR28` candidate uses a 4.5 × 5 body, 0.5 pitch, stepped corner lands, a fused 5/19 connection and split paste openings. Verify the common net, thermal via, stencil and mask against the selected PMIC variant before use. The PR #53 audit loaded the original nine library files and counted 28 unique PMIC contacts and 266 radar balls. Neither package maps to the corresponding aggregate block.
* **Net classes.** The patterns now include the root sheet slash. KiCad XML assigns RF50 on the antenna, GNSS and radar labels and DIFF100 on the CSI-2 and PCIe pairs. Verify these again after routing.

## Pod power and radar · S08, S11

The [research synthesis, §§01 and 27](RESEARCH_SYNTHESIS_35_PAPERS.md) distinguishes the project’s 77–81 GHz operating band from the silicon’s 76–81 GHz capability. AWR2944 supports four TX and four RX. The 13.5 dBm transmitter specification and −95 dBc/Hz VCO2 phase noise at 1 MHz offset are component data. Confirm the chosen VCO2 range for the upper band edge and measure radiated performance with the installed antenna and enclosure. [TI SWRS273E, pp. 1–3 and 39, note 4](https://www.ti.com/lit/ds/symlink/awr2944.pdf#page=39)

U2’s BOM description matches the ALT 266-ball, 12 × 12 mm package at 0.65 mm pitch. Its symbol exposes only 16 logical pins. Lock the orderable suffix and silicon revision, check [TI SWRZ102C](https://www.ti.com/lit/er/swrz102c/swrz102c.pdf), then reconcile every ball against the [package drawing](https://www.ti.com/lit/ds/symlink/awr2944.pdf#page=90). There are no BGA pads, fanout, decouplers, reference clock, strap network or reset path to inspect.

The XML connects 13 supply labels from U1 to U2. The following table groups them by rail. The voltage windows come from [Rev. E §6.4](https://www.ti.com/lit/ds/symlink/awr2944.pdf#page=35). Verify at the receiving balls across temperature, switching loads and startup.

| Domain | U2 logical labels before voltage suffix | Recommended range |
|---|---|---|
| RF | VDDA_10RF1, VDDA_10RF2 | 0.95–1.05 V |
| Digital and SRAM | VDD, VDD_SRAM, VNWA | 1.14–1.26 V |
| Analog, clock and I/O | VDDA_18CLK, VDDA_18PM, VDDA_18BB, VDDA_18VCO, VIOIN_18, VIOIN_18CSI, VIOIN_18LVDS | 1.71–1.89 V |
| VIOIN | VIOIN_3V3 in this design | 3.135–3.465 V, or 1.71–1.89 V if redesigned for 1.8 V I/O |

Rev. E §6.4 and the pin diagram use `VDDA_18PM`, while Table 6-1 prints `VIN_18PM`. Resolve that alias against the selected package before library release. Check the frequency-dependent ripple limits, including 3 µV RMS on RF and 300 µV RMS on VCO/IF at a 1 MHz sinusoidal disturbance. VPP stays disabled outside OTP programming. Hold NRESET until the applicable rails and SOP lines stabilize. [TI §§6.5–6.6](https://www.ti.com/lit/ds/symlink/awr2944.pdf#page=37) and [§6.10, Fig. 6-2](https://www.ti.com/lit/ds/symlink/awr2944.pdf#page=41)

U1 is a generic power tree. TI recommends the [LP87745-Q1](https://www.ti.com/product/LP87745-Q1) with 3.0–4.0 V input, nominal 3.3 V. A regulated upstream supply is necessary. Specify the OTP variant, buck assignments, current margins, filtering, watchdog and SPI configuration. Trace nRSTOUT (pin 6) and nINT (pin 7) physically and inject startup, brownout and fault cases. [TI SNVSC48B, pp. 3–4](https://www.ti.com/lit/ds/symlink/lp87745-q1.pdf#page=4)

## Crank and load dump · C-05, S08

In the KiCad pod, D1 shunts VIN to ground during a surge. U8 drives Q1 between J1 and the unresolved U1 converter stage. The [Pi carrier BOM](../hardware/pcb/carrier/BOM.csv) and [hold-up proposal](../hardware/pcb/POWER_HOLDUP.md) describe a separate implementation.

* **Cold crank.** The project stimulus is 2.8 V for 50 ms. The carrier [LM70880-Q1, §7.3.1](https://www.ti.com/lit/ds/symlink/lm70880-q1.pdf#page=12) operates from 4.5–80 V and steps down. It cannot sustain 5 V by itself at 2.8 V. Verify reserve charging, isolation, reverse current, ESR, current limiting and the shutdown latch under repeated cold starts. The §27 reserve figure is a project target. Instrument the input, reserve, SYS5, reset and inhibit throughout the event.
* **Transient envelope.** [TI SNOAAA1, Table 1](https://www.ti.com/lit/ab/snoaaa1/snoaaa1.pdf#page=1) gives typical ISO 16750-2 unsuppressed Test A source envelopes of 79–101 V, 0.5–4 Ω, 40–400 ms for 12 V systems and 151–202 V, 1–8 Ω, 100–350 ms for 24 V systems. These can exceed the buck’s 87.5 V absolute maximum. Agree the actual ISO edition and OEM pulse combinations, suppressed Test B, reverse polarity and distinct ISO 7637-2 conducted pulses. Legacy 5a/5b names alone do not define an acceptance test.
* **Protection gap.** Carrier D1/D2 use opposed [LDP01-35AY devices, p. 3](https://www.st.com/resource/en/datasheet/ldp01-35ay.pdf#page=3). Each has 30 V reverse stand-off and 35 V typical breakdown. The pair must tolerate the specified 32 V continuous maximum without relying on nominal breakdown. Check hot leakage and margin or reselect. Validate pulse energy, fuse coordination, ringing, the [LM74700-Q1 controller](https://www.ti.com/product/LM74700-Q1) and [CSD19536KTT MOSFET](https://www.ti.com/product/CSD19536KTT) safe operating area. No survival result is available.

## Timebase and PPS · D6, S06, S09

* **ICM-42688-P.** Pod U4 → U5 and glasses U2 → U8 each declare `IMU_CLKIN_32K` at the IMU’s shared pin 9. Verify the physical drivers, voltage domains and clock continuity. Check `RTC_MODE=1` (bank 0, 0x4D bit 2) and `PIN9_FUNCTION=10b` (bank 1, 0x7B bits 2–1). A nominal 200 Hz setting gives `200 × 32.768 / 32 = 204.8 Hz`. For TMST_RES=0 scale FIFO deltas by 32.768 divided by the actual clock in kHz. For TMST_RES=1 multiply by the RTC period. Retiming to the D6 200 Hz grid still requires measured drift, skew and clock-loss tests. The Pi carrier J4/J5 omit CLKIN. [TDK DS-000347 v1.6, §§12.5–12.7](https://product.tdk.com/system/files/dam/doc/product/sensor/mortion-inertial/imu/data_sheet/ds-000347-icm-42688-p-v1.6.pdf#page=58) and [synthesis §29](RESEARCH_SYNTHESIS_35_PAPERS.md)
* **MAX-M10S.** [u-blox R08, Table 10 note 15](https://content.u-blox.com/sites/default/files/MAX-M10S_DataSheet_UBX-20035208.pdf#page=9) confirms an **internal** 1 kΩ link from pin 4 TIMEPULSE to pin 18 SAFEBOOT_N. The pod separately specifies U6.4 → TIMEPULSE_RAW → R1 (1 kΩ) → PPS → U4.8 by design. BOM and constraints use `R_PPS_1K` where the schematic reference is `R1`. The audit resolves that alias. The carrier J9 connects PPS directly, with R3/R4 on UART. Check startup levels, loading, pulse edges and hardware capture on each implementation. The expanded symbol maps 1/2/3 to GND/TXD/RXD, 7/8 to V_IO/VCC and 11 to RF_IN. Route a data interface if time-of-day messages are required. [Synthesis §30](RESEARCH_SYNTHESIS_35_PAPERS.md)

## RF, signal integrity and BOM release

* **Feed.** The single RF_77G connection collapses the TX/RX array. The pod’s 1.6 mm overall thickness and RO4350B L1 / ground L2 proposal leave dielectric height, foil roughness, plating and mask unspecified. [Rogers RO4350B](https://www.rogerscorp.com/advanced-electronics-solutions/ro4000-series-laminates) gives process Dk 3.48 ± 0.05 and design Dk 3.66. Obtain a fabricator stack and band-specific data before accepting 0.22 mm as a 50 Ω feed. Model transitions, coupling, phase, loss and return paths, then correlate coupons and chamber measurements. [Rogers on mmWave materials, p. 14](https://www.rogerscorp.com/-/media/project/rogerscorp/documents/advanced-electronics-solutions/english/general/autonomous-driving-design-technology-ebook.pdf#page=14)
* **High-speed pairs.** The pod groups CSI-2 and PCIe into one 100 Ω class at 0.15 mm width and 0.18 mm gap. Its CSV specifies ≤0.15 mm skew, while the custom rules check width and gap only. Expand lanes, clocks, PCIe TX/RX, AC coupling and sidebands. Check both endpoints and the connector for each target and validate delay, discontinuities and eye margin. The [NXP i.MX 8M Plus guide](https://community.nxp.com/pwmxy87654/attachments/pwmxy87654/imx-processors/221106/1/IMX8MPHDG-2.pdf#page=9) also shows why U4’s single V5 supply is insufficient for a bare SoC.
* **Release blockers.** The project minima of 0.15 mm clearance and 0.13 mm track width need reconciliation with the pod’s provisional 0.10 mm BGA rules. Resolve U3’s camera alternative, radio and GNSS antenna sharing, and module versus bare-device choices. On the glasses, define rigid and flex stack regions, bend limits and ground continuity, then verify the independent watchdog, default-off display gate, thermal trips and cell protection. Both BOMs need orderable variants, complete passives and protection, verified pin maps and footprints. Repeat ERC, parity and routed DRC before fabrication review.
