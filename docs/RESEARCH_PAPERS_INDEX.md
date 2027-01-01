# Research papers and engineering references

The local Run 8 corpus contains 21 papers and guidance documents, ten datasheets and eight regulatory or context documents. All 39 PDF digests matched the local register. This index uses the printed bylines where PDF author metadata contained template names. Years refer to the cited edition or preprint. [BibTeX](references.bib) contains the research entries.

Reading a paper confers no dataset, model or redistribution rights. D4 and IP-011 apply independently. The table describes design use and limitations. The software results remain subject to physical validation.

| ID | Reference | Authors | Use and boundary |
|---|---|---|---|
| PAPER-001 | [Light Transmission in Fog: The Influence of Wavelength on the Extinction Coefficient](https://doi.org/10.3390/app9142843) (2019) | Pierre Duthon; Michèle Colomb; Frédéric Bernardin | Fog extinction varies with wavelength. Avoid the 1340–1440 and 1910–1950 nm absorption ranges when comparing optical paths. |
| PAPER-002 | [Fog Classification by Their Droplet Size Distributions: Application to the Characterization of Cerema’s Platform](https://doi.org/10.3390/atmos11060596) (2020) | Pierre Duthon; Michèle Colomb; Frédéric Bernardin | Droplet distributions distinguish fog regimes. A single visibility parameter cannot reproduce every regime. |
| PAPER-003 | [Seeing Through Fog Without Seeing Fog: Deep Multimodal Sensor Fusion in Unseen Adverse Weather](https://openaccess.thecvf.com/content_CVPR_2020/html/Bijelic_Seeing_Through_Fog_Without_Seeing_Fog_Deep_Multimodal_Sensor_Fusion_CVPR_2020_paper.html) (2020) | Mario Bijelic; Tobias Gruber; Fahim Mannan; Florian Kraus; Werner Ritter; Klaus Dietmayer; Felix Heide | Motivates independent camera and radar health monitoring in fog. No dataset ingestion. |
| PAPER-004 | [Comparison of Pedestrian Detection With and Without Yellow-Lens Glasses During Simulated Night Driving With and Without Headlight Glare](https://doi.org/10.1001/jamaophthalmol.2019.2893) (2019) | Alex D. Hwang; M. Tuccar-Burak; E. Peli | Local supplement informs glare controls. No detection benefit is assumed from a tint. |
| PAPER-005 | [Windshield Integration of Thermal and Color Fusion for Automatic Emergency Braking in Low Visibility Conditions](https://arxiv.org/abs/2410.04928v1) (2024) | Gabriel Jobert; Guillaume Delubac; Jessy Matias; Quentin Noir; Xavier Brenière; Pauline Girard; Tatiana Severin-Fabiani; Sebastien Tinnes | Windshield attenuation constrains thermal sensor placement. Exterior LWIR remains a study option. |
| PAPER-006 | [Analysis of Thermal Imaging Performance under Extreme Foggy Conditions: Applications to Autonomous Driving](https://doi.org/10.3390/jimaging8110306) (2022) | Josué Manuel Rivera Velázquez; Louahdi Khoudour; Guillaume Saint Pierre; Pierre Duthon; Sébastien Liandrat; Frédéric Bernardin; Sharon Fiss; Igor Ivanov; Raz Peleg | Thermal pedestrian detectability varies with field of view and visibility. The reported 13 m result is specific to that experiment. |
| PAPER-007 | [Smart Dimming Sunglasses for Photophobia Using Spatial Light Modulator](https://arxiv.org/abs/2304.07013v4) (2023) | Xiaodan Hu; Yan Zhang; Hideaki Uchiyama; Naoya Isoyama; Nobuchika Sakata; Kiyoshi Kiyokawa | Photophobia research only. No active shutter in the road HUD. |
| PAPER-008 | [Thermal Model and Countermeasures for Future Smart Glasses "2279](https://doi.org/10.3390/s20051446) (2020) | Kodai Matsuhashi; Toshiki Kanamoto; Atsushi Kurokawa | Distributed heat and thermal isolation motivate the temple model. The reported 43 °C risk is a reference, not a device test. |
| PAPER-009 | [Attenuation Characterization of Terahertz Waves in Foggy and Rainy Conditions at 0.1–1 THz Frequencies](https://doi.org/10.3390/electronics12071684) (2023) | Xi Liao; Linjie Fan; Yang Wang; Ziming Yu; Guangjian Wang; Xianjin Li; Jie Zhang | High-frequency weather sensitivity informs comparison only. Do not transfer THz loss coefficients to the automotive radar. |
| PAPER-010 | [ETSI TR 104 096 V1.1.1 — Vehicular applications operating in 300 GHz to 400 GHz and 600 GHz to 700 GHz ranges](https://www.etsi.org/deliver/etsi_tr/104000_104099/104096/01.01.01_60/tr_104096v010101p.pdf) (2025) | ETSI | Spectrum coexistence context. Does not grant domestic equipment approval. |
| PAPER-011 | [Recent Progresses of Superhydrophobic Coatings in Different Application Fields: An Overview](https://doi.org/10.3390/coatings11020116) (2021) | Yuxing Bai; Haiping Zhang; Yuanyuan Shao; Hui Zhang; Jesse Zhu | Wetting and corrosion motivate drainage trials. Coating durability and RF loss still need measurement. |
| PAPER-012 | [Phenomena of Pneumatic Tire Hydroplaning (NASA TN D-2056)](https://ntrs.nasa.gov/citations/19640000612) (1963) | Walter B. Horne; Robert C. Dreher | Pressure-dependent hydroplaning motivates conservative wet scenarios. Check units and validate tires before road use. |
| PAPER-013 | [Perceived Brightness and Resolution of Holographic Augmented Reality Retinal Scan Glasses](https://arxiv.org/abs/2412.00831v1) (2024) | Maximilian Rutz; Pia Neuberger; Simon Pick; Torsten Straßer | Green retinal displays show pupil-dependent apparent brightness. Waveguide luminance requires independent verification. |
| PAPER-014 | [A Highly Integrated Ambient Light Robust Eye-Tracking Sensor for Retinal Projection AR Glasses Based on Laser Feedback Interferometry](https://doi.org/10.1145/3530881) (2022) | Johannes Meyer; Thomas Schlebusch; Enkelejda Kasneci | Eye sensing trade study. Brow motion cannot establish gaze. |
| PAPER-015 | [Depth Anything V2](https://arxiv.org/abs/2406.09414v2) (2024) | Lihe Yang; Bingyi Kang; Zilong Huang; Zhen Zhao; Xiaogang Xu; Jiashi Feng; Hengshuang Zhao | Relative depth is a supplemental cue. Radar supplies metric closing range. Model variants require separate checks. |
| PAPER-016 | [ACDC: The Adverse Conditions Dataset with Correspondences for Robust Semantic Driving Scene Perception](https://arxiv.org/abs/2104.13395v5) (2025) | Christos Sakaridis; Haoran Wang; Ke Li; René Zurbrügg; Arpit Jadon; Wim Abbeloos; Daniel Olmeda Reino; Luc Van Gool; Dengxin Dai | Adverse weather and corresponding normal scenes motivate paired tests. Restricted dataset stays outside commercial training. |
| PAPER-017 | [RDD2022: A Multi-National Image Dataset for Automatic Road Damage Detection](https://arxiv.org/abs/2209.08538v1) (2022) | Deeksha Arya; Hiroya Maeda; Sanjay Kumar Ghosh; Durga Toshniwal; Yoshihide Sekimoto | Road damage ontology reference only. IP-011 quarantine includes both the underlying imagery and its relabels. |
| PAPER-018 | [GLARE: A Dataset for Traffic Sign Detection in Sun Glare](https://arxiv.org/abs/2209.08716v2) (2022) | Nicholas Gray; Megan Moraes; Jiang Bian; Alex Wang; Allen Tian; Kurt Wilson; Yan Huang; Haoyi Xiong; Zhishan Guo | Traffic-sign glare motivates explicit false-positive controls. Benchmark publication is not training clearance. |
| PAPER-019 | [RoadscapesQA: A Multitask, Multimodal Dataset for Visual Question Answering on Indian Roads](https://arxiv.org/abs/2602.12877v1) (2026) | Vijayasri Iyer; Maahin Rathinagiriswaran; Jyothikamalesh S | Indian road context and reflections guide scenario selection. Research reference only. |
| PAPER-020 | [Unpaired Image Deraining Using Reward-Guided Self-Reinforcement Strategy](https://openaccess.thecvf.com/content/CVPR2026/papers/Chen_Unpaired_Image_Deraining_Using_Reward-Guided_Self-Reinforcement_Strategy_CVPR_2026_paper.pdf) (2026) | Yinghao Chen; Yeying Jin; Xiang Chen; Yanyan Wei; Ziyang Yan; Yaowen Fu | Offline restoration study only. No generated roadway imagery enters the driver display. |
| PAPER-021 | [Human Factors Design Guidance for Driver-Vehicle Interfaces](https://www.nhtsa.gov/sites/nhtsa.gov/files/documents/812360_humanfactorsdesignguidance.pdf) (2016) | John L. Campbell; James L. Brown; Justin S. Graving; Christian M. Richard; Monica G. Lichty; Thomas Sanquist; L. Paige Bacon; Robert Woods; Hong Li; Diane N. Williams; Justin F. Morgan | DOT HS 812 360 informs urgency, clutter and flash-rate tests. Human factors validation is open. |

## Supporting documents

The identifiers below reference the local Run 8 catalog. See [calibration notes](RUN_8_CORPUS_CALIBRATION.md) and [India requirements](REGULATORY_INDIA.md) for engineering context. No PDF content is redistributed.

| ID | Local reference | Scope |
|---|---|---|
| DS-001 | awr2944 | AWR2944 RF and power |
| DS-002 | ds-000347-icm-42688-p-v1.6 | Brow and chassis IMU |
| DS-003 | MAX-M10S DataSheet UBX-20035208 | GNSS time pulse |
| DS-004 | iwr6843 | Alternate radar |
| DS-005 | infineon-bgt60tr13c-datasheet-en | Short-range radar study |
| DS-006 | flir-boson-datasheet | Thermal imaging study |
| DS-007 | Lepton3 3 5 Data Sheet-2580086 | Thermal imaging study |
| DS-008 | 87-86507-1 REV B Snapdragon AR1 Gen 1 Platform Product Brief | Wearable compute study |
| DS-009 | Factsheet-Genio-700 | Compute study |
| DS-010 | RK3588 datasheet V1.3 | Compute study |
| REG-001 | GSR 468E 77 81GHz Radar 2026 | Automotive radar rules |
| REG-002 | GSR 47E Lower 6GHz 2026 | Wireless exclusion rationale |
| REG-003 | Guidance on product categories under Compulsory Registration Scheme (CRS) | Registration scope |
| REG-004 | MoRTH Road Accidents India 2024 | Crash statistics |
| REG-005 | 1755600919 Annual-Report-English-with-Cover | Transport annual report |
| REG-006 | ICAT Manesar Testing Facilities | Facility reference, scan only |
| REG-007 | Scenarios-Towards-Viksit-Bharat-and-Net-Zero-Sectoral-Insights-Transport | Transport context |
| REG-008 | Startup-Schemes-Playbook-June-2026 | Program context |

The local RoadVision feasibility memo and simulation notes are design inputs. A cantilever tutorial, unrelated composite documents and an unidentified scan were excluded from the research evidence.
