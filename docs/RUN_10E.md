# Run 10E — D4 public Indian road data

**PUBLIC_RELEASE_PENDING · zero approved images · PHYSICAL_GATE_OPEN**

The [Master Plan](ROADVISION_AI_PRO_MASTER_PLAN_V2.0.md) adds a narrowly scoped
`verified_public` origin for six-class detector training, validation and held-out
evaluation. The operator need not own a camera. The project must independently
approve a particular release. The [policy](../config/approved_commercial_stack.yaml)
starts with no public registry pins. The generic fleet/CARLA validator and Hailo
calibration allowlist remain closed to this new origin. The six-class research
output is not the eight-class IN-1 production interface.

## Acquisition audit

The [source ledger](RUN_10E_SOURCES.md) covers the 19 initial leads and further
searches. License labels and historical author statements do not grant project
approval. No reviewed public archive is currently available for ingestion.

| Class | Most relevant lead | Outstanding evidence or work |
|---|---|---|
| vehicle | RADROAD, Atal Setu | Verify capture and privacy records, split motorbikes from cars |
| 2w_3w | RADROAD, auto-rickshaw collection | Confirm Indian capture and upstream ownership, label motorized units separately |
| pedestrian | Kerala IPID, IIT Delhi | Resolve privacy basis and video grouping, remove shadow targets |
| animal_cattle_dog | Chittoor contributor | Confirm license and species, exclude other animals |
| pothole | RADROAD, Chittoor contributor | Obtain original rights and separate potholes from cracks and manholes |
| speed_breaker | RADROAD, original speed hump collection | Establish location and groups, distinguish actual bumps from signs and rumblers |

All six classes need positive examples in **each partition**, not every image.
Review all visible targets, including missing classes in single-purpose collections.
Preserve valid negatives. Assign globally consistent opaque route, camera vehicle
and capture session IDs before splitting. No shared group, repeated pixels or
near-duplicate frames across partitions. Verify near duplicates in the independent
review. The loader checks exact decoded duplicates and group IDs.

## Independent review before acquisition

1. Obtain source metadata and a provider or custodian's evidence package. Require
   original capture location, ownership of images and labels, version, original
   digest and every upstream data and labeling model dependency. Check commercial
   training, model distribution, attribution and private Kaggle processing rights
   separately. Only MIT, Apache-2.0, CC0-1.0 and CC-BY-4.0 covering the actual
   material qualify for this path. Check privacy basis, face/plate redaction,
   location and EXIF removal, retention, revocation and applicable processing terms.
   Reject uncertain inputs. Keep personal evidence outside Git and Kaggle.
2. IP-011 is unchanged. RDD2022, N-RDD2024, archives, relabels and mirrors remain
   quarantined. All firewall exclusions apply through upstream imagery, labels and
   teacher models. Do not reclassify public data as fleet or synthetic. Prior
   evaluation-only datasets keep their scope.
3. The custodian prepares a reviewed ZIP. Each of train, calibration, evaluation
   contains annotations.json alongside flat ASCII JPG/PNG names. Use COCO
   categories with the six exact names in the table, image rows with integer id,
   file_name, width, height, sha256 of encoded bytes, source_id and the three IDs
   route_id, vehicle_id, capture_session_id. Use unique integer annotation IDs,
   image_id, category_id and individual pixel [x,y,width,height] boxes without
   crowds. Keep one source_id per image. The registry can cover multiple origins.
4. An independent reviewer issues a separate UTF-8 JSON object keyed by the
   lowercase SHA-256 of each final annotations.json file. A project maintainer
   reviews the evidence and pins the exact registry digest in public_detection
   through a policy PR. Deliver the digest independently. Do not use a digest
   computed from an untrusted Kaggle mount as authorization. Remove revoked pins
   and stop use of old notebooks, artifacts and derived releases. Apply retention
   and deletion at every sink. The importer and notebook require the pin in both the reviewed
   checkout and a fresh policy read from GitHub main. The notebook repeats the
   check just before starting the workers. Network errors stop the run. Update
   REF to the revision that includes the active pin. Withdrawals during a run
   still require stopping that run and handling prior outputs.

### Registry contract

Three grants, one per split, each require the following fields. The authoritative
[validator](../datasets/commercial/public_detection.py) does not create grants.

| Fields | Required content |
|---|---|
| dataset, training_run, split | verified_public, roadvision-t4x2, exact split name |
| reviewer, rights_record, policy_record, valid_until | Opaque evidence references and last valid UTC date YYYY-MM-DD |
| kaggle_processing_permitted | Explicit true only on clearance |
| package_url, package_sha256, package_bytes | Same direct HTTPS ZIP without credentials, query or redirects, exact lowercase SHA-256 and byte count |
| sources | Object keyed by exactly the source IDs used by that partition, consistent across splits |

Each source requires country IN, release, source_url, source_sha256, image_license,
annotation_license, image_license_url, annotation_license_url, attribution_record,
privacy_record, origin_record, grouping_record and label_lineage. Use stable HTTPS
URLs, exact upstream digest and auditable evidence references. The reviewer must
affirm image_rights, annotation_rights, commercial_training, model_distribution,
privacy_review, redaction_verified, original_capture_verified,
all_six_exhaustively_checked, ip011_reviewed and kaggle_processing_permitted.
These declarations are meaningful only with independent evidence. Keep required
notices with the release and its outputs.

### Stage and train after clearance

Run from the reviewed checkout on a trusted machine with an output directory
outside Git. Use a fresh destination. For a controlled local delivery append
`--local /path/to/release.zip`. The same byte count and digest checks apply.

```sh
python -m pip install -e ".[public-data]"
python -m scripts.acquire_public_detection /private/approvals.json "$REVIEW_PIN" /private/data
```

The importer checks authorization before fetching and only stages listed image
and annotation bytes. It validates boxes, image dimensions, decoded duplicates
and common embedded metadata such as EXIF, XMP and PNG text. Use a clean
single-frame JPEG or PNG with a simple ASCII filename composed of letters,
digits, periods, hyphens and underscores. These checks do not detect every kind
of personal information. The importer does not anonymize, translate labels or verify the
truth of license statements. Check decoded content and redaction locally before
cloud upload. Attach the cleared folder and reviewer registry as two separate
private read-only Kaggle datasets. Import the [Run 10E notebook](../notebooks/RoadVision_Run10E.ipynb)
into a fresh private session with Internet and T4 ×2. Set DATA to the parent of
the three split directories, REGISTRY to the other mount's JSON file and
REGISTRY_SHA256 to the independently issued pin. No secrets are required by the
notebook. Run sections 1–3 first. Inspect the split and object counts, then run
sections 4–6. GPU 0 trains YOLOX-S and GPU 1 trains RT-DETRv2 R18 from scratch.
Keep the model handoff private. Training access grants no production permission.

The default PUBLIC_COCO path stops on missing review. REVIEWED_COCO preserves
the independent fleet/CARLA contract and requires a separate project pin in
`fleet_carla_t4x2_registry_sha256`. A public grant cannot satisfy that mode.
SYNTHETIC is a separate explicit
experiment. Local CPU rehearsal used 12/6/6 generated frames, one epoch at 192²
and batch two per model. Both ONNX comparisons passed. Maximum absolute errors
were 1.53e-5 and 2.39e-6 respectively. Both held-out AP50 scores were zero.
This supplies no Kaggle GPU, real-world accuracy or release evidence.
