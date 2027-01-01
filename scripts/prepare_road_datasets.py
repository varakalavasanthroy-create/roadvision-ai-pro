"""Custodian-only local preparation. No downloads, approval issuance or training."""

import argparse
import csv
import json
import re
import tempfile
from collections import Counter
from datetime import UTC, date, datetime
from hashlib import file_digest
from io import BytesIO, StringIO
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
from zipfile import ZipFile, ZipInfo

import yaml
from PIL import Image

from datasets.commercial import public_detection as gate
from datasets.commercial.public_detection import SPLITS, Row, _check, _fields, _screen, _text
from datasets.commercial.road_annotations import (
    EVIDENCE,
    ORIGINS,
    RAD,
    TARGETS,
    box,
    evidence,
    proposals,
    validate_source_pair,
)
from datasets.pipelines.split_validator import validate_splits
from ml.training.synthetic import CLASSES, digest, encode
from pod.perception_interfaces import SURFACE
from protocol.hazard_packet import Kind, surface_kind
from scripts.acquire_public_detection import pixel_hash
from scripts.check_license_firewall import public_registry_pins


def validate_surface_labels(counts: dict[str, int]) -> dict[str, tuple[Kind, int]]:
    """Audit a label inventory only. Does not authorize a source or produce training rows.

    D20 is an advisory outside the six-class detector head. Never convert it
    to a pothole, a negative example, or an extra training class.
    """
    if not counts or set(counts) - {"D20", "D40"}:
        raise ValueError("expected only D20 and D40 surface counts")
    if any(type(n) is not int or n < 0 for n in counts.values()):
        raise ValueError("invalid surface count")
    return {SURFACE[key]: (surface_kind(key), count) for key, count in counts.items()}


def validate_surface_annotation(code: str, xywh: object, width: int, height: int) -> Row:
    """Validate an isolated zero-origin pixel proposal, with no image access.

    Deliberately omit trainable category IDs. Dataset ingestion still needs
    the existing source, rights, review and six-class coverage checks.
    """
    if any(type(n) is not int or not 1 <= n <= 16384 for n in (width, height)):
        raise ValueError("invalid image dimensions")
    (label,) = validate_surface_labels({code: 1})
    return {
        "label": label,
        "bbox": box(xywh, width, height),
        "glyph_id": int(surface_kind(label)),
        "advisory_only": code == "D20",
        "included_in_corpus": False,
    }


GROUPS = ("route_id", "vehicle_id", "capture_session_id")
AUTH_FLAGS = tuple(k for k in gate.FLAGS if k != "all_six_exhaustively_checked") + (
    "relabeling_permitted",
)
FORMATS = {
    "yolo": ".txt",
    "voc_1based_inclusive": ".xml",
    "voc_0based_exclusive": ".xml",
    "createml": ".json",
}
LOCAL_SCOPE = "roadvision-t4x2-local-preparation"
PENDING = "PUBLIC_RELEASE_PENDING"


def template() -> Row:
    sources = {}
    for sid, url in ORIGINS.items():
        sources[sid] = {
            **dict.fromkeys(EVIDENCE + gate.URLS, ""),
            **dict.fromkeys(AUTH_FLAGS, False),
            "country": "IN",
            "release": sid,
            "source_url": url,
            "source_sha256": "",
            "image_license": "",
            "annotation_license": "",
            "yolo_names": [],
        }
    return dict(
        scope=LOCAL_SCOPE,
        reviewer="",
        rights_record="",
        valid_until="",
        sources=sources,
        index={"sha256": ""},
    )


def read_checked(p: Path, pin: str) -> bytes:
    _check(re.fullmatch("[0-9a-f]{64}", pin), "require independently supplied SHA-256")
    _check(p.absolute() == p.resolve() and p.is_file() and p.stat().st_nlink == 1, "unsafe file")
    raw = p.read_bytes()
    _check(digest(raw) == pin, "changed file or wrong digest")
    return raw


def _reference(ref: Row) -> PurePosixPath:
    name = _text(ref, "path")
    p = PurePosixPath(name)
    _check(
        p.as_posix() == name
        and not p.is_absolute()
        and ".." not in p.parts
        and not any(x in name for x in ("\\", ":", "\x00")),
        "unsafe relative path",
    )
    return p


def _opaque(row: Row, key: str) -> str:
    v = _text(row, key)
    _check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", v), f"invalid {key}")
    return v


def _validate_frames(frames: list[Row]) -> None:
    _check({r["source_id"] for r in frames} == set(ORIGINS), "both approved sources required")
    split_rows: dict[str, list[Row]] = {s: [] for s in SPLITS}
    ids = set()
    seen: dict[tuple[str, str], str] = {}
    for r in frames:
        fid = _opaque(r, "id").casefold()
        _check(fid not in ids, "duplicate frame ID")
        ids.add(fid)
        s = r["split"]
        _check(s in SPLITS, "require explicit reviewed partition")
        split_rows[s].append(r)
        for k in GROUPS:
            _opaque(r, k)
        rec = _opaque(r, "recording_id").casefold()
        _check(seen.setdefault(("recording", rec), s) == s, "recording leakage")
        for key in ("image", "annotation"):
            if r[key] is not None:
                _check(
                    re.fullmatch("[a-f0-9]{64}", _text(r[key], "sha256")), "missing file binding"
                )
        img = _reference(r["image"])
        _check(img.suffix.lower() in (".jpeg", ".jpg", ".png"), "expected a photo")
        fmt = r["format"]
        if fmt == "unlabeled":
            _check(r.get("annotation") is None, "remove unbound annotation")
        else:
            ann = _reference(r["annotation"])
            _check(
                fmt in FORMATS and ann.suffix.lower() == FORMATS[fmt] and ann.stem == img.stem,
                "annotation format or stem mismatch",
            )
        if r["source_id"] == RAD:
            _check(fmt in ("yolo", "unlabeled"), "RADROAD expects YOLO")
            # The export suffix changes across augmentations. Do not trust vendor splits.
            prefix, sep, _ = img.stem.casefold().partition("_mp4-")
            if sep:
                _check(seen.setdefault(("rad-video", prefix), s) == s, "RADROAD video leakage")
    validate_splits(split_rows)


def _authorization(path: Path, pin: str) -> Row:
    """Authenticate the custodian's file list before opening any referenced payload."""
    raw = read_checked(path, pin)
    data: Row = json.loads(raw, object_pairs_hook=_fields)
    _screen(data, gate.exclusions())
    _check(data["scope"] == LOCAL_SCOPE, "wrong scope")
    for k in ("reviewer", "rights_record"):
        evidence(data, k)
    _check(date.fromisoformat(data["valid_until"]) >= datetime.now(UTC).date(), "expired intake")
    policy = yaml.safe_load(gate.POLICY.read_bytes())
    public_registry_pins(policy)
    terms = policy["public_detection"]["licenses"]
    validate_source_pair(data["sources"])
    for src in data["sources"].values():
        for layer in ("image", "annotation"):
            link = urlsplit(_text(src, layer + "_license_url"))
            _check(
                src[layer + "_license"] in terms
                and link.scheme == "https"
                and link.hostname
                and link.username is None
                and not link.query
                and not link.fragment,
                "unsupported terms",
            )
        _check(all(src.get(k) is True for k in AUTH_FLAGS), "missing preparation rights")
        _check(isinstance(src["yolo_names"], list), "expected ordered class names")
    return data


COLUMNS = (
    "id",
    "source_id",
    "split",
    *GROUPS,
    "recording_id",
    "image",
    "image_sha256",
    "annotation",
    "annotation_sha256",
    "format",
)


def _inventory(root: Path, data: Row, csv_path: Path) -> list[Row]:
    raw = read_checked(csv_path, data["index"]["sha256"]).decode("utf-8-sig")
    rows = csv.DictReader(StringIO(raw, newline=""), strict=True)
    _check(rows.fieldnames == list(COLUMNS), "unexpected CSV header")
    frames: list[Row] = []
    for row in rows:
        _check(None not in row and None not in row.values(), "invalid CSV row")
        frame: Row = dict(row)
        for field in ("image", "annotation"):
            name = row[field]
            sha = frame.pop(field + "_sha256")
            _check(bool(name) == bool(sha), "path and file digest must be supplied together")
            frame[field] = {"path": name, "sha256": sha} if name else None
        _check(
            frame["image"] is not None
            and (frame["format"] == "unlabeled" or frame["annotation"] is not None),
            "missing path",
        )
        frames.append(frame)
    _screen(frames, gate.exclusions())
    _validate_frames(frames)
    # Only open enumerated files after checking both the authorization and the whole CSV.
    for frame in frames:
        for field in ("image", "annotation"):
            ref = frame[field]
            if ref is not None:
                f = root / _reference(ref)
                _check(
                    f.absolute() == f.resolve() and f.is_file() and f.stat().st_nlink == 1,
                    "unsafe payload",
                )
                with f.open("rb") as stream:
                    _check(
                        file_digest(stream, "sha256").hexdigest() == ref["sha256"],
                        f"{field} changed since inventory review",
                    )
    return frames


def index(root: Path, rights: Path, pin: str, csv_path: Path, out: Path) -> None:
    data = _authorization(rights, pin)
    _check("frames" not in data, "expected rights and CSV binding only")
    _check(root.absolute() == root.resolve() and root.is_dir(), "invalid local root")
    _check(not out.exists() and not out.is_symlink(), "fresh output required")
    _screen(str(root.absolute()), gate.exclusions())
    data["frames"] = _inventory(root, data, csv_path)
    with out.open("xb") as f:
        f.write(encode(data))


def intake(path: Path, pin: str) -> Row:
    data = _authorization(path, pin)
    _validate_frames(data["frames"])
    return data


def _payload(root: Path, ref: Row) -> bytes:
    return read_checked(root / _reference(ref), ref["sha256"])


def _objects(item: Row, decisions: Row, width: int, height: int) -> list[Row]:
    _check(decisions.get("all_six_checked") is True, "review every image")
    boxes = decisions["objects"]
    _check(isinstance(boxes, list) and len(boxes) >= len(item["objects"]), "missing original boxes")
    out = []
    for i, b in enumerate(boxes):
        original = item["objects"][i]["original"] if i < len(item["objects"]) else "ADDED"
        _check(b["original"] == original, "keep proposal order and original labels")
        target = _text(b, "target")
        if target == "exclude":
            evidence(b, "reason")
            continue
        _check(target in TARGETS, "unresolved class or species")
        out.append(
            dict(
                category_id=CLASSES.index(TARGETS[target]) + 1,
                bbox=box(b["bbox"], width, height),
                detail=target,
            )
        )
    if not out:
        evidence(decisions, "negative_reason")
    return out


def _write(z: ZipFile, name: str, raw: bytes) -> None:
    entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    entry.create_system = 3
    entry.external_attr = 0o600 << 16
    z.writestr(entry, raw)


def _frame(root: Path, r: Row, source: Row, seen: set[str]) -> tuple[Row, bytes]:
    raw = _payload(root, r["image"])
    suffix = _reference(r["image"]).suffix.lower()
    with Image.open(BytesIO(raw), formats=["JPEG", "PNG"]) as im:
        w, h = im.size
        _check(0 < w <= 16384 and 0 < h <= 16384, "unsupported dimensions")
    key = pixel_hash(raw, dict(file_name="frame" + suffix, width=w, height=h))
    _check(key not in seen, "duplicate decoded frame")
    seen.add(key)
    labels = b"" if r["format"] == "unlabeled" else _payload(root, r["annotation"])
    items = proposals(r, labels, source["yolo_names"], w, h)
    return dict(
        image=r["image"]["path"],
        width=w,
        height=h,
        objects=items,
        all_six_checked=False,
        negative_reason="",
    ), raw


def _worksheet(root: Path, data: Row, pin: str) -> Row:
    seen: set[str] = set()
    frames = {}
    for r in data["frames"]:
        frames[r["id"]] = _frame(root, r, data["sources"][r["source_id"]], seen)[0]
    return dict(sha256=pin, reviewer="", frames=frames)


def _pack(root: Path, data: Row, sheet: Row, dest: Path, review_pin: str) -> None:
    seen: set[str] = set()
    counts: Row = {}
    summary: Row = {}
    categories = [dict(id=i, name=n) for i, n in enumerate(CLASSES, 1)]
    # Keep recording groups verifiable across splits without exporting local recording IDs.
    recordings = sorted({r["recording_id"].casefold() for r in data["frames"]})
    group_id = {name: i for i, name in enumerate(recordings, 1)}
    archive = dest / "candidate.zip"
    with ZipFile(archive, "x") as z:
        for s in SPLITS:
            rows = sorted((r for r in data["frames"] if r["split"] == s), key=lambda r: r["id"])
            source_ids = sorted({r["source_id"] for r in rows})
            info = {sid: data["sources"][sid]["source_sha256"] for sid in source_ids}
            images: list[Row] = []
            annotations: list[Row] = []
            details: Counter[str] = Counter()
            for i, r in enumerate(rows, 1):
                item, raw = _frame(root, r, data["sources"][r["source_id"]], seen)
                decision = sheet["frames"][r["id"]]
                _check(
                    all(decision[k] == item[k] for k in ("image", "width", "height")),
                    "worksheet mismatch",
                )
                suffix = _reference(r["image"]).suffix.lower()
                name = f"frame_{i:07d}{suffix}"
                images.append(
                    dict(
                        id=i,
                        file_name=name,
                        width=item["width"],
                        height=item["height"],
                        source_id=r["source_id"],
                        recording_group=group_id[r["recording_id"].casefold()],
                        sha256=r["image"]["sha256"],
                        **{k: r[k] for k in GROUPS},
                    )
                )
                for obj in _objects(item, decision, item["width"], item["height"]):
                    details[obj.pop("detail")] += 1
                    area = obj["bbox"][2] * obj["bbox"][3]
                    annotations.append(
                        dict(id=len(annotations) + 1, image_id=i, iscrowd=0, area=area, **obj)
                    )
                _write(z, f"{s}/{name}", raw)
            doc = dict(
                categories=categories,
                images=images,
                annotations=annotations,
                info=dict(origins=[dict(source_id=k, source_sha256=v) for k, v in info.items()]),
            )
            gate._validate_coco(doc)
            _screen(doc, gate.exclusions())
            ann = encode(doc)
            _write(z, f"{s}/annotations.json", ann)
            counts[s] = dict(
                images=len(images),
                objects=dict(details),
                sources=dict(Counter(r["source_id"] for r in rows)),
            )
            summary[s] = dict(sha256=digest(ann), sources=source_ids)
    with archive.open("rb") as stream:
        checksum = file_digest(stream, "sha256").hexdigest()
    receipt = dict(
        status=PENDING,
        package_sha256=checksum,
        package_bytes=archive.stat().st_size,
        intake_sha256=sheet["sha256"],
        worksheet_sha256=review_pin,
        annotations=summary,
        counts=counts,
        classes=CLASSES,
    )
    # Hashes are populated. Only an independent reviewer may complete these grants.
    blank = {}
    for split, entry in summary.items():
        sources = {}
        for name in entry["sources"]:
            src = data["sources"][name]
            sources[name] = {
                **{k: v for k, v in src.items() if k not in AUTH_FLAGS and k != "yolo_names"},
                **dict.fromkeys(gate.FLAGS + ("relabeling_permitted",), False),
            }
        blank[entry["sha256"]] = dict(
            dataset="verified_public",
            training_run="roadvision-t4x2",
            split=split,
            reviewer="",
            rights_record="",
            policy_record="",
            valid_until="",
            kaggle_processing_permitted=False,
            package_url="",
            package_sha256=checksum,
            package_bytes=receipt["package_bytes"],
            sources=sources,
        )
    (dest / "registry.UNAPPROVED.json").write_text(
        json.dumps(blank, indent=2, sort_keys=True) + "\n"
    )
    (dest / "review_receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")


def prepare(
    root: Path,
    manifest: Path,
    pin: str,
    out: Path,
    review: Path | None = None,
    review_pin: str = "",
) -> None:
    """Create a local worksheet, or an unapproved candidate for independent review."""
    _check(not out.exists() and not out.is_symlink(), "fresh output required")
    data = intake(manifest, pin)
    _screen(str(root.absolute()), gate.exclusions())
    _check(root.absolute() == root.resolve() and root.is_dir(), "invalid local root")
    if review is None:
        worksheet = _worksheet(root, data, pin)
        with out.open("x", encoding="utf-8") as handle:
            json.dump(worksheet, handle, indent=2, allow_nan=False)
        return
    sheet = json.loads(read_checked(review, review_pin), object_pairs_hook=_fields)
    _screen(sheet, gate.exclusions())
    evidence(sheet, "reviewer")
    _check(
        sheet["sha256"] == pin and set(sheet["frames"]) == {r["id"] for r in data["frames"]},
        "worksheet does not match intake",
    )
    with tempfile.TemporaryDirectory(dir=out.parent) as folder:
        stage = Path(folder) / "stage"
        stage.mkdir(mode=0o700)
        _pack(root, data, sheet, stage, review_pin)
        stage.rename(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("template").add_argument("output", type=Path)
    action = actions.add_parser("index")
    action.add_argument("root", type=Path)
    action.add_argument("rights", type=Path)
    action.add_argument("pin")
    action.add_argument("csv", type=Path)
    action.add_argument("output", type=Path)
    for stage in ("worksheet", "pack"):
        command = actions.add_parser(stage)
        command.add_argument("root", type=Path)
        command.add_argument("manifest", type=Path)
        command.add_argument("pin")
        command.add_argument("output", type=Path)
        if stage == "pack":
            command.add_argument("review", type=Path)
            command.add_argument("review_pin")
    args = parser.parse_args()
    if args.action == "template":
        args.output.mkdir(mode=0o700)
        (args.output / "rights.json").write_text(json.dumps(template(), indent=2) + "\n")
        (args.output / "frames.csv").write_text(",".join(COLUMNS) + "\n")
    elif args.action == "index":
        index(args.root, args.rights, args.pin, args.csv, args.output)
    else:
        prepare(
            args.root,
            args.manifest,
            args.pin,
            args.output,
            getattr(args, "review", None),
            getattr(args, "review_pin", ""),
        )
    print(PENDING, "No training permission issued.")


if __name__ == "__main__":
    main()
