# Run 10B • detector training on a laptop

Base `74f82cc` includes the requested `579958b` and the Run 10C merges. The [college desktop prompt](RUN_10_COLLEGE_DESKTOP_CODEX_PROMPT.md) uses current main and an independent results branch. Nothing in this training run qualifies a vehicle or closes a release gate.

## Measured smoke results

On Windows 11, Intel Core Ultra 5 125H, integrated Intel Arc and 16 GiB RAM, PyTorch 2.8.0+cpu reported no CUDA device. The development interpreter was Python 3.13.14 and training used Python 3.12.16. No dedicated NVIDIA VRAM was available. The [machine record](RUN_10B_CPU_SMOKE.json) includes model sizes, SHA-256 hashes, split identities, throughput, all latency samples and both validation and test metrics.

| Detector | Mean training loss, epoch 1 → 2 | Images/s, epoch 1 → 2 | Test AP50 / AP50–95 | FP32 / ONNX median ms | ONNX bytes |
| --- | --- | --- | --- | --- | --- |
| yolox-s | 24.095439 → 22.984434 | 1.1821 → 1.2378 | 0 / 0 | 255.8172 / 108.2688 | 35812254 |
| rtdetr-v2-r18vd | 53.604991 → 20.596073 | 0.4679 → 0.8560 | 0 / 0 | 552.3742 / 345.8179 | 80629634 |

Both models trained from random weights with batch size two. The loss scales are model-specific. Both scored zero test mAP. Both exceed the 30 ms target on this CPU. Laptop workloads overlapped during timing. Earlier YOLOX-S single-frame export verification measured 69.88 ms for ONNX. The table uses the final six-frame verification run. Do not extrapolate these timings to Hailo.

The initial RT-DETR export failed numerical comparison. The pretrained configuration froze normalization on random weights. Training those layers and recomputing their running moments on training images alone resolved the proposal collapse. On the first validation sample the final checkpoint produced 1,341 distinct ranking scores out of 1,344 candidates after this refresh, up from seven before refresh. Exact score ties and near-ties can change proposal order. For the saved model the fifth calibration frame exchanged two query positions. We matched all 300 complete box-and-score tuples one-to-one, with the same 1e-4 absolute and relative tolerances. No row was discarded. Maximum absolute differences were 0.000015259 for YOLOX-S and 0.000003100 for RT-DETR over six calibration images per model. This comparison addresses conversion integrity alone.

Local exports are `build/run10b/yolox-s/detector.onnx` and `build/run10b/rtdetr-v2-r18vd-scratch/detector.onnx`. Each has a sibling `model.safetensors`. The challenger uses 20 denoising queries in training and the R18VD configuration with a six-class head. Static export tracer warnings restrict the evidence to batch one, 256 × 256.

## Virtual verification

The final virtual run passed 695 Python tests with four release checks deselected. CTest passed 2/2 with -Wall -Wextra -Werror. Ruff checked 162 files and mypy checked 156 with zero errors. The strict firewall found zero issues, the input check rejected 19 prohibited aliases, and the staged and working-tree whitespace checks passed. A separate release run failed exactly the four solver gates listed below.

## Release status

The clean training worktree is separate from a checkout with untracked third-party sources and a notebook. The commercial scanner was left active for all normal source paths. The original workspace's local scanner findings remain outside this branch. The 17 archived desktop handoff hashes still match. The current generator reproduces 6,528 cells. No native college solver was run on the laptop.

| Gate | Result |
| --- | --- |
| Fluent | BLOCKED_MISSING_INPUT |
| MAPDL | OPEN_MODEL_SCOPE, prior scoped evidence only |
| HFSS | BLOCKED_SOLVER_UNAVAILABLE |
| Fusion 360 | BLOCKED_AUTHENTICATION |
| Hardware, RF, optics, regulatory and road qualification | PHYSICAL_GATE_OPEN |

## Reproduce

Use a clean checkout, Git and Python 3.12. Keep dependencies and generated files in ignored paths. The following commands require network access only for dependencies and the two explicit resource pulls.

~~~powershell
python -m venv build/run10b/env
$py = ".\build\run10b\env\Scripts\python.exe"
& $py -m pip install -r ml/training/requirements.txt
& $py -m ml.training.roadvision_train_pipeline --check-firewall
& $py -m ml.training.roadvision_train_pipeline --clone-repos --pull-hf
& $py -m ml.training.roadvision_train_pipeline --train-yolox --epochs 2 --export-onnx
& $py -m ml.training.roadvision_train_pipeline --train-rtdetr --epochs 2 --export-onnx
~~~

Check every exit code. Use a clean output directory and only accept metrics.json written by a successful run. Outputs stay under build/run10b. The pinned YOLOX source must stay clean, including ignored bytecode. Zero models, images or external repository checkouts belong in the commit.

## What the smoke data measures

[Provenance](DATA_PROVENANCE_MANIFEST.json) pins the Run 9 CARLA range trace and the ordered labels with SHA-256 hashes of the original synthetic pixels. A moving frame supplies a range for a procedural silhouette on a newly drawn road. No RGB camera frames, fleet images, third-party graphics or pretrained weights enter optimization. The three generated routes and virtual cameras use distinct layouts, identities and trace cases. The monsoon clip drives training, fog drives validation and night drives evaluation. These are range sources. Weather augmentations are image-space approximations applied to training only. No calibrated visibility, road generalization, independent real route coverage, or field recall follows from this experiment.

Each example contains one labeled object. The six classes are vehicle, 2w_3w, pedestrian, animal_cattle_dog, pothole and speed_breaker. The runner checks route, vehicle, capture session, raw pixel hashes, source and annotation hashes before training. Train / validation / test counts are 24 / 6 / 6 with one example per class in each held-out split. Validation shares the repository's calibration partition. The test scorer uses the 100 highest scoring detections per image, a single best class per proposal and one match per target. It averages interpolated precision at 101 recall points over present classes and IoU 0.50 to 0.95 by 0.05. This small smoke metric cannot establish deployment quality.

## Data boundary

[Resource pins](../ml/training/sources.lock.json) record exact source commits, license URLs and hashes, model card URLs and file identities. Nine sparse code checkouts contain references only. The notebooks repository lacks a verified root grant. The two PekingU detectors and the relative-only Small depth checkpoint stay in a local evaluation cache. The RT-DETR run reads the R18 architecture configuration only. D3 keeps YOLOX as the baseline. Larger and gated variants remain excluded.

No new road images cleared D4. The clayrobotics teaser has no verified upstream rights chain. The Indian obstacle dataset's custom license text does not establish rights to each publicly sourced photo. No restricted parent is inferred from missing paperwork. The earlier Pandar128 decision remains isolated evaluation only. Lane training remains on hold. No upload of vehicle data was authorized or performed.

## Full-epoch CUDA execution

On an authorized CUDA or IndiaAI workstation install matching CUDA-enabled PyTorch and torchvision for the pinned versions, then install the other requirements and run the preflight and resource pulls above. Execute locally on that machine. No cloud job was submitted.

~~~powershell
./scripts/run_training_cuda.ps1 -Python $py -Model yolox -Epochs 100
./scripts/run_training_cuda.ps1 -Python $py -Model rtdetr -Epochs 100
~~~

Linux equivalent for the baseline is `python -m ml.training.roadvision_train_pipeline --train-yolox --device cuda --epochs 100 --size 640 --export-onnx`. Omission of a release runs the same small synthetic fixtures, even with more epochs. For an independently reviewed collection supply `-Release <approved_id>` in PowerShell or `--release <approved_id>` to the Python command. The checked-in registry intentionally grants no external collection.

A release reviewer controls config/training_releases.json separately from collected data. Each keyed entry needs dataset, source_sha256, dataset_sha256 (exact labels.json bytes), training_run equal to run10b, reviewer and rights_record. CARLA-synthetic needs synthetic_asset_rights. proprietary_fleet needs purpose equal to detector_training and explicit true values for consent_active, edge_redacted, faces_verified, plates_verified and retention_current. The reviewer must verify those records and refresh or withdraw permission before each job. These local gates consume attestations and cannot independently verify a consent service or identify an unredacted face. Do not move personal information into Git.

Stage only cleared one-object crops under build/run10b/reviewed/<approved_id> locally. labels.json is an array of records containing precisely route_id, vehicle_id, capture_session_id, split (train, calibration, evaluation), class_id (0–5 in the order above), xyxy (normalized), gap_m and pixel_sha256. Each crop is named <pixel_sha256>.rgb with 256 × 256 × 3 packed RGB bytes, already anonymized for fleet data. The training count must support complete pairs. The loader rejects links, unknown approvals, changed files and shared groups. It currently holds the reviewed set in memory. Multi-object scenes and distributed training need a separate loader.

## Deployment boundary

Measure warm single-image model calls only, excluding preprocessing, host ranking, transport and display. FP32 and ONNX CPU medians use ten trials each. Static NCHW export uses opset 17. ONNX structure and numerical agreement are separate checks. Hailo Model Zoo v2.20.0 is pinned to the 2.x line. DFC 3.34.0 parsing, representative INT8 calibration, operator fallback, concurrent timing, accuracy loss and actual Hailo-8L throughput remain unverified. No real-time or commercial readiness claim follows.
