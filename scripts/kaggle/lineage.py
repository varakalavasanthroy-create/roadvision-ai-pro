"""Validate three separately approved COCO artifacts before loading pixels."""

import json
import math
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from datasets.commercial.provenance import Approval, validate_manifest
from datasets.pipelines.ontology import load_ontology
from datasets.pipelines.split_validator import validate_splits
from scripts.check_license_firewall import DATASETS, PATTERNS

ROOT = Path(__file__).resolve().parents[2]
AUDIT = json.loads((ROOT / "DATA_PROVENANCE_MANIFEST_LANE_DEPTH.json").read_text())
DENIED = {
    row["name"].casefold()
    for row in AUDIT["sources"]
    if row["disposition"] in ("QUARANTINE", "EVALUATION_ONLY")
} | {"pandar128", "potholeai"}
SPLITS = ("train", "calibration", "evaluation")


def screen(text: str) -> None:
    if any(p.search(text) for p in PATTERNS.values()) or any(
        name in text.casefold() for name in DENIED
    ):
        raise ValueError("blocked training or calibration source")


def source(value: str) -> str:
    if value not in DATASETS:
        raise ValueError("D4 only")
    return "proprietary_fleet" if value == "proprietary consented Indian dataset" else value


@dataclass
class Frame:
    path: Path
    digest: str
    width: int
    height: int
    classes: list[int]
    boxes: list[list[float]]


@dataclass
class Split:
    origin: str
    artifact: str
    frames: list[Frame]


def regular(folder: Path, name: str) -> Path:
    p = folder / name
    if not name or Path(name).name != name or p.is_symlink() or not p.is_file():
        raise ValueError("expected a flat directory of regular files")
    return p


def verify(root: Path, registry: Path) -> dict[str, Split]:
    if registry.resolve().is_relative_to(root.resolve()):
        raise ValueError("review registry must be independent")
    screen(str(root.resolve()))
    reviews = json.loads(registry.read_text())
    labels = list(load_ontology())
    groups = {}
    seen = set()
    result = {}
    for key in SPLITS:
        folder = root / key
        if folder.is_symlink():
            raise ValueError("linked split")
        raw = regular(folder, "annotations.json").read_bytes()
        digest = sha256(raw).hexdigest()
        manifest = json.loads(regular(folder, "manifest.json").read_bytes())
        review = reviews.get(digest)
        if not review:
            raise ValueError("missing review")
        coco = json.loads(raw)
        screen(json.dumps([manifest, review, coco], ensure_ascii=False))
        origin = manifest["dataset_lineage"]["dataset"]
        manifest["dataset_lineage"]["dataset"] = source(origin)
        review = dict(review)
        review["dataset"] = source(review["dataset"])
        approval = Approval(**review)
        if type(approval.edge_redacted) is not bool:
            raise ValueError("redaction status required")
        validate_manifest(manifest, raw, {digest: approval})
        categories = {c["id"]: labels.index(c["name"]) for c in coco["categories"]}
        if len(coco["categories"]) != len(labels) or sorted(categories.values()) != list(
            range(len(labels))
        ):
            raise ValueError("IN-1 required")
        groups[key] = coco["images"]
        frames: dict[int, Frame] = {}
        for row in groups[key]:
            path = regular(folder, row["file_name"])
            if path.suffix.lower() not in (".jpg", ".jpeg", ".png"):
                raise ValueError("unsupported image")
            actual = sha256(path.read_bytes()).hexdigest()
            if actual != row["sha256"] or actual in seen or row["id"] in frames:
                raise ValueError("changed or repeated image")
            seen.add(actual)
            if any(type(row[k]) is not int or row[k] <= 0 for k in ("width", "height")):
                raise ValueError("bad dimensions")
            frames[row["id"]] = Frame(path, actual, row["width"], row["height"], [], [])
        for ann in coco["annotations"]:
            f = frames[ann["image_id"]]
            x, y, w, h = ann["bbox"]
            if (
                not all(math.isfinite(n) for n in (x, y, w, h))
                or min(x, y) < 0
                or min(w, h) <= 0
                or x + w > f.width
                or y + h > f.height
                or ann.get("iscrowd", 0)
            ):
                raise ValueError("expected valid individual COCO boxes")
            f.classes.append(categories[ann["category_id"]])
            f.boxes.append(
                [(x + w / 2) / f.width, (y + h / 2) / f.height, w / f.width, h / f.height]
            )
        if key == "train" and not any(f.boxes for f in frames.values()):
            raise ValueError("missing train annotations")
        result[key] = Split(origin, digest, list(frames.values()))
    validate_splits(groups)
    return result
