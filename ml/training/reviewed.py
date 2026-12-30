"""Load reviewed one-object crops. External paths and self-declared approvals are forbidden."""

import json
import math
import re
from pathlib import Path
from typing import Any

import numpy as np

from datasets.commercial.provenance import Approval, validate_manifest
from datasets.pipelines.split_validator import validate_splits
from ml.training.synthetic import CLASSES, ROOT, SPLITS, Image, Row, digest, encode
from scripts.check_license_firewall import guard_training_source

REGISTRY = ROOT / "config/training_releases.json"
LOCAL = ROOT / "build/run10b/reviewed"


def plain(path: Path) -> bytes:
    if path.resolve() != path or path.stat().st_nlink != 1:
        raise ValueError("linked or redirected data")
    return path.read_bytes()


def checked(dataset: str, record: Row) -> None:
    guard_training_source(dataset)
    if dataset == "proprietary_fleet":
        if record.get("purpose") != "detector_training" or not all(
            record.get(k) is True
            for k in (
                "consent_active",
                "edge_redacted",
                "faces_verified",
                "plates_verified",
                "retention_current",
            )
        ):
            raise ValueError("DPDP evidence missing or withdrawn")
    elif dataset != "CARLA-synthetic" or record.get("synthetic_asset_rights") is not True:
        raise ValueError("unapproved synthetic source")


def load_release(name: str) -> tuple[list[Row], list[Image], dict[str, str], Row]:
    guard_training_source(name)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", name):
        raise ValueError("invalid release ID")
    grants: dict[str, Any] = json.loads(plain(REGISTRY))
    if name not in grants:
        raise ValueError("no reviewed registry entry")
    record: Row = grants[name]
    dataset = record["dataset"]
    checked(dataset, record)
    for k in ("reviewer", "rights_record", "training_run"):
        if not isinstance(record.get(k), str) or not record[k].strip():
            raise ValueError("review evidence missing")
    if record["training_run"] != "run10b":
        raise ValueError("wrong processing run")
    base = LOCAL / name
    content = plain(base / "labels.json")
    parent = {
        "dataset": dataset,
        "release": name,
        "sha256": record["source_sha256"],
        "edge_redacted": dataset == "proprietary_fleet",
    }
    grant = Approval(
        dataset,
        name,
        record["source_sha256"],
        "run10b",
        dataset == "proprietary_fleet",
        dataset == "CARLA-synthetic",
    )
    validate_manifest(
        {
            "sha256": record["dataset_sha256"],
            "training_lineage": "run10b",
            "dataset_lineage": parent,
        },
        content,
        {record["dataset_sha256"]: grant},
    )
    rows: list[Row] = json.loads(content)
    groups = {s: [r for r in rows if r["split"] == s] for s in SPLITS}
    validate_splits(groups)
    if len(groups["train"]) % 2:
        raise ValueError("training needs complete pairs")
    seen: set[str] = set()
    for row in rows:
        if (
            set(row)
            != {
                "route_id",
                "vehicle_id",
                "capture_session_id",
                "split",
                "class_id",
                "xyxy",
                "gap_m",
                "pixel_sha256",
            }
            or row["split"] not in SPLITS
        ):
            raise ValueError("unknown row fields or split")
        for key in ("route_id", "vehicle_id", "capture_session_id"):
            guard_training_source(row[key])
        sha = row["pixel_sha256"]
        if not re.fullmatch("[a-f0-9]{64}", sha) or sha in seen:
            raise ValueError("invalid or duplicate pixel digest")
        seen.add(sha)
        left, top, right, bottom = row["xyxy"]
        if not (
            0 <= left < right <= 1
            and 0 <= top < bottom <= 1
            and type(row["class_id"]) is int
            and row["class_id"] in range(len(CLASSES))
            and math.isfinite(row["gap_m"])
            and 0 < row["gap_m"] <= 150
        ):
            raise ValueError("invalid target")
    images = []
    for row in rows:
        sha = row["pixel_sha256"]
        pixels = plain(base / (sha + ".rgb"))
        if len(pixels) != 256 * 256 * 3 or digest(pixels) != sha:
            raise ValueError("bad crop")
        images.append(np.frombuffer(pixels, dtype=np.uint8).reshape(256, 256, 3))
    return rows, images, {s: digest(encode(groups[s])) for s in SPLITS}, record
