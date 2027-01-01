# Fleet custody and replay

## India shadow fleet · S05/S09/S12

**PHYSICAL_GATE_OPEN**. Day 1 covers preparation and authorized offline replay. Public-road collection requires G1–G4 acceptance, a signed G5 plan and installation, privacy and operating permissions. Keep the optical enable physically disabled and live visual, audio and haptic alerts suppressed on public roads. The following checks confer no right to collect, transfer or train.

1. Keep an access-controlled installation record separate from training and incident data. Record vehicle category, new/existing model status, manufacture date, OEM equipment, accessory voltage, approved bracket, independent tether, calibration revision and the D5 remount result. Compare M2/M3/N2/N3 applicability with the [corrected CMVR schedule](compliance/india_regulatory_dossier_2026.md#cmvr-vehicle-obligations). Log FCW timing, lane quality and observed coverage gaps in passive evaluation. Never credit the pod for braking, stability, drowsiness, blind-spot, moving-off or certified lane-warning obligations.
2. Stratify encounters by two-wheelers, pedestrians, cyclists, vehicle type, illumination, weather and road class. Report exposure hours, distance, eligible encounters, misses and false urgent alerts by stratum. Keep CY 2024 national counts, CY 2022 fatality shares and the dated NH inventory separate. None supplies device performance or a route list.
3. Use only a locally reviewed, rights-cleared map subset with a version, digest, coverage, direction and validity review. Verify the route and carriageway before using the 50 m match. Suppress the advisory if mapping, GNSS freshness, uncertainty, visibility or direction is unresolved. A nearby point cannot confirm a hazard, override D1 or identify the road travelled. Document parallel-road false matches. No location history or map export.

### Local incident review

The [iRAD/eDAR manual, PDF p. 13](https://edardemo.parivahan.gov.in/downloads/iRAD_MANUAL_May_2024.pdf#page=13) distinguishes weather, lighting and visibility. The [local projection](../pod/incident_context.py) accepts explicit permission and emits only the three [schema fields](incident_context.schema.json). It performs no storage, encryption, accident determination or government submission.

| Field | Interpretation and rejection test |
|---|---|
| `schema` | Require `rv.road_context.v1`. Reject extra keys including position, time, identifiers and media. |
| `weather` | Accept only `clear`, `rain`, `fog` or `unknown`. A glare flag cannot determine weather. |
| `near_nh_blackspot` | A valid fix yields true for a local match or false for no match. An invalid fix yields null. False cannot establish that the road is free from risk. Review map coverage separately. |

Test denied permission, invalid fix, uncertain map, expiry, withdrawal and unauthorized fields. Keep this projection separate from the [encrypted incident envelope](../pod/telemetry/incident.schema.json). Block persistence until authority, encryption, retention and deletion have been independently verified. No raw footage, eye data, cabin audio, precise location or automated eDAR/iRAD submission. Human reconciliation requires independent evidence and a lawful basis. D4 and IP-011 remain binding. ThirdEye stays evaluation-only and IndiaScene365 remains quarantined. No local archive uploads.

## Offline capture review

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
