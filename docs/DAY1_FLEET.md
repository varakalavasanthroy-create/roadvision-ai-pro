# Fleet custody and replay

**Independent approval required.** Keep raw MP4s, ROI sidecars and drafts on the consented edge workstation. Use an access-controlled, encrypted workspace with dumps disabled and an approved offline MP4 decoder (site-provisioned OpenCV and backend license review). Do not connect a cloud drive. Never share decodable faces, plates, audio, timestamps, original names or GPS. Follow the custodian's revocation and deletion procedure. No automated permission decisions.

1. Obtain a separately reviewed UTF-8 JSON plan and its out-of-band SHA-256. Require dataset proprietary_fleet, release, prelabel_sha256 matching PRELABEL in the script, reviewer, rights_record, deletion_record, an aware expires_utc, and the explicit booleans enforced in [authority](../scripts/datasets/ingest_proprietary_fleet.py). The scope must include original lawful Indian capture, active consent for shadow logging and commercial use, annotations, private Kaggle, offline prelabeling, privacy and IP-011. The script cannot establish these facts.
2. Under videos include one object per MP4. Set file to a safe basename, sha256 to the complete MP4 digest, count to the exact decoded length, stride to a positive integer and split to train, calibration (validation) or evaluation (test). Supply opaque route_id, vehicle_id, capture_session_id and scene_id. Keep all related components together. The tool derives video_id from file bytes. Each partition must be nonempty.
3. Key reviews by every sampled zero-based frame number as decimal text. Each review needs sha256 of decoded interleaved RGB8 bytes, complete, face and plate. Use independently reviewed arrays of integer [left, top, right, bottom] exclusive-end boxes. Empty arrays require a verified absence. The sidecar is the offline detector input. Missing, uncertain or mismatched pixels abort. Padding and opaque masking precede Gaussian blur. Reject uncertain redaction at visual review.
4. On the private workstation use absolute paths and fresh outputs. The pinned R34 prelabel export is a provisional four-class transfer. Review all six classes exhaustively, especially the untrained pothole and speed-breaker heads. Prelabels cannot become ground truth automatically.

```bash
python -m scripts.datasets.ingest_proprietary_fleet stage --plan "$PLAN" --pin "$PLAN_SHA" --root "$VIDEOS" --out "$DRAFT" --model "$PRELABEL_ONNX"
# Correct each proposals.json offline and save annotations.json alongside it.
# Have a separate custodian review every image, annotation, split and digest.
python -m scripts.datasets.ingest_proprietary_fleet finalize --plan "$PLAN" --pin "$PLAN_SHA" --root "$DRAFT" --out "$FLEET" --registry "$REGISTRY" --registry-pin "$PIN" --replay-pin "$MIXED_SHA"
```

The separate registry must bind each exact annotation digest to the correct split and plan digest (source_sha256), release, training run roadvision-t4x2, reviewed pixels, independent rights, six-class checks, retention, model revision and private processing in [the existing loader](../ml/training/r34_data.py). No grants are created. Only metadata-free reviewed images, COCO annotations and the D4 manifests are copied into a fresh release. No upload occurs.

Generate training replay hashes locally for independent review, from a clean checkout in the same reviewed software environment as Kaggle. Pin the raw index as synthetic_replay.mixed_training and the transformed inventory as synthetic_replay.physics_sha256. Confirm asset rights first.

```python
from pathlib import Path
from ml.training import glare, physics_replay
cache = Path("build/custody/replay").absolute()
cache.parent.mkdir(exist_ok=True, parents=True)
audit = glare.prepare(cache, [120, 5, 120])
train = glare.select(cache, audit, "glare")["train"]
rows = [dict(r, source="CARLA-synthetic", split="train") for r in train]
_, pin = physics_replay.prepare(rows, cache.parent / "weather")
print(audit["index_sha256"], pin)
```

Use [the private T4×2 notebook](../notebooks/RoadVision_RTDETRv2_R34_T4x2.ipynb) only after review. It defaults off. Each update uses 14 fleet images and six synthetic frames with glare or fog plus seeded rain streaks. Weather rendering uses image-plane depth and glare proxies. The original synthetic evaluation set remains separate for the 105/120 pedestrian retention check. ThirdEye remains EVAL_ONLY pending separate permission. No training, calibration or redistribution rights follow from a license badge.
