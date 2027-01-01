# RT-DETRv2 R34VD transfer and evaluation

**Primary experiment only.** D3 still keeps YOLOX as the reference under the human-controlled policy. Megvii `yolox_s.pth` remains evaluation-only and is never an initializer here. The [R34VD card](https://huggingface.co/PekingU/rtdetr_v2_r34vd/blob/5d60d8fb5eb2a3ee5575bf200ecbce4e2cfa420c/README.md) declares Apache-2.0 and COCO pretraining. This covers the declared checkpoint license. D4 still requires independent review of upstream rights, private processing and any release. No commercial dataset is approved by this change.

## Reproduce the CPU export

Run from a fresh checkout with Python 3.11. Use new output directories outside the worktree or under ignored `build/`. Install the CPU wheels only in a CPU environment.

```sh
python -m pip install -e ".[dev,continuous]" transformers==4.57.6 safetensors==0.8.0
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0 torchvision==0.23.0
python -m scripts.hardware.ml_pipeline r34 build/r34-transfer --weights build/r34-source --fetch --zoo /path/to/pinned-zoo
```

Omit `--fetch` for a local copy of exactly the four [hash-pinned files](../ml/training/r34.py). The optional checkout must be Model Zoo 2.20.0 at `4a189d6ee6c99bdb19a70d998b49a86d25ac61c7`. The static check verifies the ONNX contract only. Hailo-8L DFC 3.34.0 compilation, HEF and target latency, power and accuracy remain unverified.

| Verified artifact | SHA-256 |
|---|---|
| Original model.safetensors | `d67528a6c4bbaece03d65feefbba94052894aa6520aa1f65c083cd0f7b92d612` |
| Historical CPU transfer ONNX, seed 42 | `9f0ed9f7ec3ccbcfa16b8202bc191a7e9b8d9a953b692ba10a86d63705ab57e9` |

The checkpoint loaded without missing or unexpected tensors. Transfer keeps the R34 backbone, queries and regressors. The first four class rows use source car/bus/truck, bicycle/motorbike, person and dog/cow rows. Pothole and speed-breaker logits start at a 1% prior. Real training and accuracy remain pending. The self-contained opset 17 graph accepts float32 RGB [1,3,640,640] in [0,1] and emits logits [1,300,6] and normalized boxes [1,300,4].

**Historical uncompensated graph. Prediction parity 6/6. Raw tensor parity 0/6.** The six reviewed synthetic evaluation fixtures cover one scene per class. Each must have a single one-to-one assignment of all 300 proposals across six probabilities and four pixel corners. Require score error ≤0.0001, corner error ≤0.5 px and no changes at ≥0.25, ≥0.50 or >0.90. Maximum differences were 0.00001552 and 0.18462 px. The same graphs failed raw logit/normalized-tensor equality at rtol and atol 0.0001. The report preserves both results. Keep production promotion on hold. No claim of detector accuracy follows from parity.

### Current compensated graph

Follow [the pinned CPU procedure](../ml/training/R34_PREFLIGHT.md) and retain reference, candidate and cross-graph reports. Use a new output directory. The compiler intake checks both six-frame comparison sets, the pinned source digests, class order, runtime optimization setting and reviewed graph digest. Reject the historical export and the CPU-only reference for DFC. An offline numerical pass cannot establish real-road performance, rights to train or HEF compatibility.

## Private T4 ×2 run

Use the [notebook](../notebooks/RoadVision_RTDETRv2_R34_T4x2.ipynb) only after review. It checks out the exact reviewed current main, preserves Kaggle CUDA PyTorch and requires explicit start. The registry is detached from the images. An empty, changed or withdrawn registry prevents training. There is no synthetic-only fallback. No real-data or T4 run has been authorized.

1. A custodian prepares flat image folders `train`, `calibration` and `evaluation`. Each contains `annotations.json` with all six RoadVision categories, valid COCO boxes, unique images with `sha256`, `source_id=proprietary_fleet`, dimensions, route, vehicle, capture session and scene/video/clip IDs. Use the exact [manifest schema](../datasets/commercial/provenance.py) for `manifest.json` per split. Verify edge redaction, consent, face and plate removal before any cloud transfer. Encoded and decoded pixel hashes, metadata and split isolation are checked separately.
2. Generate the synthetic inventory with `glare.prepare(fresh_path, [120, 5, 120])` using the intended renderer versions. Obtain separate rights for that exact index. The old smoke grant alone cannot authorize mixed training.
3. The reviewer supplies a JSON object keyed by the three annotation SHA-256s and pins its digest under `fleet_carla_t4x2_registry_sha256` through independent review. Each grant names its split, dataset, release, source SHA-256, reviewer, rights record, zoned ISO `expires_utc`, purpose `detector_training` and training run `roadvision-t4x2`. Require true consent_active, edge_redacted, faces_verified, plates_verified, retention_current, mixed_training, ip011_reviewed, kaggle_processing_permitted and all_six_exhaustively_checked. The [intake](../ml/training/r34_data.py) requires the exact revision, sha256, rights_record, commercial_training, upstream_reviewed, private_kaggle and model_distribution in pretraining. Bind synthetic_replay to source CARLA-synthetic, a rights_record and the mixed_training index hash. Both committed and live main policy pins must match at intake, during training and before export.
4. Every global optimizer update comprises 14 real examples, three fog and three glare replays. Two NCCL ranks each accumulate five pairs in FP16. Incomplete fleet tails wrap deterministically. Only the train split participates. The held-out 120 synthetic pedestrian frames require at least 105 hits with confidence ≥0.25 and IoU ≥0.50. A failed check writes diagnostics and stops before candidate export. This is a regression fixture, independent of the preserved checkpoint.
5. **ThirdEye remains EVAL_ONLY pending permission.** Keep it detached. The separate private benchmark path accepts only a reviewed six-class COCO holdout after training and retention. Each grant must bind `evaluation_only_sha256` to the detached `evaluation.json` for provider `thirdeyelabs/indian-road-benchmark`. Its scope, license, expiry, image and annotation rights, privacy, independent holdout, processing and IP-011 assertions are mandatory. The declared public badge alone is insufficient under the narrower experiment license list. No benchmark frame may enter the mixer or Hailo calibration.
6. Retain outputs privately according to the approved retention policy. No baseline is overwritten, no dataset or model is uploaded, and no registry changes occur.
