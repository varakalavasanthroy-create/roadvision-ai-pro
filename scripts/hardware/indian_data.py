"""Quarantined annotation review and separately pinned Run 10E releases."""

import argparse
import json
from collections import Counter, defaultdict
from collections.abc import Callable
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from datasets.commercial.public_detection import (
    SPLITS,
    _fields,
    _screen,
    active_review,
    bind_annotations,
    exclusions,
)
from datasets.commercial.road_annotations import box, proposals
from datasets.pipelines.split_validator import validate_splits
from ml.training.synthetic import CLASSES
from pod.dpdp_anonymizer import LoggingConsent, RegionDetector
from scripts.acquire_public_detection import pixel_hash
from scripts.hardware.ml_pipeline import preview

Row = dict[str, Any]
SCENE = "IndiaScene365-v2"
BENCH = "ThirdEye-dev"
PENDING = "CANDIDATE_PENDING_HUMAN_SIGNOFF"
MAPPING = {
    s: t
    for t, labels in zip(
        CLASSES,
        (
            ("car", "truck", "bus", "tractor", "vehicle", "lorry"),
            (
                "autorickshaw",
                "auto rickshaw",
                "rickshaw",
                "motorcycle",
                "scooter",
                "bicycle",
                "2w_3w",
            ),
            ("pedestrian", "person"),
            ("cow", "dog", "cattle", "animal_cattle_dog"),
            ("pothole",),
            ("speed breaker", "speed bump"),
        ),
        strict=True,
    )
    for s in labels
}


def mapped(label: str) -> str | None:
    return (
        MAPPING.get(" ".join(label.casefold().replace("-", " ").replace("_", " ").split()))
        if label not in CLASSES
        else label
    )


def review(provider: str, raw: bytes) -> Row:
    """Parse annotation bytes only. Never resolve a path supplied by the document."""
    if provider not in (SCENE, BENCH):
        raise ValueError("unknown provider")
    doc = json.loads(raw, object_pairs_hook=_fields)
    cats = {c["id"]: c["name"] for c in doc["categories"]}
    frames = {r["id"]: r for r in doc["images"]}
    if len(frames) != len(doc["images"]) or len(cats) != len(doc["categories"]) or not frames:
        raise ValueError("empty or duplicate IDs")
    counts: Counter[str] = Counter()
    unknown: Counter[str] = Counter()
    result = []
    seen = set()
    for a in doc["annotations"]:
        if a["id"] in seen:
            raise ValueError("duplicate annotation")
        seen.add(a["id"])
        r = frames[a["image_id"]]
        label = cats[a["category_id"]]
        ignored = bool(a.get("iscrowd") or a.get("ignore"))
        target = mapped(label)
        if not ignored:
            if target is None:
                unknown[label] += 1
            else:
                counts[target] += 1
        result.append(
            dict(
                image_id=r["id"],
                label=label,
                target=target,
                bbox=box(a["bbox"], r["width"], r["height"]),
                ignore=ignored,
            )
        )
    return dict(
        provider=provider,
        status=PENDING,
        annotation_sha256=sha256(raw).hexdigest(),
        frames=len(frames),
        proposals=result,
        counts=dict(counts),
        unmapped=dict(unknown),
        missing=sorted(set(CLASSES) - set(counts)),
        training=False,
        calibration=False,
        evaluation=False,
        requires_exhaustive_review=True,
    )


def scene_sidecar(frame: Row, raw: bytes, names: list[str], width: int, height: int) -> list[Row]:
    rows = proposals(frame, raw, names, width, height)
    return [dict(item, target=mapped(item["original"]), review=PENDING) for item in rows]


def grouped(partitions: dict[str, list[Row]]) -> None:
    validate_splits(partitions)
    groups: dict[str, str] = {}
    for split, images in partitions.items():
        for row in images:
            if not any(row.get(k) for k in ("scene_id", "video_id", "clip_id")):
                raise ValueError("missing scene or video group")
            for k in ("scene_id", "video_id", "clip_id"):
                if k not in row:
                    continue
                group = row[k]
                if (
                    not isinstance(group, str)
                    or not group.strip()
                    or groups.setdefault(group.strip().casefold(), split) != split
                ):
                    raise ValueError("invalid or leaking scene/video")


def local_redaction(
    pixels: np.ndarray[Any, np.dtype[np.uint8]],
    consent: LoggingConsent,
    clock: Callable[[], int],
    faces: RegionDetector,
    plates: RegionDetector,
) -> np.ndarray[Any, np.dtype[np.uint8]]:
    """Custodian RAM review. Both detectors see original pixels, never one another's masks."""
    from pod.dpdp_anonymizer import RedactionResult

    def both(frame: np.ndarray[Any, np.dtype[np.uint8]]) -> RedactionResult:
        a, b = faces(frame), plates(frame)
        if any(
            x.frame_reviewable is not True
            or x.confident is not True
            or any(region.kind != kind for region in x.regions)
            for x, kind in ((a, "face"), (b, "plate"))
        ):
            raise ValueError("uncertain face or plate review")
        return RedactionResult((*a.regions, *b.regions), True, True)

    try:
        result = preview(pixels, consent, clock(), both)
        if not consent.permits(clock()):
            result.fill(0)
            raise ValueError("expired consent")
        return result
    finally:
        pixels.fill(0)


def replay_review(registry: Path, pin: str, purpose: str, index_sha256: str) -> None:
    """An existing smoke approval alone cannot authorize mixed or calibration reuse."""
    raw = registry.read_bytes()
    if sha256(raw).hexdigest() != pin or purpose not in ("mixed_training", "int8_calibration"):
        raise ValueError("registry changed or invalid replay use")
    grants = json.loads(raw, object_pairs_hook=_fields)
    if len(grants) != 3:
        raise ValueError("missing replay grants")
    for g in grants.values():
        record = g.get("synthetic_replay", {})
        if (
            record.get("source") != "CARLA-synthetic"
            or record.get(purpose) != index_sha256
            or not str(record.get("rights_record") or "").strip()
        ):
            raise ValueError("missing authorization for exact replay inventory")


def reviewed(root: Path, registry: Path, pin: str, *, purpose: str) -> dict[str, list[Row]]:
    """Read a released, independently redacted package only after policy and digest checks."""
    if purpose not in ("mixed_training", "int8_calibration"):
        raise ValueError("unsupported use")
    grants = active_review(registry.read_bytes(), pin)
    for g in grants.values():
        if g.get(purpose) is not True or any(
            src.get("faces_verified") is not True or src.get("plates_verified") is not True
            for src in g["sources"].values()
        ):
            raise ValueError("missing processing or privacy review")
        if purpose == "mixed_training":
            weight_review(g.get("pretraining", {}))
    if root.is_symlink() or root.absolute() != root.resolve():
        raise ValueError("linked release")
    _screen(str(root), exclusions())
    paths = {s: root / s / "annotations.json" for s in SPLITS}
    if any(p.is_symlink() or p.parent.is_symlink() for p in paths.values()):
        raise ValueError("linked annotation")
    docs = bind_annotations(grants, {s: p.read_bytes() for s, p in paths.items()})
    grouped({s: d["images"] for s, d in docs.items()})
    output: dict[str, list[Row]] = {}
    seen: set[str] = set()
    for split, doc in docs.items():
        labels = {c["id"]: CLASSES.index(c["name"]) for c in doc["categories"]}
        objects: dict[int, list[Row]] = defaultdict(list)
        for a in doc["annotations"]:
            objects[a["image_id"]].append(a)
        output[split] = []
        for image in doc["images"]:
            path = root / split / image["file_name"]
            if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
                raise ValueError("linked or missing image")
            raw = path.read_bytes()
            if sha256(raw).hexdigest() != image["sha256"]:
                raise ValueError("image digest")
            pixels = pixel_hash(raw, image)
            if pixels in seen:
                raise ValueError("duplicate pixels")
            seen.add(pixels)
            targets = []
            for ann in objects[image["id"]]:
                x, y, w, h = ann["bbox"]
                targets.append([labels[ann["category_id"]], x, y, x + w, y + h])
            output[split].append(
                dict(
                    path=path,
                    sha=image["sha256"],
                    targets=targets,
                    split=split,
                    width=image["width"],
                    height=image["height"],
                )
            )
    return output


def weight_review(review: Row) -> None:
    from ml.training.roadvision_train_pipeline import pins

    pin = next(p for p in pins() if p["name"] == "PekingU/rtdetr_v2_r18vd")
    if (
        pin["scope"] != "COMMERCIAL_TRAINING"
        or pin["license"] != "Apache-2.0"
        or review.get("sha256") != pin["files"]["model.safetensors"]["sha256"]
        or review.get("revision") != pin["revision"]
        or not review.get("rights_record")
        or any(
            review.get(k) is not True
            for k in (
                "commercial_training",
                "upstream_reviewed",
                "model_distribution",
                "private_kaggle",
            )
        )
    ):
        raise ValueError(
            "pretraining remains LOCAL_EVALUATION_ONLY pending independent authorization"
        )


def example(row: Row) -> tuple[np.ndarray[Any, np.dtype[np.uint8]], list[list[float]]]:
    """640 letterbox and normalized class,xyxy with the exact image transform."""
    raw = Path(row["path"]).read_bytes()
    if sha256(raw).hexdigest() != row["sha"]:
        raise ValueError("changed pixels")
    if "condition" in row:
        image = Image.frombytes("RGB", (256, 256), raw)
        return np.array(image.resize((640, 640), Image.Resampling.BILINEAR)), row["targets"]
    with Image.open(BytesIO(raw)) as im:
        w, h = im.size
        if (w, h) != (row["width"], row["height"]):
            raise ValueError("image size mismatch")
        scale = 640 / max(w, h)
        nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
        x, y = (640 - nw) // 2, (640 - nh) // 2
        out = np.full((640, 640, 3), 114, np.uint8)
        out[y : y + nh, x : x + nw] = np.asarray(
            im.convert("RGB").resize((nw, nh), Image.Resampling.BILINEAR)
        )
    return out, [
        [
            c,
            (left * nw / w + x) / 640,
            (t * nh / h + y) / 640,
            (r * nw / w + x) / 640,
            (b * nh / h + y) / 640,
        ]
        for c, left, t, r, b in row["targets"]
    ]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("provider", choices=[SCENE, BENCH])
    p.add_argument("annotations", type=Path)
    a = p.parse_args()
    result = review(a.provider, a.annotations.read_bytes())
    del result["proposals"]
    print(json.dumps(result, indent=2))
