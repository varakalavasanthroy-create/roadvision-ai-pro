# KiCad and datasheet audit · RV-22

**Fabrication hold · PHYSICAL_GATE_OPEN.** The two interface schematics at the [PR #51 merge](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/commit/eebf2afdc1e134dc4e9196aae3029c40562ba480) had 25 unplaced references. Eight now have candidate part numbers, pin maps and review placements. Seventeen remain unresolved. Procurement, routing, stencil release and assembly are on hold. The separate carrier design is outside this change.

The [historical Run 9 inputs](../validation/virtual_lab/run9_inputs/) retain their original SHA-256 values for reproducibility. The [Run 9 evidence](../validation/virtual_lab/run9_kicad.json) applies only to the original empty boards. The current KiCad evidence below binds the new input files separately.

## Reproduce the review

Run `python scripts/hardware/kicad_audit_v4.py` with KiCad CLI 10.0.9 on PATH. It copies the projects and local footprint library to `build/twin_v4/pcb/`, exports XML and KiCad positions, checks all severities and includes schematic parity in DRC. Compare the [reviewed summary](reports/twin_v4/kicad.json) and the two manifests against the generated files. The command records KiCad's nonzero DRC exit codes. A completed audit can still block fabrication.

| KiCad check | [Pod](../hardware/kicad/pod_awr2944_ro4350b/) | [Glasses](../hardware/kicad/glasses_rigid_flex/) |
|---|---:|---:|
| References / placed / missing | 13 / 4 / 9 | 12 / 4 / 8 |
| Named nets / explicit NC nets | 35 / 17 | 21 / 5 |
| Keepouts / tracks / vias | 2 / 0 / 0 | 3 / 0 / 0 |
| ERC violations / exit code | 0 / 0 | 0 / 0 |
| Geometry violations | 0 | 0 |
| Open connections / missing footprints / other parity issues | 9 / 9 / 0 | 14 / 8 / 0 |
| DRC exit code | 5 | 5 |

KiCad MCP independently listed four placements on each board, passed both ERC checks and reported 18 and 22 DRC findings respectively. Only ERC and the checked geometry qualify as **VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)**. Most pins are still passive, including the aggregate supplies. ERC cannot prove power sequencing, control polarity or driver sufficiency. No new exclusions or power flags were added. See the JSON for KiCad's ignored check categories.

The [pod BOM](../hardware/kicad/pod_awr2944_ro4350b/BOM.csv), [placement CSV](../hardware/kicad/pod_awr2944_ro4350b/review_cpl.csv) and [pin manifest](../hardware/kicad/pod_awr2944_ro4350b/footprint_manifest.json) have corresponding [glasses BOM](../hardware/kicad/glasses_rigid_flex/BOM.csv), [placement CSV](../hardware/kicad/glasses_rigid_flex/review_cpl.csv) and [pin manifest](../hardware/kicad/glasses_rigid_flex/footprint_manifest.json) files. Each manifest includes the SHA-256 of each assigned library file with LF line endings. CSV coordinates are millimetres in KiCad's front-side position convention, with Y negated from the PCB editor. All rotations are degrees. These preliminary locations permit spacing review only. The CSV includes the through-hole header for reference.

## 25-component assignment review

ERC reports the sheet result. **Placed** means the footprint, fields and net mapping match and geometry is clear. Open copper still blocks DRC on each board. **Missing** means no footprint was placed. The final column names the remaining selection or design step.

| Board | RefDes | Part number or block | Datasheet package | Assigned KiCad footprint | ERC | DRC | Remaining work |
|---|---|---|---|---|---|---|---|
| Pod | J1 | B4P-VH | JST VH, 4 poles, 3.96 mm pitch | RV:JST_B4P-VH_Vertical | Clear | Placed | Confirm mating harness, current and enclosure. Keep pin 3 isolated. |
| Pod | D1 | TVS + reverse MOSFET | Multiple | — | Clear | Missing | Split the protection circuit into discrete references and rate at 32 V and transients. |
| Pod | U1 | Power tree | Multiple, LP87745-Q1 option | — | Clear | Missing | Separate upstream converter and PMIC, select OTP, map individual rails. |
| Pod | U2 | AWR2944 | ALT FCBGA-266 | — | Clear | Missing | Reconcile the 16 logical pins with the ball map, straps and individual RF channels. |
| Pod | AE1 | Rogers antenna | Etched array | — | Clear | Missing | Define stackup and feed geometry. The aperture is a keepout. |
| Pod | U3 | OX08B40 or IMX585 | Unselected | — | Clear | Missing | Select sensor or module and connector interface. |
| Pod | U4 | i.MX 8M Plus | Variant open | — | Clear | Missing | Resolve SoC or module and expand supply, SPI, CSI and PCIe pins. |
| Pod | J2 | Hailo-8L M.2 | Socket open | — | Clear | Missing | Choose key, height, retention and sideband pins. |
| Pod | U5 | ICM-42688-P | 14-LGA | RV:TDK_ICM-42688-P_LGA14 | Clear | Placed | Verify chassis axes and clock. |
| Pod | U6 | MAX-M10S | 18 LCC | RV:u-blox_MAX-M10S_LCC18 | Clear | Placed | Validate GNSS antenna path, stencil and PPS loading. |
| Pod | U7 | Wi-Fi + BLE | Module open | — | Clear | Missing | Select module, RF port and host pins. |
| Pod | AE2 | Shared antenna zone | Keepout | — | Clear | Missing | Split GNSS and radio paths, specify antenna networks. |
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
| Glasses | AE1 | Temple antenna | Keepout | — | Clear | Missing | Obtain antenna geometry and verify head loading. |

## Land patterns and pin decisions

[Project library](../hardware/kicad/footprints/RV.pretty/) dimensions below are in millimetres. Courtyards are explicit review envelopes in the library. Validate them against the assembler's rules before release. No separate inductor, capacitor, test point, oscillator, mounting hole or fiducial reference exists among the 25. Add these only after assigning real parts and mechanical datums.

* **J1 and R1.** [JST VH](https://www.jst-mfg.com/product/index.php?lang=2&series=786) vertical connector, centred origin, 1.7 drill and 2.7 copper. Compare KiCad `JST_VH_B4P-VH_1x04_P3.96mm_Vertical`. [Vishay D11](https://www.vishay.com/docs/74254/74254.pdf#page=10) 1 kΩ, nominal 0603 reflow pads 0.8 × 0.95 on 1.65 centres. R1 remains the numeric schematic alias of `R_PPS_1K`.
* **IMUs.** [TDK DS-000347, pp. 20, 55–56](https://product.tdk.com/system/files/dam/doc/product/sensor/mortion-inertial/imu/data_sheet/ds-000347-icm-42688-p-v1.6.pdf#page=20) gives a 3 × 2.5 body, 0.5 pitch and nominal 0.475 × 0.25 terminals. The proposed 1:1 lands need assembly review. Both IMUs use pin 7 grounded, pin 9 CLKIN and four separate SPI nets at pins 1, 12, 13 and 14. Interrupt 1 is unused in this polling configuration. The [SiT1533 drawing](https://www.sitime.com/datasheet/SiT1533#page=10) is a library alternative only. Do not parallel a second source with the controller clock.
* **GNSS.** [u-blox R05, Figs. 30–31](https://content.u-blox.com/sites/default/files/MAX-M10S_IntegrationManual_UBX-20053088.pdf#page=82) gives the 9.7 × 10.1 envelope, 1.1 pitch, four narrower outer pads and T-shaped stencil. The candidate uses a 3.3 V timing-only interface, no backup battery and open VIO_SEL. Validate stencil thickness and solder mask with the fabricator.
* **Temperature and ambient light.** [TI TMP112 Table 5-1](https://www.ti.com/lit/ds/symlink/tmp112.pdf#page=4) maps SCL, ground, ALERT, ADD0, supply and SDA to pins 1–6. Use the 0.5 pitch DRL package. The original two ground straps would collide at 0x48. U6 now selects 0x49. [Vishay 84286, pp. 1 and 10](https://www.vishay.com/docs/84286/veml7700.pdf#page=10) shows top-view 1.27 pitch with 0.7 × 1.6 lands. Add pull-ups, bypass components and thermal placement constraints after the rail and gate design is released.
* **Radar and PMIC.** A separate, unplaced [ALT0266A land pattern](https://www.ti.com/lit/ds/symlink/awr2944.pdf#page=91) records the 266-ball grid. Review [LP877451A1RXVRQ1](https://www.ti.com/product/LP87745-Q1/part-details/LP877451A1RXVRQ1) against the [RXV0028A package drawing](https://www.ti.com/lit/ds/symlink/lp87745.pdf#page=11). The unplaced `TI_RXV0028A_VQFN-HR28` candidate uses a 4.5 × 5 body, 0.5 pitch, stepped corner lands, a fused 5/19 connection and split paste openings. Verify the common net, thermal via, stencil and mask against the selected PMIC variant before use. KiCad loaded the nine library files and counted 28 unique PMIC contacts and 266 radar balls. Neither package maps to the corresponding aggregate block.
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

The KiCad pod shows J1 → D1 → U1 only. The [Pi carrier BOM](../hardware/pcb/carrier/BOM.csv) and [hold-up proposal](../hardware/pcb/POWER_HOLDUP.md) describe a separate implementation.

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
