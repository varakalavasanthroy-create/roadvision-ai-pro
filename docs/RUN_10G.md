# Run 10G · Test glare on empty roads

**SYNTHETIC_GLARE_ONLY** · **PUBLIC_RELEASE_PENDING** · **PHYSICAL_GATE_OPEN**

The [private Kaggle notebook](../notebooks/RoadVision_Glare_T4x2.ipynb) runs without a data mount or checkpoint. The [IPID converter](../scripts/prepare_ipid.py) runs separately on the custodian’s machine. Keep real footage, private records and model files off Git. The [D4 contract](RUN_10E.md) and IP-011 still apply to every image, derivative, label and teacher model. No registries, Run 10F sources or production interfaces change.

## Run the paired experiment on Kaggle

1. Create a fresh **private** notebook, import `RoadVision_Glare_T4x2.ipynb` and set **GPU T4 ×2** and **Internet ON**. Attach no data, weights or secrets. Keep the 109/120 checkpoint and its original reports in their existing location.
2. Run through **Build and audit**. The notebook checks the two GPUs, preserves PyTorch and torchvision, checks out RoadVision at `ad6faea13f1812285ce3012a307c5b26161d28b6`, runs its strict firewall and verifies the pinned YOLOX code. Run 10G helpers are embedded and hash checked. No GitHub or Kaggle CLI login is needed for the public code.
3. Review the counts below before starting **Train in parallel**. Each worker trains a fresh six-class YOLOX-S for 24 epochs at 384 × 384 with batch 16 and FP16 autocast. Both use the same seed, order, positive images, brightness and flip schedule. GPU 0 gets clear empty training scenes. GPU 1 gets the same empty scenes with bright halos, reflected light and streaks. Each model selects its best checkpoint by validation AP50–95. Training can diverge on GPU even with matched initial weights.
4. In **Inspect the trade-off**, review both models. For each arm compare the number of empty frames with any detection and with a pedestrian detection. Count each frame once, including frames with several detections. Check pedestrian hits by visibility, misses and all six class AP50 scores. A model that stops detecting people can also have zero false alerts.
5. Download `/kaggle/working/roadvision_run10g.zip` from Output. Keep it private. The ZIP includes two separate experimental weight files, static batch-one ONNX exports, training histories, metrics, `comparison.json`, `data_audit.json` and `sha256.json`. The notebook refuses to overwrite an existing run or archive. Start a new session to repeat.

| Partition | Each of six classes | Clear empty | Glare empty | Images seen by each model |
|---|---:|---:|---:|---:|
| Train | 180 | 180 control only | 180 glare only | 1,260 |
| Validation (calibration split) | 30 | 30 | 30 | 240 |
| Held-out evaluation | 120 | 120 | 120 | 960 |

In `data_audit.json`, `splits.train` describes all 1,440 available training frames. The `training.control` and `training.glare` entries describe the 1,260 frames each worker actually selects. Their `positives_sha256` values must match and their full training digests must differ. The comparison checks the arm order, initial weights and shared validation and evaluation digests. Packaging verifies both histories, weight files and ONNX exports. Start over if you change a setting after preparation.

The renderer creates 2,640 unique images across both arms. It verifies the existing CARLA telemetry and original fixture record before generating new procedural pixels. The new experimental images carry no commercial release approval. Poses, bloom and wet reflections are simulated. Split-specific drawing seeds and capture groups separate the partitions. Clear and glare versions of a given empty road stay in the same partition. Each held-out class has 24 instances each in clear, fog, rain, night and glare.

The detector order is vehicle, 2w_3w, pedestrian, animal_cattle_dog, pothole, speed_breaker. Count a pedestrian hit at confidence ≥0.25 and IoU ≥0.50. Apply class-aware NMS at IoU 0.60. COCO AP uses the ranked detections separately. The speed test excludes sensor capture, preprocessing, transfers and display. Neither T4 throughput nor CPU parity clears Hailo or physical gates.

## Compare the existing model locally

The earlier 109/120 positive frames and 3/8 glare false alerts came from a different test set. Preserve this result. To compare fairly, score the original model on the exact Run 10G test set using its existing trusted local inference pipeline. No model is loaded by the following commands.

From the project checkout install `python -m pip install -e ".[dev]"`, or from the extracted portable kit use `python -m pip install -r requirements.txt`. Use Python 3.11+ and substitute private paths. Verify the downloaded ZIP and audit hashes independently. Export creates a fresh directory and stops if the generated split digest differs from the notebook’s. Use the same renderer and numerical library versions if hashes differ.

```sh
python -m scripts.glare_holdout export /private/data_audit.json /private/glare-replay
python -m scripts.glare_holdout score /private/data_audit.json /private/glare-replay/labels.json /private/predictions.json "$ORIGINAL_MODEL_SHA256"
```

For the step between export and score, run local inference only on the PNG files. Write a separate JSON object with these fields.

| Field | Meaning |
|---|---|
| `model_sha256` | Previously verified lowercase SHA-256 of the unchanged baseline |
| `evaluation_sha256` | Value of `splits.evaluation.sha256` from the Kaggle audit |
| `frames` | Object keyed by each PNG stem (raw RGB digest), including every negative. Each value is a list of up to 100 post-NMS detections. Use an empty list for no detections. |

Each detection is `[left, top, right, bottom, score, class_index]` in normalized original-image coordinates, with zero-based class index and objectness times class probability. Preserve detections down to at least 0.25. The scorer independently regenerates the entire requested evaluation split in temporary storage and checks its digest, labels and prediction coverage. Use the NumPy and Pillow versions recorded in `data_audit.json` under `renderer` to troubleshoot differences. The model identity is declared by the trusted inference process and cannot be authenticated from predictions alone. Keep the previous model frozen. No automatic promotion is implemented.

## Prepare IPID annotations only after clearance

The [17-clip IPID subset](https://github.com/Drupad-DeV/Indian-Pedestrian-Intention-Dataset/tree/efcbac2f448cdca77050348b8d0d75a0b881067e) is pending review. The published MIT declaration and a permission request do not confer D4 approval. Obtain evidence for the exact videos, XML annotations, contributor authority, lawful Indian capture, upstream labeling, commercial training, relabeling, model distribution, private Kaggle processing, privacy, redaction, retention and deletion. Do not mount IPID or the other quarantined archives in this notebook.

```sh
python -m scripts.prepare_ipid template /private/ipid-intake.json
python -m scripts.prepare_ipid convert /private/annotations /private/ipid-intake.json "$INTAKE_SHA256" /private/proposals
```

- Generate a new blank form first. Only a trusted custodian with clearance may prepare the signed-off inventory and provide its SHA-256 independently. Supply distinct terms and HTTPS evidence for footage and labels, a verified original release SHA-256 and opaque references. Each boolean needs supporting evidence. The converter cannot establish legal authority.
- For each authorized clip, record an opaque ID, verified frame count, anonymous route, camera vehicle, recording and session IDs, split, original video hash, and the XML path and hash. Use relative paths under the trusted root. The converter checks XML bytes. The custodian verifies the video and release digests independently. No video is read, extracted, blurred or uploaded.
- `track_groups` maps local CVAT track IDs to stable anonymous group IDs, for example `{"4":"actor12","5":"actor13"}`. Keep correlated tracks, clips from one recording and shared routes, camera vehicles and sessions together. If grouping is unknown, hold the clip. A pedestrian-only subset may contribute to just one partition of a future reviewed release.
- The converter expects CVAT 1.0/1.1 video tracks with `Person` or `Pedestrian` labels, zero-based frames and axis-aligned boxes on 1920 × 1080 images. It excludes `outside=1`, preserves occlusion and keyframe state and records walking, standing, running or unknown action. It neither interpolates absent boxes nor assumes frames without boxes are negatives.
- Require one task with the full frame count and original dimensions. Verify the frames are unflipped and contiguous. Conflicting mode, orientation, range or sampling metadata, unresolved group IDs and two visible tracks for the same actor in one frame stop conversion.
- Inspect `review.json` and `<split>.proposals.json` privately. COCO category 3 corresponds to model index 2. Image names are placeholders for future authorized redacted frames. The proposals lack image bytes, per-image pins and exhaustive review. They grant no training authority. Confirm the real XML layout and coordinate convention before use. Review near duplicates and all six classes on every selected frame. An independently approved release must contain positives for all six classes in every split.
- The separate pedestrian VOC archive remains on hold. Verify its real JPEG encoding, filename pairing and coordinate convention before any correction. A one-pixel overflow alone cannot justify silently clamping labels. No original archives are modified.

## Reproduce and verify

```sh
python -m pytest -q tests/test_run10g.py
python -m scripts.build_glare_notebook /private/Glare-rebuilt.ipynb
```

The notebook embeds [the renderer and diagnostics](../ml/training/glare.py) and reuses the pinned Run 10F training and ONNX checks. The synthetic rehearsal tests the pipeline only. Commercial, hardware and road-safety validation remain separate.

## Private CLI submission and monitoring

Use a terminal with Kaggle CLI 2.2.6 installed and authenticated for your own account. Run from the repository root. Confirm the existing notebook list first. Keep tokens and one-time codes in the official sign-in flow. Never place them in Git, a notebook, a chat or an output. The CLI runs on the operator machine. The T4 workers need no secrets.

```sh
kaggle kernels list --mine --search roadvision
python -m scripts.run10g_kaggle submit /private/new-job ACCOUNT
python -m scripts.run10g_kaggle watch /private/new-reports ACCOUNT/roadvision-run10g-glare-t4x2-b7c5cea/VERSION
python -m scripts.run10g_kaggle compare /private/new-reports
```

Replace ACCOUNT and VERSION with the exact version reference printed after submission. Each output directory must be new. Use `stage` in place of `submit` to generate only the metadata and pinned notebook offline. The submit command requests `NvidiaTeslaT4` (T4 ×2), private visibility and no attached sources. If a related job exists or submission is interrupted, inspect its exact version before proceeding. Avoid duplicate training. The watcher reports the last control and glare epochs visible in the session log. A missing progress entry can reflect delayed log delivery. On completion it verifies the two report digests, GPU identities and matched split counts, then reports pedestrian hits out of 120, recall percentage, glare hits out of 24, and any and pedestrian alerts on 120 glare negatives. The delta is glare minus control. Comparing recall percentages gives percentage points. The earlier 109/120 is a different evaluation set.
