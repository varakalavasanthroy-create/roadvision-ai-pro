"""D4 public release boundary for the six-class experiment only."""

import json
import math
import re
import subprocess
import tempfile
import unicodedata
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

import yaml

from datasets.pipelines.split_validator import validate_splits
from ml.training.synthetic import CLASSES
from scripts.check_license_firewall import PATTERNS, guard_training_source, public_registry_pins

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / "config/approved_commercial_stack.yaml"
SPLITS = ("train", "calibration", "evaluation")
FLAGS = (
    "image_rights",
    "annotation_rights",
    "commercial_training",
    "model_distribution",
    "privacy_review",
    "redaction_verified",
    "original_capture_verified",
    "all_six_exhaustively_checked",
    "ip011_reviewed",
    "kaggle_processing_permitted",
)
RECORDS = (
    "release",
    "attribution_record",
    "privacy_record",
    "label_lineage",
    "origin_record",
    "grouping_record",
)
URLS = ("source_url", "image_license_url", "annotation_license_url")
Row = dict[str, Any]


def _check(condition: object, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def _compact(text: str) -> str:
    for _ in range(4):
        text = unquote(text)
    return re.sub("[^a-z0-9]", "", unicodedata.normalize("NFKC", text).casefold())


def exclusions() -> set[str]:
    audit = json.loads((ROOT / "DATA_PROVENANCE_MANIFEST_LANE_DEPTH.json").read_bytes())
    names = {
        r["name"] for r in audit["sources"] if r["disposition"] in ("EVALUATION_ONLY", "QUARANTINE")
    }
    names.update(
        {
            "pandar128",
            "potholeai",
            "thirdeyelabs/indian-road-dataset",
            "addu1209/indian-road-dataset",
            "thirdeyelabs/indian-road-benchmark",
            "indian-road-obstacle-detection-dataset",
            "varadpisale/pothole-detection-dataset-annotated",
            "KHALEEL-FUTURE/Indian-road-perception",
            "ananya12k/DashIndo3D",
            "bsridevi/modes-dataset-of-stray-animals",
        }
    )
    return {_compact(name) for name in names}


def _screen(value: object, blocked: set[str]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            _screen(key, blocked)
            # A digest may contain an incidental deny token. Only exact typed
            # digest fields qualify. Still scan all source names and URLs.
            if (
                key in {"sha256", "package_sha256", "source_sha256"}
                and isinstance(item, str)
                and re.fullmatch("[a-f0-9]{64}", item)
            ):
                continue
            _screen(item, blocked)
    elif isinstance(value, list):
        for item in value:
            _screen(item, blocked)
    elif isinstance(value, (int, float)) and PATTERNS["IP-011"].search(str(value)):
        raise ValueError("IP-011 excluded numeric archive identifier")
    elif isinstance(value, str) and value.strip():
        guard_training_source(value)
        token = _compact(value)
        _check(not any(name in token for name in blocked), "excluded lineage")


def _fields(items: list[tuple[str, Any]]) -> Row:
    row = dict(items)
    _check(len(row) == len(items), "ambiguous JSON keys")
    return row


def _text(row: Row, key: str) -> str:
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"missing {key}")
    return value


def _source(src: Row, licenses: list[str]) -> None:
    _check(
        src.get("country") == "IN"
        and src.get("image_license") in licenses
        and src.get("annotation_license") in licenses,
        "origin or terms",
    )
    _check(all(src.get(k) is True for k in FLAGS), "incomplete rights review")
    for key in RECORDS:
        _text(src, key)
    for key in URLS:
        url = urlsplit(_text(src, key))
        _check(
            url.scheme == "https"
            and url.hostname
            and url.username is None
            and not url.query
            and not url.fragment,
            "expected stable public evidence URL",
        )
    _check(re.fullmatch("[a-f0-9]{64}", _text(src, "source_sha256")), "source hash")


def reviewed_sources(raw: bytes, pin: str) -> Row:
    """Never take the allowlist from notebook configuration or a dataset mount."""
    policy = yaml.safe_load(POLICY.read_bytes())
    _check(
        sha256(raw).hexdigest() == pin and pin in public_registry_pins(policy),
        "public registry not approved or changed",
    )
    grants: Row = json.loads(raw, object_pairs_hook=_fields)
    _check(isinstance(grants, dict) and len(grants) == 3, "three annotation hashes required")
    _screen(list(grants.values()), exclusions())  # keys validated as digests below
    splits = set()
    sources: Row = {}
    for digest, grant in grants.items():
        _check(
            re.fullmatch("[a-f0-9]{64}", digest)
            and isinstance(grant, dict)
            and grant.get("dataset") == "verified_public"
            and grant.get("training_run") == "roadvision-t4x2"
            and grant.get("kaggle_processing_permitted") is True,
            "invalid grant",
        )
        for key in ("reviewer", "rights_record", "policy_record"):
            _text(grant, key)
        _check(
            datetime.strptime(_text(grant, "valid_until"), "%Y-%m-%d").date()
            >= datetime.now(UTC).date(),
            "expired review",
        )
        url = urlsplit(_text(grant, "package_url"))
        _check(
            url.scheme == "https"
            and url.hostname
            and url.username is None
            and not url.query
            and not url.fragment,
            "expected direct HTTPS release",
        )
        _check(
            re.fullmatch("[a-f0-9]{64}", _text(grant, "package_sha256"))
            and type(grant.get("package_bytes")) is int
            and grant["package_bytes"] > 0,
            "missing package binding",
        )
        splits.add(_text(grant, "split"))
        entries = grant.get("sources")
        _check(isinstance(entries, dict) and entries, "no sources")
        for name, src in entries.items():
            _check(
                re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.-]{0,95}", name) and isinstance(src, dict),
                "invalid source",
            )
            _source(src, policy["public_detection"]["licenses"])
            _check(sources.setdefault(name, src) == src, "conflicting source records")
    _check(splits == set(SPLITS), "wrong review partitions")
    packages = {
        (g["package_url"], g["package_sha256"], g["package_bytes"]) for g in grants.values()
    }
    _check(len(packages) == 1, "conflicting release packages")
    return grants


def _current_policy() -> bytes:
    """Read only policy data from a freshly resolved main, never execute remote code."""
    with tempfile.TemporaryDirectory() as tmp:
        git = ["git", "-C", tmp]
        subprocess.run([*git, "init", "--quiet", "--bare"], check=True)
        subprocess.run(
            [
                *git,
                "remote",
                "add",
                "origin",
                "https://github.com/varakalavasanthroy-create/roadvision-ai-pro.git",
            ],
            check=True,
        )
        subprocess.run(
            [
                *git,
                "fetch",
                "--quiet",
                "--no-tags",
                "--depth=1",
                "--filter=blob:none",
                "origin",
                "refs/heads/main",
            ],
            check=True,
            timeout=90,
        )
        return subprocess.check_output(
            [*git, "show", "FETCH_HEAD:config/approved_commercial_stack.yaml"], timeout=60
        )


def original_review(raw: bytes, pin: str) -> Row:
    """The legacy notebook mode must not accept self-issued public replacements."""
    _check(sha256(raw).hexdigest() == pin, "changed fleet/CARLA registry")
    for read in (POLICY.read_bytes, _current_policy):
        policy = yaml.safe_load(read())
        public_registry_pins(policy)
        _check(pin in policy["fleet_carla_t4x2_registry_sha256"], "unapproved fleet/CARLA registry")
    grants: Row = json.loads(raw, object_pairs_hook=_fields)
    _check(
        len(grants) == 3 and all(re.fullmatch("[a-f0-9]{64}", k) for k in grants),
        "expected three approved annotation hashes",
    )
    _screen(list(grants.values()), exclusions())
    return grants


def active_review(raw: bytes, pin: str) -> Row:
    """Reject expired or withdrawn approvals before acquisition and training."""
    grants = reviewed_sources(raw, pin)
    _check(
        pin in public_registry_pins(yaml.safe_load(_current_policy())),
        "registry withdrawn or absent from current main",
    )
    return grants


def _validate_coco(doc: Row) -> None:
    """Count only actual, distinct, in-bounds targets towards coverage."""
    cats = {row["id"]: row["name"] for row in doc["categories"]}
    _check(
        len(cats) == len(doc["categories"]) == len(CLASSES)
        and all(type(i) is int for i in cats)
        and set(cats.values()) == set(CLASSES),
        "incorrect detector vocabulary",
    )
    images: dict[int, Row] = {}
    names: set[str] = set()
    for image in doc["images"]:
        name = _text(image, "file_name")
        _check(
            re.fullmatch(r"[A-Za-z0-9_.-]+\.(?:jpe?g|png)", name, re.I | re.ASCII)
            and name.casefold() not in names,
            "unsafe or duplicate image name",
        )
        names.add(name.casefold())
        i = image["id"]
        _check(type(i) is int and i not in images, "invalid image ID")
        _check(
            all(type(image[k]) is int and 0 < image[k] <= 16384 for k in ("width", "height")),
            "invalid image dimensions",
        )
        images[i] = image
    ids: set[int] = set()
    targets: set[tuple[int | float, ...]] = set()
    covered: set[int] = set()
    for ann in doc["annotations"]:
        a, i, c = ann["id"], ann["image_id"], ann["category_id"]
        _check(
            all(type(n) is int for n in (a, i, c))
            and a not in ids
            and i in images
            and c in cats
            and ann.get("iscrowd", 0) == 0
            and ann.get("ignore", 0) == 0,
            "invalid COCO reference or excluded annotation",
        )
        ids.add(a)
        box = ann["bbox"]
        _check(
            isinstance(box, list)
            and len(box) == 4
            and all(type(z) in (float, int) and 0 <= z <= 16384 and math.isfinite(z) for z in box),
            "invalid COCO box",
        )
        x, y, w, h = box
        _check(
            w > 0 and h > 0 and x + w <= images[i]["width"] and y + h <= images[i]["height"],
            "out-of-bounds COCO box",
        )
        target = (i, c, x, y, w, h)
        _check(target not in targets, "duplicate target")
        targets.add(target)
        covered.add(c)
    _check(covered == set(cats), "missing class coverage")


def bind_annotations(grants: Row, files: dict[str, bytes]) -> dict[str, Row]:
    """Check exact annotation bytes and all contributing sources before image reads."""
    _check(set(files) == set(SPLITS), "missing partition")
    blocked = exclusions()
    result = {}
    for split, raw in files.items():
        grant = grants.get(sha256(raw).hexdigest())
        if not grant or grant["split"] != split:
            raise ValueError("unreviewed or swapped annotations")
        doc = json.loads(raw, object_pairs_hook=_fields)
        _screen(doc, blocked)
        _check(
            {_text(r, "source_id") for r in doc["images"]} == set(grant["sources"]),
            "unbound image source",
        )
        for row in doc["images"]:
            _check(re.fullmatch("[a-f0-9]{64}", _text(row, "sha256")), "image hash")
        result[split] = doc
    validate_splits({s: d["images"] for s, d in result.items()})
    for doc in result.values():
        _validate_coco(doc)
    return result
