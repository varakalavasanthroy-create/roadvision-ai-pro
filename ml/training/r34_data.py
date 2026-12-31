"""Fleet-only D4 intake. ThirdEye can enter a separate evaluation pass, never the mixer."""

import json
import random
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from datasets.commercial.provenance import Approval, validate_manifest
from datasets.commercial.public_detection import (
    _fields,
    _screen,
    _validate_coco,
    exclusions,
    original_review,
)
from ml.training.r34 import FILES, REV
from ml.training.reviewed import checked, plain
from ml.training.synthetic import CLASSES, SPLITS, Row, digest
from scripts.acquire_public_detection import pixel_hash
from scripts.hardware.indian_data import grouped, replay_review

FLEET = "proprietary_fleet"
EVAL = "thirdeyelabs/indian-road-benchmark"


def grants(root: Path, registry: Path, pin: str, replay_sha: str) -> Row:
    if registry.resolve().is_relative_to(root.resolve()) or root.resolve() != root:
        raise ValueError("separate independent registry and absolute unlinked fleet root required")
    records = original_review(plain(registry), pin)
    replay_review(registry, pin, "mixed_training", replay_sha)
    for item in records.values():
        if item["dataset"] != FLEET:
            raise ValueError("fleet only")
        checked(FLEET, item)
        weights = item["pretraining"]
        if (
            not all(
                item.get(k) is True
                for k in (
                    "mixed_training",
                    "ip011_reviewed",
                    "kaggle_processing_permitted",
                    "all_six_exhaustively_checked",
                )
            )
            or not all(str(item.get(k) or "").strip() for k in ("reviewer", "rights_record"))
            or datetime.fromisoformat(item["expires_utc"]) <= datetime.now(UTC)
            or item["training_run"] != "roadvision-t4x2"
            or weights.get("revision") != REV
            or weights.get("sha256") != FILES["model.safetensors"]
            or not str(weights.get("rights_record") or "").strip()
            or not all(
                weights.get(k) is True
                for k in (
                    "commercial_training",
                    "upstream_reviewed",
                    "private_kaggle",
                    "model_distribution",
                )
            )
        ):
            raise ValueError("incomplete fleet, private processing or exact checkpoint grant")
    return records


def _rows(folder: Path, doc: Row, seen: set[str]) -> list[Row]:
    _screen(doc, exclusions())
    _validate_coco(doc)
    categories = {c["id"]: CLASSES.index(c["name"]) for c in doc["categories"]}
    boxes: dict[int, list[list[float]]] = defaultdict(list)
    for a in doc["annotations"]:
        x, y, w, h = a["bbox"]
        boxes[a["image_id"]].append([categories[a["category_id"]], x, y, x + w, y + h])
    rows = []
    for im in doc["images"]:
        path = folder / im["file_name"]
        data = plain(path)
        pixels = pixel_hash(data, im)
        if digest(data) != im["sha256"] or pixels in seen:
            raise ValueError("modified or duplicate pixels")
        seen.add(pixels)
        rows.append(
            dict(
                path=path,
                sha=im["sha256"],
                targets=boxes[im["id"]],
                width=im["width"],
                height=im["height"],
            )
        )
    return rows


def fleet(
    root: Path, registry: Path, pin: str, replay_sha: str, seen: set[str]
) -> dict[str, list[Row]]:
    records = grants(root, registry, pin, replay_sha)
    result = {}
    groups = {}
    for split in SPLITS:
        folder = root / split
        raw = plain(folder / "annotations.json")
        sha = digest(raw)
        g = records.get(sha)
        if not g or g["split"] != split:
            raise ValueError("unapproved or swapped split")
        manifest = json.loads(plain(folder / "manifest.json"), object_pairs_hook=_fields)
        _screen(manifest, exclusions())
        validate_manifest(
            manifest,
            raw,
            {sha: Approval(FLEET, g["release"], g["source_sha256"], g["training_run"], True)},
        )
        doc = json.loads(raw, object_pairs_hook=_fields)
        if any(im["source_id"] != FLEET for im in doc["images"]):
            raise ValueError("foreign source")
        groups[split] = doc["images"]
        result[split] = [dict(row, source=FLEET, split=split) for row in _rows(folder, doc, seen)]
    grouped(groups)
    return result


def benchmark(folder: Path, records: Row, seen: set[str]) -> list[Row]:
    """Separate release. Only callable after training. No ThirdEye training or calibration grant."""
    grant = plain(folder / "evaluation.json")
    if len(records) != 3 or any(
        g.get("evaluation_only_sha256") != digest(grant) for g in records.values()
    ):
        raise ValueError("benchmark EVAL_ONLY review absent")
    item = json.loads(grant, object_pairs_hook=_fields)
    if item.pop("provider") != EVAL or item["scope"] != "EVAL_ONLY":
        raise ValueError("wrong benchmark")
    _screen(item, exclusions())
    if (
        not all(
            item.get(k) is True
            for k in (
                "privacy_review",
                "faces_verified",
                "plates_verified",
                "ip011_reviewed",
                "private_kaggle",
                "image_rights",
                "annotation_rights",
                "independent_holdout",
            )
        )
        or not item.get("rights_record")
        or datetime.fromisoformat(item["expires_utc"]) <= datetime.now(UTC)
        or item["license"] not in ("Apache-2.0", "MIT", "CC0-1.0", "BSD-2-Clause", "BSD-3-Clause")
    ):
        raise ValueError("benchmark pending separate commercial evaluation permission")
    data = plain(folder / "annotations.json")
    if digest(data) != item["sha256"]:
        raise ValueError("changed benchmark")
    return [
        dict(row, source=EVAL, split="evaluation")
        for row in _rows(folder, json.loads(data, object_pairs_hook=_fields), seen)
    ]


def mix(real: list[Row], synthetic: list[Row], epoch: int) -> list[Row]:
    """Complete 14 + 6 global batches, partitioned by rank into 7 + 3."""
    if not real or any(
        "condition" in r or r.get("source") != FLEET or r.get("split") != "train" for r in real
    ):
        raise ValueError("expected fleet rows")
    if any(r.get("source") != "CARLA-synthetic" or r.get("split") != "train" for r in synthetic):
        raise ValueError("training replay only")
    pools = [[r for r in synthetic if r["condition"] == effect] for effect in ("glare", "fog")]
    if not all(pools):
        raise ValueError("both synthetic conditions required")
    rng = random.Random(3410 + epoch)
    order = real.copy()
    rng.shuffle(order)
    rows = []
    for i in range(0, len(real), 14):
        for rank in range(2):
            shard = [order[(i + rank * 7 + j) % len(order)] for j in range(7)]
            shard.extend(rng.choice(pools[(j + rank) % 2]) for j in range(3))
            rng.shuffle(shard)
            rows.extend(shard)
    return rows
