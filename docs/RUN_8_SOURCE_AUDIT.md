# Run 8 · PAPER source audit

[Coverage and SHA-256](../research/analysis/corpus_coverage_report.json) · [Evidence register](evidence_register_v2.json) · [Model changes and verification](RUN_8_CORPUS_CALIBRATION.md)

## Reconciliation

The original Drive folder contained **39 items**, comprising 36 distinct PDFs, two duplicate PDFs and a single restricted ZIP. The six files from the earlier Drive export were already part of those 36. All 36 canonical SHA-256 values matched the Drive metadata. Three additional PDFs in the project supply the optional references. The resulting **39 distinct PDFs** have 39 matching review cards. REG-006 has no text layer and is identified as metadata only. A parser reported repeated PDF dictionary keys. All cards were produced. Use the original page for any decision, especially scans, figures, equations and partially extracted pages.

| Original item | Disposition |
| --- | --- |
| electronics-12-01684.pdf | Retained as PAPER-009 |
| electronics-12-01684 (1).pdf and electronics-12-01684 (2).pdf | Identical size and SHA-256 to PAPER-009. Moved to recoverable Drive Trash. |
| 21431547.zip | 13,267,425,313 bytes. Excluded from the corpus. Transfer from Drive pending at the large-file scan warning. No dataset contents were opened. |
| Three additional references | PAPER-007, PAPER-017 and REG-005 came from the seven local PDFs. Four unrelated files were left in place and excluded. |

The dataset fingerprint in the [register](evidence_register_v2.json) comes from Drive metadata. Require a local hash match before removing the remote copy. Both source and relabeled datasets remain under IP-011. No relabeled image archive was found in the supplied material. The reported upstream rights conflict is a review concern. The dataset paper alone cannot settle licensing. Code and tests use the explicitly supplied Run 8 instructions. No separate companion Markdown file was needed.

## Source dispositions

Page numbers refer to the local PDF sequence, unless otherwise noted. Each row records the use of a source. Inventory-only and comparison entries do not validate a device. The [local card directory](../research/summary_cards/) contains bounded extracts for review.

| Reference | Pages | Engineering use |
| --- | --- | --- |
| [PAPER-001](../research/corpus/pdfs/papers/applsci-09-02843.pdf) | 15, 17 | Flag the two atmospheric absorption bands. Keep the visible attenuation model separate. |
| [PAPER-002](../research/corpus/pdfs/papers/atmosphere-11-00596-v3.pdf) | 1, 5–6 | Compare droplet distributions at equal MOR. No guaranteed visibility range. |
| [PAPER-003](../research/corpus/pdfs/papers/Seeing_Through_Fog_Without_Seeing_Fog_Deep_Multimodal_Sensor_Fusion_in_Unseen_Adverse_Weather.pdf) | 7–8 | Adaptive fusion study supports dense-fog stress cases. No direct transfer of detector scores. |
| [PAPER-004](../research/corpus/pdfs/papers/eoi190051supp1_prod.pdf) | 2–5 | Glare and lens comparison supplement. Preserve neutral transmission. The fixture’s zero bias is a design assertion. |
| [PAPER-005](../research/corpus/pdfs/papers/2410.04928v1.pdf) | 8 | Thermal windshield integration comparison. Keep the exterior sensor geometry. |
| [PAPER-006](../research/corpus/pdfs/papers/jimaging-08-00306.pdf) | 24–25 | At the study’s 90% criterion the 18° camera reached 13 m MOR and the 30° camera 14 m MOR. No baseline LWIR credit. |
| [PAPER-007](../research/corpus/pdfs/papers/2304.07013v4.pdf) | 1 | Photophobia research reference only. No change to the optical path. |
| [PAPER-008](../research/corpus/pdfs/papers/sensors-20-01446.pdf) | 1–2, 13–15 | Separate bilateral heat distribution, component placement and material effects. See the thermal comparison. |
| [PAPER-009](../research/corpus/pdfs/papers/electronics-12-01684.pdf) | 11 | THz attenuation depends on frequency and drop distribution. Do not reuse those dB values at 77–81 GHz. |
| [PAPER-010](../research/corpus/pdfs/papers/tr_104096v010101p.pdf) | 22–23 | Passive-service coexistence context. Retain the automotive radar choice. |
| [PAPER-011](../research/corpus/pdfs/papers/coatings-11-00116-v3.pdf) | 8 | AZ31B comparator. Qualify AZ91D, camera and ASA finishes separately. |
| [PAPER-012](../research/corpus/pdfs/papers/19640000612.pdf) | 9 | Equation 5 uses statute mph. Keep the converted speed separate from the early warning rule. |
| [PAPER-013](../research/corpus/pdfs/papers/2412.00831v1.pdf) | 5, 10 | 521 nm comparison and 2.5–4.0 mm pupils. The 525 nm engine requires its own measurements. |
| [PAPER-014](../research/corpus/pdfs/papers/Meyer2022A.pdf) | 9, 12 | Eye-tracking comparison only. Road-facing optics cannot observe eyelids or gaze. |
| [PAPER-015](../research/corpus/pdfs/papers/2406.09414v2.pdf) | 10, 16 | Small 25M model context. Relative cue only, radar supplies metric range. Weights require independent clearance. |
| [PAPER-016](../research/corpus/pdfs/papers/2104.13395v5.pdf) | 1, 23, 27 | 8,012 images, 4,006 adverse plus corresponding normal images. 1,503 normal images panoptically annotated. Sandbox evaluation only. |
| [PAPER-017](../research/corpus/pdfs/papers/2209.08538v1.pdf) | 1 | Six-country, 47,420-image dataset descriptor. Paper only. No training rights inferred. |
| [PAPER-018](../research/corpus/pdfs/papers/2209.08716v2.pdf) | 1 | Sun-glare traffic sign stress case. Benchmark data were not imported. |
| [PAPER-019](../research/corpus/pdfs/papers/2602.12877v1.pdf) | 1–2 | Indian driving and visibility study. Image and video use restricted to sandbox review. |
| [PAPER-020](../research/corpus/pdfs/papers/Chen_Unpaired_Image_Deraining_Using_Reward-Guided_Self-Reinforcement_Strategy_CVPR_2026_paper.pdf) | 1 | Offline deraining research only. No live image restoration. |
| [PAPER-021](../research/corpus/pdfs/papers/812360_humanfactorsdesignguidance.pdf) | 56–57 | Printed 6-12 specifies the 3–4 Hz guidance. 6-13 discusses implementation. Keep 4 Hz and test comprehension in G3. |
| [REG-001](../research/corpus/pdfs/regulatory/GSR_468E_77_81GHz_Radar_2026.pdf) | 6–9 | Radar limits, detector methods and original 30 Schedule fields in the India review. |
| [REG-002](../research/corpus/pdfs/regulatory/GSR_47E_Lower_6GHz_2026.pdf) | 7–8 | Land-vehicle restrictions and mask breakpoints. Maintain full project exclusion. |
| [REG-003](../research/corpus/pdfs/regulatory/Guidance_on_product_categories_under_Compulsory_Registration_Scheme_%28CRS%29.pdf) | 1–2 | AR Glasses category and separate product-name licensing. |
| [REG-004](../research/corpus/pdfs/regulatory/MoRTH_Road_Accidents_India_2024.pdf) | 28, 34–35 | National 2024 figures. No causal claims. |
| [REG-005](../research/corpus/pdfs/regulatory/1755600919_Annual-Report-English-with-Cover.pdf) | 1–2 | Annual report 2024–25 for context. Keep the calendar-year accident source separate. |
| [REG-006](../research/corpus/pdfs/regulatory/ICAT_Manesar_Testing_Facilities.pdf) | Scanned | ICAT facilities lead. Visual and accreditation review required before booking or claiming scope. |
| [REG-007](../research/corpus/pdfs/regulatory/Scenarios-Towards-Viksit-Bharat-and-Net-Zero-Sectoral-Insights-Transport.pdf) | Inventory | Transport growth and electrification context. |
| [REG-008](../research/corpus/pdfs/regulatory/Startup-Schemes-Playbook-June-2026.pdf) | Inventory | Programme directory. No eligibility or financial assumption. |
| [DS-001](../research/corpus/pdfs/datasheets/awr2944.pdf) | 1, 32–41, 85, 90 | TI AWR2944 receiver and RF baseline. Resolve orderable package before routing. |
| [DS-002](../research/corpus/pdfs/datasheets/ds-000347-icm-42688-p-v1.6.pdf) | 11–12, 18, 20, 58–59, 94 | TDK noise, external clock scaling, pin 9 selection and sampling grid. |
| [DS-003](../research/corpus/pdfs/datasheets/MAX-M10S_DataSheet_UBX-20035208.pdf) | 4–5, 7, 9–11 | u-blox multi-constellation performance and internal SAFEBOOT_N coupling. |
| [DS-004](../research/corpus/pdfs/datasheets/iwr6843.pdf) | Inventory | IWR6843 comparison. No change to D1. |
| [DS-005](../research/corpus/pdfs/datasheets/infineon-bgt60tr13c-datasheet-en.pdf) | 110 | 58–63.5 GHz antenna bandwidth comparison. Outside the chosen band. |
| [DS-006](../research/corpus/pdfs/datasheets/flir-boson-datasheet.pdf) | Inventory | Boson thermal core comparison for separate evaluation. |
| [DS-007](../research/corpus/pdfs/datasheets/Lepton3_3_5_Data_Sheet-2580086.pdf) | Inventory | Lepton thermal packaging comparison for separate evaluation. |
| [DS-008](../research/corpus/pdfs/datasheets/87-86507-1_REV_B_Snapdragon_AR1_Gen_1_Platform_Product_Brief.pdf) | Inventory | Head-worn compute trade study. Preserve wearable power limits. |
| [DS-009](../research/corpus/pdfs/datasheets/Factsheet-Genio-700.pdf) | 1 | Genio 700 platform comparison. Preserve pod baseline. |
| [DS-010](../research/corpus/pdfs/datasheets/RK3588%20datasheet%20V1.3.pdf) | 16 | RK3588 23 × 23 mm FCBGA1088L comparison. Preserve pod baseline. |
