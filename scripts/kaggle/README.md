# Run 10D · Kaggle T4 ×2

Import [the notebook](roadvision_kaggle_t4x2.ipynb) into a **private** Kaggle
notebook, choose **GPU T4 x2**, **Internet ON**, Python ≥3.11 and the supplied
CUDA torch/torchvision pair. In **Add-ons → Secrets**, add and enable
`GITHUB_TOKEN` (fine-grained repository Contents read). Optionally enable both
`HF_TOKEN` (scoped write) and `HF_REPO_ID` (existing private model repo
`owner/name`) to upload ONNX and the two JSON files. Leave both disabled for
local output. Keep credentials out of cells. The notebook uses temporary Git
askpass, constrains installed CUDA packages during `pip install -e .`, and
runs training in a fresh process from repository root.

Use a reviewed commit as `REF` for reproducibility. Run all cells with a fresh
output path. The default **SMOKE_TEST_ONLY** runs one seeded CPU training step
with synthetic pixels, 128² and 30 queries. No data attachment is needed.
For a dependency-light CLI check from the repository root run

```sh
python -m scripts.kaggle.kaggle_train_rtdetr --mode SMOKE_TEST_ONLY --dry-run --out build/run10d-plan
```

Remove `--dry-run`, supply `--zoo /path/to/hailo_model_zoo` and choose a new
output directory for actual export. A dry run never produces a model.

## Reviewed data

For **REAL_D4_APPROVED_DATASET** set MODE explicitly, attach the approved
release as DATASET and an independently maintained REGISTRY file from a
separate read-only Kaggle input. Only use data cleared for this environment.
Failed checks stop execution. The notebook launches two NCCL workers with fp16
AMP, two samples per worker per batch, 640² RGB, fog, glare and rain
augmentation. The pinned PekingU/rtdetr_v2_r18vd configuration supplies the
architecture. Training starts from scratch to exclude inherited COCO weights.
Set EPOCHS explicitly for the intended run. CHALLENGER optionally emits a
request for the separate D3 trainer (`YOLOX-S` or `RF-DETR-` followed by
`nano`, `small`, `medium` or `large`). No additional trainer is launched.

Each of `train/`, `calibration/`, `evaluation/` contains flat JPG/PNG files,
`annotations.json` and `manifest.json`. Use COCO categories matching every
IN-1 name once, individual xywh boxes and images with id, file_name, width,
height, sha256, route_id, vehicle_id and capture_session_id. Keep all three
group identifiers disjoint across splits. The registry reviewer binds each
annotation file (including image hashes) to its original source digest and
checks consent, edge redaction or synthetic asset rights. One origin per split,
exactly `CARLA-synthetic` or `proprietary consented Indian dataset`. The latter
maps to proprietary_fleet inside the repository validator and requires
edge_redacted true. Pandar128 remains isolated in Run 10C for parity only.

Example split manifest and separate registry entry, with placeholders for
reviewed lowercase SHA-256 values

```json
{"sha256":"<annotation digest>","training_lineage":"run10d",
 "dataset_lineage":{"dataset":"CARLA-synthetic","release":"r1",
 "sha256":"<source digest>","edge_redacted":false}}
```
```json
{"<annotation digest>":{"dataset":"CARLA-synthetic","release":"r1",
 "source_sha256":"<source digest>","training_run":"run10d",
 "edge_redacted":false,"synthetic_asset_rights":true}}
```

## Stage 4.5

Keep `/kaggle/working/run10d/` private. Real runs save a state dict.
`detector.onnx` accepts static batch-one NCHW float32 RGB in [0,1] and
returns normalized N×4 cxcywh and N×8 probabilities in IN-1 order.
`run10d_kaggle_summary.json` reports one frame of set-wise parity, not mAP.
The runner invokes `tools/run10c/hailo8l.py --check-inputs` at Zoo v2.x
2.20.0 commit `4a189d6ee6c99bdb19a70d998b49a86d25ac61c7`.

Set RECIPE to a reviewed resolved YAML to bind its hash. Transfer only the
approved calibration images into a dedicated flat directory. Recheck on the
DFC 3.34.0 host with

```sh
python tools/run10c/hailo8l.py detector.onnx --zoo /path/to/zoo --dry-run --recipe resolved.yaml --calib /path/to/images
```

`hailo8l_approval_template.json` leaves rights_record blank for independent
review. Never approve a smoke model. Compilation, operator support, INT8
accuracy and hardware targets (<30 ms, ≥25 FPS, ≤1.5 W typical) remain open.
