"""Offline edge custodian. Consent and redaction review precede prelabels. No upload."""

import argparse
import hashlib
import json
import re
import tempfile
from collections.abc import Iterator
from datetime import UTC, datetime
from importlib import import_module
from pathlib import Path
from time import time_ns

import numpy as np
from PIL import Image, ImageFilter

from datasets.commercial.fleet_privacy import validate_privacy
from datasets.commercial.public_detection import _fields, _screen, exclusions
from ml.training.r34_data import FLEET, _rows, fleet, grants
from ml.training.reviewed import plain
from ml.training.synthetic import CLASSES, SPLITS, Row, digest
from pod.bench import edge
from pod.dpdp_anonymizer import LoggingConsent, RedactionResult, Region
from scripts.hardware.indian_data import example, grouped, local_redaction

# Apache-2.0 transfer export, synthetic preflight only. Two road classes have no trained head.
PRELABEL = "9f0ed9f7ec3ccbcfa16b8202bc191a7e9b8d9a953b692ba10a86d63705ab57e9"
FIELDS = ("route_id", "vehicle_id", "capture_session_id", "scene_id")


def now() -> int:
    return time_ns() // 1000


def authority(file: Path, pin: str) -> Row:
    raw = plain(file)
    if digest(raw) != pin:
        raise ValueError("independent custodian pin required")
    plan: Row = json.loads(raw, object_pairs_hook=_fields)
    _screen(plan, exclusions())
    validate_privacy(plan)
    if (
        plan["dataset"] != FLEET
        or plan.get("prelabel_sha256") != PRELABEL
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}", plan["release"])
        or not all(
            plan.get(k) is True
            for k in (
                "consent_active",
                "lawful_indian_capture",
                "commercial_training",
                "private_kaggle",
                "ip011_reviewed",
                "offline_prelabels",
                "dpdp_review",
                "original_capture",
                "annotation_rights",
            )
        )
        or not all(
            str(plan.get(k) or "").strip() for k in ("reviewer", "rights_record", "deletion_record")
        )
        or datetime.fromisoformat(plan["expires_utc"]) <= datetime.now(UTC)
    ):
        raise ValueError("missing or expired independent edge review")
    groups: dict[str, list[Row]] = {s: [] for s in SPLITS}
    for v in plan["videos"]:
        if (
            not re.fullmatch(r"[a-f0-9]{64}", v["sha256"])
            or not re.fullmatch(r"[A-Za-z0-9_-]+[.]mp4", v["file"])
            or v["split"] not in groups
            or type(v["count"]) is not int
            or not 0 < v["count"]
            or type(v["stride"]) is not int
            or v["stride"] < 1
            or set(v["reviews"]) != {str(i) for i in range(0, v["count"], v["stride"])}
        ):
            raise ValueError("incomplete video review")
        groups[v["split"]].append(dict(v, video_id=v["sha256"]))
    grouped(groups)
    return plan


def frames(path: Path, v: Row) -> Iterator[tuple[int, edge.Rgb]]:
    if path.resolve() != path or path.stat().st_nlink != 1 or not path.is_file():
        raise ValueError("redirected video")
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != v["sha256"]:
            raise ValueError("unexpected recording")
    # Site-provisioned, independently reviewed offline decoder. No codec downloads.
    cv = import_module("cv2")
    capture = cv.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            raise ValueError("decoder unavailable")
        for i in range(v["count"]):
            ok, bgr = capture.read()
            if not ok:
                raise ValueError("truncated recording")
            try:
                if i % v["stride"] == 0:
                    yield i, cv.cvtColor(bgr, cv.COLOR_BGR2RGB)
            finally:
                bgr.fill(0)
        ok, extra = capture.read()
        if ok:
            extra.fill(0)
            raise ValueError("unreviewed trailing frames")
    finally:
        capture.release()


def sanitize(rgb: edge.Rgb, review: Row, consent: LoggingConsent) -> edge.Rgb:
    """Reviewed decoded-frame ROI sidecars. Opaque padding before edge blur."""
    try:
        if digest(rgb.tobytes()) != review["sha256"] or review.get("complete") is not True:
            raise ValueError("unreviewed pixels")

        def mask(kind: str) -> RedactionResult:
            boxes = review[kind]
            if not isinstance(boxes, list) or any(
                len(box) != 4 or any(type(n) is not int for n in box) for box in boxes
            ):
                raise ValueError("invalid face/plate review")
            return RedactionResult(tuple(Region(kind, tuple(b)) for b in boxes), True, True)

        faces, plates = mask("face"), mask("plate")
        safe = local_redaction(rgb, consent, now, lambda _: faces, lambda _: plates)
        try:
            im = Image.fromarray(safe)
            for box in (*faces.regions, *plates.regions):
                x, y, r, b = box.xyxy
                area = (max(0, x - 8), max(0, y - 8), min(im.width, r + 8), min(im.height, b + 8))
                im.paste(im.crop(area).filter(ImageFilter.GaussianBlur(4)), area)
            if not consent.permits(now()):
                raise ValueError("expired processing window")
            return np.array(im)
        finally:
            safe.fill(0)
    finally:
        rgb.fill(0)


def proposals(folder: Path, image: Row, engine: edge.Engine) -> list[Row]:
    px, _ = example(
        dict(
            path=folder / image["file_name"],
            sha=image["sha256"],
            width=image["width"],
            height=image["height"],
            targets=[],
        )
    )
    try:
        result = []
        w, h = image["width"], image["height"]
        nw, nh = (max(1, round(n * 640 / max(w, h))) for n in (w, h))
        for detection in edge.detect(px, edge.R34, engine):
            x, y, r, b = [
                min(float(n), max(0.0, (coord - (640 - size) // 2) * n / size))
                for coord, n, size in zip(
                    detection.xyxy, (w, h, w, h), (nw, nh, nw, nh), strict=True
                )
            ]
            if r > x and b > y:
                result.append(
                    dict(
                        image_id=image["id"],
                        category_id=CLASSES.index(detection.label) + 1,
                        bbox=[x, y, r - x, b - y],
                    )
                )
        return result
    finally:
        px.fill(0)


def stage(root: Path, out: Path, plan: Row, engine: edge.Engine) -> None:
    validate_privacy(plan)
    consent = LoggingConsent(
        True, "shadow-mode", int(datetime.fromisoformat(plan["expires_utc"]).timestamp() * 1e6)
    )
    for split in SPLITS:
        folder = out / split
        folder.mkdir(mode=0o700)
        images: list[Row] = []
        labels: list[Row] = []
        for v in plan["videos"]:
            if v["split"] != split:
                continue
            for i, raw in frames(root / v["file"], v):
                safe = sanitize(raw, v["reviews"][str(i)], consent)
                try:
                    name = f"f{len(images):08d}.png"
                    file = folder / name
                    Image.fromarray(safe).save(file)
                    im = dict(
                        id=len(images) + 1,
                        file_name=name,
                        width=safe.shape[1],
                        height=safe.shape[0],
                        sha256=digest(file.read_bytes()),
                        source_id=FLEET,
                        video_id=v["sha256"],
                        frame_index=i,
                        **{k: v[k] for k in FIELDS},
                    )
                    images.append(im)
                    for annotation in proposals(folder, im, engine):
                        labels.append(dict(annotation, id=len(labels) + 1))
                finally:
                    safe.fill(0)
        proposal = dict(
            images=images,
            annotations=labels,
            categories=[dict(id=i + 1, name=k) for i, k in enumerate(CLASSES)],
        )
        (folder / "proposals.json").write_text(json.dumps(proposal, allow_nan=False))
    if not consent.permits(now()):
        raise ValueError("expired grant")
    (out / "REVIEW_REQUIRED").write_text(
        "Custodian only. Correct all six classes and independently review redaction. No upload."
    )


def finalize(
    root: Path, out: Path, plan: Row, pin: str, registry: Path, registry_pin: str, replay_pin: str
) -> None:
    """Publish only an exact D4-authorized release. Never copy proposal files or raw metadata."""
    validate_privacy(plan)
    reviews = grants(out, registry, registry_pin, replay_pin)
    seen: set[str] = set()
    for split in SPLITS:
        folder = out / split
        folder.mkdir(mode=0o700)
        source = root / split
        raw = plain(source / "annotations.json")
        grant = reviews.get(digest(raw))
        if (
            not grant
            or grant["split"] != split
            or grant["source_sha256"] != pin
            or grant["release"] != plan["release"]
        ):
            raise ValueError("unapproved annotations or capture plan")
        doc = json.loads(raw, object_pairs_hook=_fields)
        # Keep the stage receipt on the edge only. Annotation corrections cannot
        # silently substitute pixels for the automatically redacted frames.
        receipt = json.loads(plain(source / "proposals.json"), object_pairs_hook=_fields)
        for im, staged in zip(doc["images"], receipt["images"], strict=True):
            if any(im[k] != staged[k] for k in ("sha256", "video_id", "frame_index", "file_name")):
                raise ValueError("redacted frame substitution")
        expected = [
            (v, i)
            for v in plan["videos"]
            if v["split"] == split
            for i in range(0, v["count"], v["stride"])
        ]
        if len(doc["images"]) != len(expected):
            raise ValueError("incomplete reviewed release")
        _rows(source, doc, seen)
        for im, (v, i) in zip(doc["images"], expected, strict=True):
            if (
                im["video_id"] != v["sha256"]
                or im["frame_index"] != i
                or any(im[k] != v[k] for k in FIELDS)
            ):
                raise ValueError("video substitution")
            name = im["file_name"]
            (folder / name).write_bytes(plain(source / name))
        (folder / "annotations.json").write_bytes(raw)
        manifest = dict(
            sha256=digest(raw),
            dataset_lineage=dict(
                dataset=FLEET, release=plan["release"], sha256=pin, edge_redacted=True
            ),
            training_lineage="roadvision-t4x2",
        )
        (folder / "manifest.json").write_text(json.dumps(manifest))
    validate_privacy(plan)
    fleet(out, registry, registry_pin, replay_pin, set())


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("operation", choices=("stage", "finalize"))
    for name in ("root", "out", "plan", "model", "registry"):
        p.add_argument("--" + name, type=Path, required=name in ("root", "out", "plan"))
    p.add_argument("--pin", required=True)
    p.add_argument("--registry-pin")
    p.add_argument("--replay-pin")
    a = p.parse_args()
    plan = authority(a.plan, a.pin)
    if (
        a.out.resolve() != a.out
        or a.out.exists()
        or a.root.resolve() != a.root
        or a.out.is_relative_to(a.root)
    ):
        p.error("separate absolute unlinked paths and fresh output required")
    with tempfile.TemporaryDirectory(dir=a.out.parent) as temp:
        pending = Path(temp) / "pending"
        pending.mkdir(mode=0o700)
        if a.operation == "stage":
            if not a.model:
                p.error("pinned model required")
            stage(a.root, pending, plan, edge.onnx(a.model, PRELABEL, edge.R34))
        else:
            if not (a.registry and a.registry_pin and a.replay_pin):
                p.error("independent fleet and replay reviews required")
            finalize(a.root, pending, plan, a.pin, a.registry, a.registry_pin, a.replay_pin)
        authority(a.plan, a.pin)
        pending.rename(a.out)


if __name__ == "__main__":
    main()
