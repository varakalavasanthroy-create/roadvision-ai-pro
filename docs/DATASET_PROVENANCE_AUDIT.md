# Run 10C • data and repository audit

**CLOUD_PREP_COMPLETE · PHYSICAL_GATE_OPEN.** The
[manifest](../DATA_PROVENANCE_MANIFEST_LANE_DEPTH.json) is a discovery
record. It grants no commercial training permissions. D4 and IP-011 take
priority over feasibility suggestions. Neither RDD2022 nor N-RDD2024,
their mirrors or archives were acquired. No object detection training ran.

## Decision

Only **Pandar128** cleared the license and lineage check for an isolated
evaluation sample. Its MIT text explicitly covers the dataset, its creators
describe the German sensor collection and state that faces and plates were
anonymized before release. Preserve their notice. This does not establish
Indian operating-domain coverage. The other candidates remain quarantined.
In particular **clayrobotics/potholeai** advertises Apache-2.0, but the
live repository lists a 20-card teaser, a notebook, a logo and metadata.
No verifiable upstream rights inventory or training splits were provided.
There was no basis for identifying a specific prohibited parent. No teaser
archive, third-party notebook or upload service was used.

Searches used the HF datasets API and GitHub repository search with the
queries in the manifest, taking up to 15 HF and 10 GitHub hits per query.
The table covers every reviewed candidate after permissive-label filtering
and the requested sources. Hits without an eligible label were discarded
at search. Each link points to a grant, declaration or license lookup.
A missing repository grant links to its README. A dash means no confirmed
split or inapplicable. Totals do not imply supervised splits. No independent
night-glare, fog, rain or Indian hazard set passed. No local consented fleet
frames or rendered CARLA corpus were available to pair with the sample.

| Source | Declared terms | Disposition | Reported counts | Provenance and scope |
|---|---|---|---|---|
| [cfzd/Ultra-Fast-Lane-Detection](https://github.com/cfzd/Ultra-Fast-Lane-Detection/blob/353df107756b8c03c22c27201e33fc63d84ecfe6/LICENSE) | MIT | CODE_ONLY | — | ResNet18 CPU, random initialization |
| [Turoad/lanedet](https://github.com/Turoad/lanedet/blob/35665fc9dd8d80df207fa86d2152f9f48618ffe7/LICENSE) | Apache-2.0 | CODE_ONLY | — | ResNet18 and LaneCls only, no imported weights |
| [lucastabelini/LaneATT](https://github.com/lucastabelini/LaneATT/blob/2f8583ba14eccba05e6779668bc3a38bc751984a/LICENSE) | MIT | CODE_ONLY | — | CPU proposals before CUDA NMS |
| [roboflow/trackers](https://github.com/roboflow/trackers/blob/3c160fdf338b5e75ced77027cf63a7d8c06b76e7/LICENSE) | Apache-2.0 | CODE_ONLY | — | Box-only tracking without external weights |
| [hailo-ai/hailo_model_zoo](https://github.com/hailo-ai/hailo_model_zoo/blob/4a189d6ee6c99bdb19a70d998b49a86d25ac61c7/LICENSE) | MIT | CODE_ONLY | — | 2.20.0 source only. DFC 3.34.0 separately licensed |
| [carla-simulator/carla](https://github.com/carla-simulator/carla/blob/8bc8bde3b344d993d2bf5d811716fb9ee3fbd057/LICENSE) | MIT | CODE_ONLY | — | CARLA-specific assets CC-BY per README. Check asset versions and engine separately |
| [roboflow/notebooks](https://github.com/roboflow/notebooks/blob/9b1a04f0dfea9d08efffa981af590dd3687f1f57/README.md) | Unknown | REFERENCE_ONLY | — | README links only. No repository license returned by GitHub |
| [depth-anything/Depth-Anything-V2-Small-hf](https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf/blob/5426e4f0f36572d16453bbda7a8389317b1bef99/README.md) | Apache-2.0 | RELATIVE_ONLY | upstream model, no local splits | Small safetensors only. No metric use or FCW |
| [clayrobotics/potholeai](https://huggingface.co/datasets/clayrobotics/potholeai/blob/586e0b1b2c7e6f1353115e0e1cdd54f4935f7b2f/README.md) | Apache-2.0 | QUARANTINE | — | Calibration service. 20 teaser cards. Source images, rights chain and consent absent. No specific forbidden parent established. |
| [filipberanek/pandar128-lane-line-detection](https://huggingface.co/datasets/filipberanek/pandar128-lane-line-detection/blob/3366842fa701e4e5ec313f9124acb84b502f11ee/LICENSE) | MIT | EVALUATION_ONLY | unit traces, train 17, validation 6, test 6 | Original German sensor capture. Dataset-specific license, publication approval and prior face/plate anonymization. One held-out frame for shape and parity only. |
| [Aditya2302/speed-breaker-rumbler-dataset](https://huggingface.co/datasets/Aditya2302/speed-breaker-rumbler-dataset/blob/main/README.md) | CC-BY-4.0 | QUARANTINE | total_images 967 | Composite. Mendeley daytime and author night images mixed with untraced Universe material. |
| [TIMOTHI07/Pothole_classification](https://huggingface.co/datasets/TIMOTHI07/Pothole_classification/blob/main/README.md) | MIT | QUARANTINE | — | Kerala 50 km capture claimed. No complete grant, privacy record or upstream proof. |
| [mabughali/miia-pothole-train](https://huggingface.co/datasets/mabughali/miia-pothole-train/blob/main/README.md) | Apache-2.0 | QUARANTINE | train 4026 | MIIA challenge repack. Original redistribution terms unresolved. |
| [mabughali/miia-pothole-test](https://huggingface.co/datasets/mabughali/miia-pothole-test/blob/main/README.md) | Apache-2.0 | QUARANTINE | train 1650 | Test repack stored as train. Original redistribution terms unresolved. |
| [rupesh002/pothole-detection-dataset](https://huggingface.co/datasets/rupesh002/pothole-detection-dataset/blob/main/README.md) | MIT | QUARANTINE | — | Metadata only. Missing capture lineage. |
| [thippeswammy/ADAS-for-Indian-Road-Vehicle](https://api.github.com/repos/thippeswammy/ADAS-for-Indian-Road-Vehicle/license) | MIT | QUARANTINE | — | Indian ADAS training and conversion pipeline. No complete underlying image grants. |
| [SeokjuLee/VPGNet](https://api.github.com/repos/SeokjuLee/VPGNet/license) | MIT | QUARANTINE | — | Lane and marking benchmark. Confirm external data terms. |
| [nqyy/lane-change-prediction-lstm](https://api.github.com/repos/nqyy/lane-change-prediction-lstm/license) | Apache-2.0 | QUARANTINE | — | Lane-change prediction code, no verified sensor grant. |
| [kaist-avelab/K-Lane](https://api.github.com/repos/kaist-avelab/K-Lane/license) | Apache-2.0 | QUARANTINE | — | K-Lane paper and framework. Confirm separate external archive scope and privacy terms. |
| [SoraMakes/Carla-Lane-Detection-Dataset-Generation](https://api.github.com/repos/SoraMakes/Carla-Lane-Detection-Dataset-Generation/license) | MIT | QUARANTINE | — | Synthetic generator only. No real-world capture. |
| [elnino9ykl/ZJU-Dataset](https://api.github.com/repos/elnino9ykl/ZJU-Dataset/license) | MIT | QUARANTINE | — | Day/night archive hosted separately. No verified data grant. |
| [harry-flower/MSE609_project_near-crash_driving_events](https://api.github.com/repos/harry-flower/MSE609_project_near-crash_driving_events/license) | MIT | QUARANTINE | — | Night shift study analysis, no licensed road frames. |
| [biankatpas/Cracks-and-Potholes-in-Road-Images-Dataset](https://api.github.com/repos/biankatpas/Cracks-and-Potholes-in-Road-Images-Dataset/license) | MIT | QUARANTINE | total_images 2235 | Brazilian transport authority disclosure. Public access does not prove relicensing authority. |
| [ruirangerfan/stereo_pothole_datasets](https://api.github.com/repos/ruirangerfan/stereo_pothole_datasets/license) | MIT | QUARANTINE | — | Author stereo/disparity dataset. Verify file-level grant and exclusions. |
| [anantSinghCross/pothole-detection-system-using-convolution-neural-networks](https://api.github.com/repos/anantSinghCross/pothole-detection-system-using-convolution-neural-networks/license) | MIT | QUARANTINE | — | Training repository with image folder. Capture rights unresolved. |
| [PeterHdd/pothole-detection-yolo](https://api.github.com/repos/PeterHdd/pothole-detection-yolo/license) | Apache-2.0 | QUARANTINE | — | Detection service. Code grant alone does not clear examples. |
| [jaygala24/pothole-detection](https://api.github.com/repos/jaygala24/pothole-detection/license) | MIT | QUARANTINE | total_images 1243 | Web-collected images, no per-source chain. |
| [biodatlab/learnai-potholes-detection](https://api.github.com/repos/biodatlab/learnai-potholes-detection/license) | MIT | QUARANTINE | — | Crowdsourced workshop data. Contributor grants missing. |
| [Nocluee100/Pothole_Detection_AI_YOLO](https://api.github.com/repos/Nocluee100/Pothole_Detection_AI_YOLO/license) | MIT | QUARANTINE | — | License describes the AI only. |

## CPU results

[Full precision run record and graph hashes](RUN10C_CPU_SMOKE.json)

Debian 13 x86-64, Python 3.12.14, four CPU quota cores, 16 GiB cgroup
memory and 30 GiB free at start. PyTorch 2.7.1+cpu reported CUDA unavailable.
No NVIDIA device, VRAM measurement or NPU. Batch one, two intra-op threads,
opset 17, CPUExecutionProvider, one warmup and 20 synchronous inferences on
one fixed, resized frame. Timing excludes image decode and postprocessing.
Rates are from one run on a shared CPU. CE is first-step cross-entropy on a
generated strip pattern, seed 10. No accuracy or generalization is inferred.

| Model | CE | Mean ms | Frames/s | Max abs PyTorch vs ONNX |
|---|---:|---:|---:|---:|
| UFLD ResNet18 | 3.616410 | 150.177 | 6.659 | 4.25e-7 |
| LaneDet ResNet18 + LaneCls | 3.626422 | 140.940 | 7.095 | 4.77e-7 |
| LaneATT ResNet18 | 0.693359 | 146.269 | 6.837 | 7.71e-10 |
| Depth Anything V2 Small | — | 312.514 | 3.200 | 7.27e-5 |

The three lane models each took one synthetic SGD step at 288×800. LaneATT
uses 64 fixture anchors, eight feature channels and classification-only loss
before CUDA NMS. LaneDet loads only its CPU backbone and head. The relative
depth model uses the pinned Small checkpoint at 224×392. Never convert
its pixels to distance or route them to FCW. Each fixed graph passed ONNX
validation and parity on the test frame. No commercial dataset was built.

Tracking used 100 simulated two-dimensional boxes for one moving target at
0.95 confidence. Including detection-object construction, ByteTrack ran
at 6489.56 updates/s, BoT-SORT at 4388.54 and McByte at 3311.05.
ByteTrack assigned −1 on the first observation. All retained ID 0 after
initialization. No masks, motion compensation, re-ID weights, camera
inference or radar association were benchmarked. For fusion, align track
timestamps with calibrated radar captures before association. Preserve
three independent radar confirmations and reject invalid alignment.

## Reproduction

In a separate Python environment install torch 2.7.1+cpu and torchvision
0.22.1+cpu from the PyTorch CPU index. Use transformers 4.51.3, onnx 1.24.0,
onnxruntime 1.32.0, numpy 2.5.5, scipy 1.17.1, supervision 0.34.3,
opencv-python 5.1.0.95, addict 2.4.0, six 1.17.0, yapf 0.43.0, Pillow
and PyYAML. Run from the repository root with a new external directory.
Review source revisions and dependencies before executing external code.

~~~bash
export LIVE=/tmp/roadvision-live
python tools/run10c/fetch.py "$LIVE"
python -m pip install "$LIVE/trackers"
python tools/run10c/evaluation_frame.py "$LIVE"
for item in ufld lanedet laneatt depth tracking; do
  python tools/run10c/smoke.py "$LIVE" build/run10c/models "$item"
done
python tools/run10c/indian_odd.py > build/run10c/scenarios.json
~~~

The evaluation loader reads 5,000,001 bytes by range from the MIT test
archive, verifies the trace and first 1080×1920×3 payload, and scans literal
bytes without executing serialized objects. SHA-256 of frame.npy was
`0273f26d0f767f9b588ba33203e89a34f21ac37d87f5a6037eaa668ad357fbf4`.
The test frame is excluded from gradient steps and calibration.
No submitted data or checkpoints are tracked.

The 18 CARLA requests cross six hazards with dense fog, monsoon rain and
oncoming glare in left traffic. Use the existing scenario runner after
mapping licensed actors and assets. Validate optical range, rain flux and
lamp intensity independently. CARLA percentages do not calibrate rainfall
in mm/h. Reject missing assets. Split by route, drive and weather seed,
keep related captures together and log calibration and consent references.
Only edge-redacted fleet data with recorded rights and reviewed synthetic
data may enter the D4 training workflow. No GUI or simulator ran here.

## Stage 4.5 interface

There was no remote branch named v2.x. The Hailo-8/8L
[release](https://github.com/hailo-ai/hailo_model_zoo/tree/v2.20.0)
and update-to-version-v2.20.0 shared commit 4a189d6. The local v2.x
branch pins it. Use Model Zoo 2.20.0, DFC 3.34.0 and HailoRT 4.24.0.
The [harness](../tools/run10c/hailo8l.py) checked all four static graphs.
A generated black image and shape-only UFLD recipe exercised command
construction only. A real export requires a matching resolved network YAML
including the HWC shape and reviewed parsing endpoints, representative
calibration images and the licensed compiler.

~~~bash
python tools/run10c/hailo8l.py "$ONNX" --zoo "$LIVE/hailo_model_zoo" --check-inputs
python tools/run10c/hailo8l.py "$ONNX" --zoo "$LIVE/hailo_model_zoo" \
  --recipe "$YAML" --calib "$CALIB" --dry-run
~~~

Use `--compile --out NEW_DIRECTORY --approval RECORD.json` in place of
`--dry-run` only after independent review. Include sha256, rights_record,
calibration_source and dataset_lineage (list) for the checkpoint. Retain
the HEF hash, compiler logs, quantized accuracy delta and power trace.
Measure end-to-end latency <30 ms, sustained ≥25 FPS and typical ≤1.5 W
on Hailo-8L. None of these hardware targets has been demonstrated.

### Review addendum

Use a flat directory containing only calibration images. The compiler
approval JSON also requires `recipe_sha256` and `calibration_sha256`, a
mapping from every image filename to the SHA-256 digest of its file bytes.
Keep the approval file outside that directory. This prevents a changed
recipe or calibration set from inheriting a previous approval. The harness
cannot independently verify consent or who signed the rights record.

For fault injection the optical monitor accepts a scene-matched
`reference_entropy` in bits. A drop strictly greater than 40% inhibits
vision. An invalid supplied reference also inhibits vision. Missing
optional reference preserves the original absolute health checks.
Radar degradation still requires independent SNR evidence. Trigger
critical blanking immediately on combined loss. A valid remaining lane
cue expires when packet age exceeds 150 ms.

## Laptop v4 adverse-weather and road-surface experiments

**VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)** applies to the local software exercises only.
No source below has received a new dataset grant. Neither the desktop launcher nor the
Kaggle notebook reads external training files. The local archives, ThirdEye evaluation set
and quarantined IndiaScene365 v2 are excluded.

| Evidence | Decision and implementation |
| --- | --- |
| [Arya et al.](https://arxiv.org/abs/2209.08538) | RDD2022 `21431547.zip`, user-reported size 13.27 GB, remains **PENDING_LOCAL_PROVENANCE_AUDIT**, quarantined under IP-011 along with N-RDD2024. No archive access, extraction or training. D40 pothole and D20 alligator crack are label semantics only. |
| [RoadscapesQA](https://arxiv.org/abs/2602.12877) | The publication does not establish an image redistribution or training grant here. The evaluation hook accepts only independently pinned anonymous glare fraction, jitter in pixels and match status, with an empty allowlist. No VQA-to-box conversion. |
| [GLARE](https://arxiv.org/abs/2209.08716) | The paper describes 2,157 US traffic-sign images. No Indian transfer or image rights assumed. Test scene retention before and after synthetic bloom and horizontal jitter. |
| [Chen et al.](https://openaccess.thecvf.com/content/CVPR2026/papers/Chen_Unpaired_Image_Deraining_Using_Reward-Guided_Self-Reinforcement_Strategy_CVPR_2026_paper.pdf) | Offline recipe only. Generate candidate restorations from unpaired rainy inputs, reject inconsistent objects, score with an independently reviewed frozen quality assessor, keep the best strict improvement for the next training round. No author weights installed or restored images fed to the HUD. |
| [ACDC](https://arxiv.org/abs/2104.13395) | No data imported. Stratify positive-pixel recall by ambiguity and report pooled recall. Empty strata remain undefined. This is a diagnostic metric, separate from leaderboard scores. |
| [Bijelic et al.](https://openaccess.thecvf.com/content_CVPR_2020/papers/Bijelic_Seeing_Through_Fog_Without_Seeing_Fog_Deep_Multimodal_Sensor_Fusion_CVPR_2020_paper.pdf) | Use aligned class logits, multiplying normalized entropy confidence by independent sensor health per cell. Zero evidence yields zero weights. The existing camera-native quality monitor and radar lock remain independent. |
| [Depth Anything V2 Small](https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf) | Apache-2.0 card. Only a locally reviewed Small runner may supply relative ranks. No metric FCW, no restoration of radar confidence, no downloaded weights. |
| [Transformers 4.57.6](https://github.com/huggingface/transformers/blob/v4.57.6/LICENSE) and [R34VD](https://huggingface.co/PekingU/rtdetr_v2_r34vd) | Apache-2.0 library and model card. Instantiate the architecture with random weights. Neither launcher fetches a checkpoint. |

### Reproduction

Use Python 3.11 or newer with NumPy, Pillow, PyTorch, SciPy and Transformers 4.57.6.
Run from the repository root.

- CPU smoke — `python -m ml.training.surface_v4 --cpu-smoke --out build/surface_cpu`.
  The [recorded run](reports/twin_v4/perception.json) used a compact classification and
  box regression head on 96 synthetic crops across two epochs. A separate CPU R34VD
  forward and backward check used seed 2026, two 192-pixel crops starting at index 1
  and a finite loss. Neither exercise establishes field accuracy.
- College desktop CUDA — `powershell -File scripts/training/surface_v4.ps1`.
  The 40-epoch R34VD experiment writes to `build/surface_v4`. The D20/D40 heads are
  auxiliary. Remap only reviewed inputs after separate governance review. Alerts are
  low priority and yield to FCW, heavy rain and speed above 45 km/h.
- Kaggle — open [the standalone notebook](../notebooks/surface_v4.ipynb), select two
  T4 GPUs, disconnect all data sources, disable internet and run all cells. The notebook
  trains on generated crops only. No desktop or cloud training result is claimed.

## IP-011 archive reconciliation

**QUARANTINE · included_in_corpus = false.** Arya et al., [RDD2022, v1, 29 October 2022](https://doi.org/10.6084/m9.figshare.21431547.v1).
Both [concept DOI](https://api.datacite.org/dois/10.6084/m9.figshare.21431547) and
[release DOI](https://api.datacite.org/dois/10.6084/m9.figshare.21431547.v1)
declare [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
That licence permits commercial reuse of covered material subject to attribution,
a licence link, preservation of notices and identification of changes.
The [Figshare v1 API](https://api.figshare.com/v2/articles/21431547/versions/1)
returned null licence fields. The human-controlled IP-011 record reports
CC BY-SA 4.0 and requires written clearance. Escalate the discrepancy to
the licensing reviewer. No rights to third-party imagery, privacy clearance,
processing, evaluation or training are inferred.

| Object | Bytes | Evidence |
|---|---:|---|
| Figshare file 38030910, `RDD2022_released_through_CRDDC2022.zip` | 13,264,172,619 | Publisher MD5 `b62bd51d2ffcfaa76c60f234f0cc2bb3` for inventory matching only |
| Drive `21431547.zip` | 13,267,425,313 | Drive-reported SHA-256 in [evidence register](evidence_register_v2.json), transfer pending |

The objects differ in size. Do not assign the Drive hash to the Figshare file.
An authorized custodian must verify the local outer SHA-256, inspect the isolated
inventory and record hashes of the actual members. Keep the corpus flag false
through these checks. Removing quarantine also requires independent written
rights review and a separate D4 decision, including mirrors and derivatives.

[Arya et al., figures 4–5](https://arxiv.org/pdf/2209.08538v1) report 9,665 Indian
images (7,706 train and 1,959 test). The 6,831 training annotations comprise
3,187 D40 potholes, 2,021 D20 alligator cracks, 1,555 D00 longitudinal and 68
D10 transverse cracks. These are paper statistics. No pixels were inspected.
`validate_surface_labels` checks only D40 and D20 inventory counts, maps D40
to pothole and D20 to an advisory outside IN-1, and rejects unsupported codes.
`validate_surface_annotation` checks individual zero-origin pixel boxes
and returns excluded review proposals without category IDs. Neither function
adds a source to the converter.

### College CUDA isolated research authorization

Vasanth (`varakalavasanthroy-create`) authorized local research training and evaluation on 2027-01-01 for the college candidate. The local wrapper of the India road-damage source matched the Drive SHA-256 above. The research intake checks the nested publisher file against the separate publisher inventory and keeps the assets, training state and outputs in the ignored research sandbox. The commercial corpus flag and IP-011 quarantine remain in force. [Local research grant](reports/college_cuda_v4/research_authorization.json)

ThirdEye Labs declares CC BY 4.0 for the Indian Road Driving Dataset and controls access to its files. Its annotations are machine-generated. The separately published benchmark has a different evaluation purpose. The college desktop inventory did not locate the authorized local ThirdEye corpus, so it has no membership in this run or its holdout. [Indian Road Driving Dataset](https://huggingface.co/datasets/thirdeyelabs/indian-road-dataset) · [Indian Road Detection Benchmark](https://huggingface.co/datasets/thirdeyelabs/indian-road-benchmark)
