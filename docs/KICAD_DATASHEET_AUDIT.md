# KiCad and datasheet audit · RoadVision v4

**Fabrication hold · PHYSICAL_GATE_OPEN.** Both designs contain block schematics, board outlines and keepouts. Neither has component placement or routed copper. The only prequalification here applies to the individual checks marked `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)`. No hardware, radio compliance, functional safety or manufacturing approval follows.

## What KiCad checked

Use `python scripts/hardware/kicad_audit_v4.py` with KiCad CLI 10.0.9 on PATH. It copies the design files to `build/twin_v4/pcb/<project>/`, exports XML and runs ERC and DRC with all severities, exit codes for violations and schematic parity enabled on DRC. The [summary](reports/twin_v4/kicad.json) records the findings. The source boards stay untouched. KiCad MCP was unavailable in this session.

| Observation | [Pod](../hardware/kicad/pod_awr2944_ro4350b/) | [Glasses](../hardware/kicad/glasses_rigid_flex/) |
|---|---:|---:|
| Schematic components / named nets | 13 / 32 | 12 / 18 |
| XML net records including intentional no-connects | 33 | 18 |
| PCB net records including empty net 0 / named nets | 34 / 33 | 19 / 18 |
| Keepouts / footprints / tracks / vias | 2 / 0 / 0 / 0 | 3 / 0 / 0 / 0 |
| BOM rows / unassigned footprints | 13 / 13 | 12 / 12 |
| ERC issues / exit code | 0 / 0 | 0 / 0 |
| DRC geometry / unconnected items | 0 / 0 | 0 / 0 |
| DRC missing-footprint parity warnings / exit code | 13 / 5 | 12 / 5 |

**ERC only — VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN).** The symbols use passive pins, which limit electrical direction and driver checks. The reports list four ignored ERC checks and five ignored DRC checks. All 25 components lack corresponding footprints. There are no pads for a connectivity test and no routes for spacing, skew or impedance validation. Both parity checks remain open.

The pod’s extra PCB name `CAN_NC` is an intentional no-connect on J1.3 in the XML. Preserve that isolation. After removing the root sheet prefix for comparison, inspect the exported net classes separately. The seven targeted pod nets and the glasses ANT_RF export as `Default`, despite `RF50` and `DIFF100` patterns in the project files. Ensure the intended names resolve after updating the board from the schematic.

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
* **MAX-M10S.** [u-blox R08, Table 10 note 15](https://content.u-blox.com/sites/default/files/MAX-M10S_DataSheet_UBX-20035208.pdf#page=9) confirms an **internal** 1 kΩ link from pin 4 TIMEPULSE to pin 18 SAFEBOOT_N. The pod separately routes U6.4 → TIMEPULSE_RAW → R1 (1 kΩ) → PPS → U4.8 by design. BOM and constraints use `R_PPS_1K` where the schematic reference is `R1`. Reconcile both files. The carrier J9 connects PPS directly, with R3/R4 on UART. Check startup levels, loading, pulse edges and hardware capture on each implementation. The pod symbol also assigns pins 1/2/3 to supply/ground/RF whereas the real pins are GND/TXD/RXD. Replace the abstract symbol, including VCC, V_IO, RF_IN and data interface, before pin mapping. [Synthesis §30](RESEARCH_SYNTHESIS_35_PAPERS.md)

## RF, signal integrity and BOM release

* **Feed.** The single RF_77G connection collapses the TX/RX array. The pod’s 1.6 mm overall thickness and RO4350B L1 / ground L2 proposal leave dielectric height, foil roughness, plating and mask unspecified. [Rogers RO4350B](https://www.rogerscorp.com/advanced-electronics-solutions/ro4000-series-laminates) gives process Dk 3.48 ± 0.05 and design Dk 3.66. Obtain a fabricator stack and band-specific data before accepting 0.22 mm as a 50 Ω feed. Model transitions, coupling, phase, loss and return paths, then correlate coupons and chamber measurements. [Rogers on mmWave materials, p. 14](https://www.rogerscorp.com/-/media/project/rogerscorp/documents/advanced-electronics-solutions/english/general/autonomous-driving-design-technology-ebook.pdf#page=14)
* **High-speed pairs.** The pod groups CSI-2 and PCIe into one 100 Ω class at 0.15 mm width and 0.18 mm gap. Its CSV specifies ≤0.15 mm skew, while the custom rules check width and gap only. Expand lanes, clocks, PCIe TX/RX, AC coupling and sidebands. Check both endpoints and the connector for each target and validate delay, discontinuities and eye margin. The [NXP i.MX 8M Plus guide](https://community.nxp.com/pwmxy87654/attachments/pwmxy87654/imx-processors/221106/1/IMX8MPHDG-2.pdf#page=9) also shows why U4’s single V5 supply is insufficient for a bare SoC.
* **Release blockers.** The project minima of 0.15 mm clearance and 0.13 mm track width need reconciliation with the pod’s provisional 0.10 mm BGA rules. Resolve U3’s camera alternative, radio and GNSS antenna sharing, and module versus bare-device choices. On the glasses, define rigid and flex stack regions, bend limits and ground continuity, then verify the independent watchdog, default-off display gate, thermal trips and cell protection. Both BOMs need orderable variants, complete passives and protection, verified pin maps and footprints. Repeat ERC, parity and routed DRC before fabrication review.
