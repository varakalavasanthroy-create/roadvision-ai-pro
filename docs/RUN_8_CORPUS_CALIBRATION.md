# Run 8 · Local corpus and calibration

**Release decision** · Keep physical qualification, independent review and regulatory sign-off open. The repository contains the Run 8 software changes on top of `a4c8961` and existing local simulator work. Architecture C and the approved D1–D6 wording are unchanged.

[Coverage report](../research/analysis/corpus_coverage_report.json) · [Evidence and test IDs](evidence_register_v2.json) · [Requirements](RTM_V2.csv) · [Calibration inputs](../config/silicon_datasheet_baselines.yaml) · [MATLAB output](../simulation/matlab/outputs/summary.json)

## Source inventory

The [source audit](RUN_8_SOURCE_AUDIT.md) accounts for all 39 original Drive items. The 36 unique PDFs include all six in the earlier local ZIP. Two extra copies of PAPER-009 matched SHA-256 and were moved to recoverable Drive Trash. The remaining item is a restricted dataset archive. Three local references bring the corpus to **39 distinct PDFs with 39 hash-matched cards**.

| Local ID | Use in this revision | Review limit |
| --- | --- | --- |
| DS-001 | TI AWR2944, SWRS273E. Device inputs and interface checks | PDF pp. 1, 32, 35, 37, 39, 41, 85 and 90. Confirm the exact orderable before layout. |
| PAPER-008 | Thermal comparisons | PDF pp. 1–2 and 13–15. The study's reference conditions differ from the RoadVision fixture. |
| PAPER-002 | Fog droplet distribution and visibility | PDF pp. 1, 5–6. No range guarantee. |
| DS-002, DS-003 | Dual IMU clocking and GNSS timing | See D6 and the pin 4 notes below. |
| REG-001–004 | RF measurement conditions, product category and 2024 crash totals | Internal filing checklist and source reconciliation only. |
| PAPER-015, DS-008, DS-010 | Inventory and review cards | No baseline hardware, model or training substitution. |

Run 8 uses the `RUN8_LOCAL` namespace. An ID in the original [45-entry discovery register](../research/manifest/evidence_register_v2.json) can refer to a different title. Match the local path and hash before using a reference. The [companion index](evidence_register_v2.json) maps each change to requirements, files and test functions. Only source-backed silicon fields receive `DATASHEET_CALIBRATED`. Model arithmetic uses `ANALYTICAL_PASS` and executable checks use `SIL_HARNESS_PASS`.

### Corpus handling and IP-011

- Previously, the local fetcher knew selected discovery records. The importer now accepts the 36 specified PDF names and three optional references, canonical renames and Drive copies from local folders or ZIP parts. It checks the PDF envelope, deduplicates by SHA-256, refuses conflicting replacements and retains existing locks. A synthetic delivery exercised all 36 names, both numbered duplicates, the scanned-card fallback and a nested restricted archive.
- A PDF without a text layer receives a `SCANNED_IMAGE_PDF_METADATA_ONLY` card with page count, size, digest and a manual review requirement. REG-006 follows this path. The other local references supplied PAPER-007, PAPER-017 and REG-005. PAPER-017 is a research article and grants no permission to train on the dataset.
- The previous conditional N-RDD2024 route is on hold. IP-011 now denies RDD2022 (10.6084/m9.figshare.21431547), its archive `21431547.zip`, and N-RDD2024 (10.17632/27c8pwsd6v.5), including spelling and DOI aliases. The stated concern is potential upstream Share-Alike obligations on relabeled photographs. Written clearance is outstanding for both. This is a project quarantine decision.
- The importer rejects `21431547.zip` before extracting any payload. The 13,267,425,313-byte archive remains in Drive pending confirmation at its scan warning. The [register](evidence_register_v2.json) records the expected SHA-256 from Drive. A local digest match in the ignored `datasets/rnd_sandbox/rdd2022/` directory is required before removing the source copy. No N-RDD2024 image archive was supplied.

## Calibration changes

### Radar and timing

| Parameter | Before | Run 8 value and scope |
| --- | --- | --- |
| AWR2944 | Generic output assumptions | DS-001 pp. 1 and 39. 76–81 GHz hardware, 4 TX and 4 RX. Model one active TX at 13.5 dBm, 12 dB NF, VCO2 −95 dBc/Hz at 1 MHz. The project sweep is 77–81 GHz within the 76.5–81 GHz VCO2 setting. |
| IF and sampling | 4 GHz sweep used for a 70 m echo | An 80 µs ramp gives about 23.35 MHz at 70 m, above the 15 MHz analog IF limit. Retain the 4 GHz spectral test (3.747 cm ideal resolution). Use 1 GHz for the simulated long-range sequence (14.990 cm, 37.5 Msps, 12.512 MHz at 150 m and 7.2 m/s closing). |
| Modeled EIRP | 43.229 dBm average, 48 dBm peak | 35.229 dBm average and 40 dBm peak using **assumed** 26.5 dBi net gain and a Hann envelope. Ideal maximum outside-band bin changed from −101.999 to −109.999 dBm/MHz. |
| Noise and weather | No receiver floor or phase-noise bin check | −90.239 dBm floor over 15 MHz and −65 dBc in a 1 kHz bin near the offset. The FFT excludes real spurs and broadband phase noise. Rain fixture retains 3.752 dB at 100 m with a separate 2 dB film loss. |
| D1 confirmations | Three frames per profile | 3/3 matched in each synthetic run, 50 ms at 40 Hz and 100 ms at 20 Hz. Full end-to-end timing remains open. |
| Board power and package | Generic supply block | DS-001 pp. 32, 35, 37 and 41. Separate 1.2 V VDD, SRAM and VNWA, 1.8 V I/O, clock and analog rails, selected 3.3 V VIOIN and 1.0 V RF rails. The 266-ball 12 × 12 mm outline has 0.65 mm pitch. Reconcile the FCBGA drawing on p. 90 with ALT FCCSP ordering on p. 85 before assigning a footprint. The U2 breakout rules are provisional until routing, stack-up and fabrication review. |
| MAX-M10S | Direct PPS connection | DS-003, UBX-20035208 R08 pp. 4–5, 7 and 9–11. 25 mW continuous tracking, 1.5 m CEP, −167/−160/−148 dBm tracking, reacquisition and cold start. Secure boot and default 1 PPS. GPS + Galileo supports 10/20 Hz in the two navigation modes versus 3/12 Hz for the default combination including BDS B1I. Pin 4 TIMEPULSE connects internally to pin 18 SAFEBOOT_N through 1 kΩ (p. 9, note 15). The additional external R1 (`R_PPS_1K`, 1 kΩ) on the U6 → U4 path is a board requirement. Verify capture loading and boot behavior on hardware. |

[Range–Doppler and spectral screen](../simulation/matlab/outputs/radar.png) · [Pod connections](../hardware/kicad/pod_awr2944_ro4350b/netlist_constraints.csv) · [Glasses connections](../hardware/kicad/glasses_rigid_flex/netlist_constraints.csv)

REG-001 pp. 6–9 specifies the 77–81 GHz band and 4 GHz maximum emission bandwidth. Average EIRP at 1 MHz RBW must be integrated over the emission bandwidth (50 dBm limit). Peak EIRP uses the peak detector without integration (55 dBm limit). The out-of-band limit is −30 dBm/MHz. The simulation uses an assumed antenna gain and a conservative peak proxy. Actual antenna, detector, spurious and installed RF tests remain open.

### D6 motion model

DS-002 rev. 1.6 pp. 1, 11–12, 18, 20, 24, 58–59 and 94 supports the ICM-42688-P parameters. Both schematics route `IMU_CLKIN_32K` to pin 9 with the CLKIN mux selected. The reference is 32.768 kHz within the 31–50 kHz range. The nominal 200 Hz setting produces **204.8 Hz** at this clock. Timestamp alignment maps both streams to a common 200 Hz fusion grid (125/128). SPI is limited to 24 MHz. VDD and VDDIO are 1.71–3.6 V. The 14-pin 2.5 × 3 mm LGA operates at −40 to 85 °C. Clock skew, actual filter bandwidth and temperature response require bench characterization.

The previous noiseless yaw fixture now uses independent sensor errors and a verified stationary bias update. With one-sided noise density and a 100 Hz ideal bandwidth, square the densities and multiply by bandwidth. The 2.8 mdps/√Hz gyro gives R = 0.000784 (°/s)² per axis. Accelerometer densities 65/65/70 µg/√Hz give 0.000040632, 0.000040632 and 0.000047123 (m/s²)². The relative acceleration variance doubles for independent units. A ±5 mdps/°C sensitivity and assumed 0.005 °C step give diagonal Q = 6.25 × 10⁻¹⁰ (°/s)² per sensor. No magnetic heading or absolute yaw is inferred.

Peak simulated relative yaw error rose from 0.00463° to 0.02392° with noise, below the 0.05° regression threshold. This threshold applies to the seeded fixture only. The [fusion plot](../simulation/matlab/outputs/fusion.png) includes the original 24 braking cases and the modeled 1 ms holdover boundary.

### Thermal and optical behavior

- **PAPER-008 correction.** Splitting the sources across both sides reduced the study's temperature rise by 51.4%. Moving hotter sources away from the ear gave 11.1%. Conductive rims with low-conductivity temples gave **65.3%** versus aluminum alone. Each comparison has its own baseline. None is applied as a multiplier to the RoadVision heat path.
- The reduced model now asserts **38 + 0.5625 × 4.8 + 0.30 = 41.00 °C** including uncertainty. This leaves 2.00 °C to the paper's 43 °C reference and **zero additional modeled headroom** to C-03. The 0.65 W case reaches 41.42 °C and requires derating. Human skin safety and the actual thermal path require independent testing.
- The steady collision chevron gains a **4 Hz** secondary accent at TTC ≤2 s, with 125 ms per half-cycle. A critical fault still blanks the whole display. The C and Python checks preserve the central 5° exclusion, peripheral 6–10° geometry and illuminated night range of 5–15 nits. At 5 nits and 50% derating the result is blank.
- [Optics](../simulation/matlab/outputs/optics.png) retain the 525 nm emitter. PAPER-013 pp. 5 and 10 provides a 521 nm comparison across 2.5–4.0 mm pupils. The neutral 0.85/0.85/0.85 fixture yields zero differential tint bias and the model gives zero central pixels. Neutral transmission is a project assumption. See PAPER-004 supplemental pp. 2–5 for glare comparisons and PAPER-021 PDF pp. 56–57 for 3–4 Hz guidance (printed 6-12) and discussion (6-13). Physical luminance, legibility and human response remain open.

### Wet-road sensitivity and visibility

PAPER-012 PDF p. 9, printed p. 5, equation 5 gives `10.35 × √psi` in **statute mph**. At 32 psi this converts to **94.22 km/h**. `nasa_reference_kmh` and `nasa_reference_exceeded` keep that reference separate from the requested **58.55 km/h** conservative simulation trigger. The latter controls the wet sensitivity flag only. Neither value is a measured tire limit for the vehicle. Wet scenes at or above the early trigger use an assumed friction coefficient of 0.32 in place of 0.35. The original dry and wet grade matrix stays separate with 21 actionable and 3 inhibited cases.

| Level road | Earlier wet SSD | Run 8 sensitivity SSD | Policy at a stationary obstacle |
| --- | ---: | ---: | --- |
| 60 km/h | 84.13 m | 87.93 m | Horizon increases from 5.05 to 5.28 s |
| 80 km/h | 130.16 m | 136.90 m | Horizon increases from 5.86 to 6.16 s |
| 100 km/h | 185.18 m | 195.72 m | Required distance exceeds 150 m. Inhibit and issue the range advisory. |

The wet glare, monsoon, wet80 and wet100 fixtures carry the risk flag. The flooded 40 km/h fixture remains below it. The [gap ledger](SIM_TO_REAL_GAP_LEDGER.md) distinguishes the 550 nm visibility proxy from the water-vapor exclusions and the LWIR comparison at 90% detection (13 m MOR at 18° and 14 m at 30°). The proxy gives 5% transmittance at one MOR. See the [coating checks](COATING_VERIFICATION.md) before changing the brow or window finish.

## Regulatory record

The [India review](REGULATORY_INDIA.md) records the REG-003 filing path Extended Reality Products → AR Glasses → AR Glasses and Clause 4 separation by product name. The [WPC checklist](../validation/eol/wpc_eta_schedule.json) preserves the printed REG-001 numbering across applicant fields 1–4, transmitter fields 5–20 and receiver fields 21–30, including subfields. The validator checks completeness locally. No filing was submitted. REG-002 informs the existing RF exclusion. REG-004 pp. 28 and 34–35 records 4,87,707 accidents, 1,77,175 fatalities and 4,71,441 injured in 2024.

## Local verification

| Check | Local result |
| --- | --- |
| Python | 543 passed, 0 failed, 0 errors, 0 skipped. The supplied Run 7 commit baseline was 453. This working tree includes intervening simulator tests. |
| C firmware | 11 compile commands with `-Wall -Wextra -Werror`. CTest 2 passed and 0 failed, including the hardware-free native cycle. |
| Ruff and mypy | 115 files with 0 lint errors and 114 source files with 0 type errors. |
| Commercial license firewall | Strict scan returned 0 findings. Both quarantines remain in force. |
| MATLAB | 3 of 3 models completed. Regenerated the JSON summary, three plots and 24-row scenario CSV. Python tests compare radar, motion, wet-road and optical outputs. |
| KiCad | 2 of 2 template projects passed electrical and board checks. Exported netlists were checked against the endpoint constraints, including the pin 4 series path. |
| Evidence | 10 groups, 30 distinct test references. All 20 RTM rows preserve their physical gates. |
| Working tree | `git diff --check` clean. Changes remain local and unstaged. |

The [index](evidence_register_v2.json) resolves test IDs and artifacts against the project root. For an incremental local refresh, run from the repository root with the project environment. The review-card step uses a local interpreter containing pypdf.

```powershell
python research/scripts/ingest_drive_paper_folder.py --dry-run
python research/scripts/ingest_drive_paper_folder.py --execute
& "$env:LOCALAPPDATA\Microsoft\WindowsApps\python.exe" -m research.analysis.paper_card_generator
python -m validation.eol.wpc_eta
matlab -batch "cd('simulation/matlab'); run_all_matlab_virtual_tests"
python -m pytest -q
cmake -S glasses/firmware_c -B build/run8/firmware -G Ninja -DCMAKE_BUILD_TYPE=Release "-DCMAKE_C_COMPILER=$HOME/.local/bin/python-zig.exe" -DCMAKE_C_COMPILER_ARG1=cc
cmake --build build/run8/firmware
ctest --test-dir build/run8/firmware --output-on-failure
ruff check .
mypy
python scripts/check_license_firewall.py --strict
git diff --check
```

The first command previews changes without writing. To select a local directory or archive, append `--source "<path>"`. Keep source PDFs local and check hashes before updating evidence. The WPC command prints a blank JSON template. Use `python -m validation.eol.wpc_eta --check <response.json>` on a completed local copy. It never submits an application.
