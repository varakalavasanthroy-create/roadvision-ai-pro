"""Local annotation decoders. Source names are proposals, never a grant or a final label."""

import json
import math
import re
from pathlib import PurePosixPath
from xml.etree import ElementTree as ET

from datasets.commercial.public_detection import (
    RECORDS,
    Row,
    _check,
    _fields,
    _screen,
    _text,
    exclusions,
)
from ml.training.synthetic import CLASSES

RAD = "RADROAD_v3"
DATS = "DATS_2022_v2"
ORIGINS = {
    RAD: "https://www.kaggle.com/datasets/rohitsuresh15/radroad-anomaly-detection",
    DATS: "https://doi.org/10.17632/nfc34n8svj.2",
}
EVIDENCE = (*RECORDS, "retention_record")


def evidence(row: Row, key: str) -> str:
    """Reject blank or explicitly unresolved evidence. Humans must verify the actual records."""
    value = _text(row, key).strip()
    normalized = re.sub(r"[\W_]", "", value.casefold())
    _check(
        normalized
        not in {
            "",
            "unknown",
            "na",
            "none",
            "null",
            "unverified",
            "pending",
            "tbd",
            "todo",
            "reviewrequired",
            "permissionrequired",
            "unlicensed",
            "publicreleasepending",
        },
        f"unresolved {key}",
    )
    return value


def validate_source_pair(sources: Row) -> None:
    """Apply the same release-specific checks to local preparation and the Kaggle grants."""
    _check(set(sources) == set(ORIGINS), "both approved sources required")
    hashes = set()
    for sid, src in sources.items():
        _check(
            src["source_url"] == ORIGINS[sid] and src["country"] == "IN" and src["release"] == sid,
            "wrong source release",
        )
        for k in EVIDENCE:
            evidence(src, k)
        _check(src.get("relabeling_permitted") is True, "missing relabeling permission")
        sha = _text(src, "source_sha256")
        _check(re.fullmatch("[0-9a-f]{64}", sha), "missing original digest")
        _check(sha not in hashes, "different releases require distinct delivery hashes")
        hashes.add(sha)


def validate_road_release(grants: Row, reviewed: dict[str, Row], hashes: dict[str, str]) -> None:
    """Check Run 10F restrictions after the general D4 registry and COCO checks."""
    sources: Row = {}
    groups: dict[int, str] = {}
    for split, doc in reviewed.items():
        grant = grants[hashes[split]]
        for key in ("reviewer", "rights_record", "policy_record"):
            evidence(grant, key)
        sources.update(grant["sources"])
        expected = [
            {"source_id": sid, "source_sha256": src["source_sha256"]}
            for sid, src in sorted(grant["sources"].items())
        ]
        _check(doc.get("info", {}).get("origins") == expected, "source digest mismatch")
        for image in doc["images"]:
            group = image.get("recording_group")
            if type(group) is not int or group <= 0:
                raise ValueError("missing recording group")
            _check(groups.setdefault(group, split) == split, "recording leakage")
    validate_source_pair(sources)


# No category index assumptions. Keep the two species distinct until COCO export.
TARGETS = {name: name for name in CLASSES if name != "animal_cattle_dog"}
TARGETS.update(cattle="animal_cattle_dog", dog="animal_cattle_dog")
SUGGEST = {
    **{k: k for k in TARGETS},
    **dict.fromkeys(("car", "truck", "bus", "van", "hmv", "hmvs"), "vehicle"),
    **dict.fromkeys(("motorbike", "motorcycle", "auto rickshaw", "scooter"), "2w_3w"),
    **dict.fromkeys(("speed bump", "speed bumps", "speed breaker"), "speed_breaker"),
    **dict.fromkeys(("cow", "bull", "calf"), "cattle"),
    "pedestrians": "pedestrian",
}


def box(value: object, width: int, height: int) -> list[float]:
    """Validate zero-origin pixel xywh, including after human edits."""
    if (
        not isinstance(value, list)
        or len(value) != 4
        or not all(type(z) in (int, float) and 0 <= z <= 16384 and math.isfinite(z) for z in value)
    ):
        raise ValueError("invalid box")
    x, y, w, h = map(float, value)
    _check(w > 0 and h > 0 and x + w <= width and y + h <= height, "box outside image")
    return [x, y, w, h]


def _yolo(text: str, names: list[str], width: int, height: int) -> list[Row]:
    _check(
        names
        and len(set(names)) == len(names)
        and all(isinstance(n, str) and n.strip() for n in names),
        "review the YOLO index order",
    )
    result = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split()
        _check(
            len(parts) == 5 and parts[0].isascii() and parts[0].isdigit(), "expected YOLO detection"
        )
        i = int(parts[0])
        _check(i < len(names), "unknown YOLO class")
        vals = [float(z) for z in parts[1:]]
        _check(all(0 <= v <= 1 for v in vals), "invalid normalized coordinates")
        cx, cy, w, h = vals
        # Round only the normalized-to-pixel arithmetic at image boundaries.
        x0, y0, x1, y1 = [
            round(v, 8)
            for v in (
                (cx - w / 2) * width,
                (cy - h / 2) * height,
                (cx + w / 2) * width,
                (cy + h / 2) * height,
            )
        ]
        result.append(dict(label=names[i], bbox=[x0, y0, x1 - x0, y1 - y0]))
    return result


def _voc(text: str, name: str, width: int, height: int, one_based: bool) -> list[Row]:
    # Reject declarations of entities, external DTDs and non-UTF8 input before parsing.
    _check("<!" not in text and "\x00" not in text, "unsafe XML")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise ValueError("invalid VOC XML") from e
    _screen([v for elem in root.iter() for v in (elem.tag, elem.text, elem.attrib)], exclusions())

    def field(node: ET.Element, key: str) -> str:
        items = node.findall(key)
        if len(items) != 1 or not items[0].text:
            raise ValueError(f"missing or duplicate VOC {key}")
        return items[0].text.strip()

    _check(
        root.tag == "annotation"
        and field(root, "filename") == name
        and int(field(root, "size/width")) == width
        and int(field(root, "size/height")) == height,
        "VOC image mismatch",
    )
    out = []
    for item in root.findall("object"):
        x, y, right, bottom = (
            int(field(item, "bndbox/" + k)) for k in ("xmin", "ymin", "xmax", "ymax")
        )
        if one_based:
            x -= 1
            y -= 1
        out.append(dict(label=field(item, "name"), bbox=[x, y, right - x, bottom - y]))
    return out


def _createml(text: str, name: str) -> list[Row]:
    data = json.loads(text, object_pairs_hook=_fields)
    _screen(data, exclusions())
    _check(
        isinstance(data, list) and len(data) == 1 and data[0].get("image") == name,
        "expected a single matching Create ML image",
    )
    out = []
    for item in data[0]["annotations"]:
        coords = item["coordinates"]
        x, y, w, h = (coords[k] for k in ("x", "y", "width", "height"))
        _check(all(type(v) in (int, float) for v in (x, y, w, h)), "invalid Create ML coordinates")
        out.append(dict(label=_text(item, "label"), bbox=[x - w / 2, y - h / 2, w, h]))
    return out


def proposals(frame: Row, labels: bytes, names: list[str], width: int, height: int) -> list[Row]:
    """Read exactly one format per image to avoid counting alternate exports twice."""
    fmt = frame["format"]
    name = PurePosixPath(frame["image"]["path"]).name
    text = labels.decode("utf-8-sig")
    if fmt == "unlabeled":
        _check(not labels, "unexpected sidecar")
        return []
    if fmt == "yolo":
        items = _yolo(text, names, width, height)
    elif fmt in ("voc_1based_inclusive", "voc_0based_exclusive"):
        items = _voc(text, name, width, height, fmt == "voc_1based_inclusive")
    elif fmt == "createml":
        items = _createml(text, name)
    else:
        raise ValueError("unknown annotation format")
    result = []
    for item in items:
        label = _text(item, "label")
        normalized = re.sub(r"[- ]+", " ", label.casefold().strip())
        result.append(
            dict(
                original=label,
                bbox=box(item["bbox"], width, height),
                target=SUGGEST.get(normalized, ""),
            )
        )
    return result
