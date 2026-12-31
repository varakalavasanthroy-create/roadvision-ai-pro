"""Local CVAT video tracks to unapproved COCO proposals. Never open a video or issue grants."""

import argparse
import json
import re
import tempfile
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

import yaml

from datasets.commercial import public_detection as gate
from datasets.commercial.public_detection import SPLITS, Row, _check, _fields, _screen, _text
from datasets.commercial.road_annotations import EVIDENCE, box, evidence
from ml.training.synthetic import CLASSES, digest, encode
from scripts.check_license_firewall import public_registry_pins
from scripts.prepare_road_datasets import (
    AUTH_FLAGS,
    GROUPS,
    PENDING,
    _opaque,
    _reference,
    read_checked,
)

REVISION = "efcbac2f448cdca77050348b8d0d75a0b881067e"
SOURCE = "https://github.com/Drupad-DeV/Indian-Pedestrian-Intention-Dataset/tree/" + REVISION
SCOPE = "ipid-subset-local-annotation-review"
PERSON = CLASSES.index("pedestrian") + 1
WIDTH, HEIGHT = 1920, 1080


def template() -> Row:
    """Blank evidence form. Every listed XML and video must have an independent digest."""
    return {
        "scope": SCOPE,
        "reviewer": "",
        "rights_record": "",
        "valid_until": "",
        "source": {
            **dict.fromkeys(EVIDENCE + gate.URLS, ""),
            **dict.fromkeys(AUTH_FLAGS, False),
            "release": REVISION,
            "source_url": SOURCE,
            "country": "IN",
            "image_license": "",
            "annotation_license": "",
            "source_sha256": "",
        },
        "clips": [
            {
                **dict.fromkeys((*GROUPS, "recording_id", "id", "split", "video_sha256"), ""),
                "frames": 0,
                "xml": {"path": "", "sha256": ""},
                "track_groups": {},
            }
        ],
    }


def _sha(row: Row, key: str) -> str:
    value = _text(row, key)
    _check(re.fullmatch("[a-f0-9]{64}", value), "missing file digest")
    return value


def _group(row: Row, key: str) -> str:
    evidence(row, key)
    return _opaque(row, key).casefold()


def _approved_inventory(data: Row) -> list[Row]:
    """Check local preparation evidence only. No training registry is written or consulted."""
    _screen(data, gate.exclusions())
    _check(data["scope"] == SCOPE, "wrong scope")
    for k in ("reviewer", "rights_record"):
        evidence(data, k)
    _check(date.fromisoformat(data["valid_until"]) >= datetime.now(UTC).date(), "expired intake")
    policy = yaml.safe_load(gate.POLICY.read_bytes())
    public_registry_pins(policy)
    src = data["source"]
    _check(
        src["source_url"] == SOURCE and src["release"] == REVISION and src["country"] == "IN",
        "wrong IPID release",
    )
    _check(all(src.get(k) is True for k in AUTH_FLAGS), "incomplete rights review")
    for key in EVIDENCE:
        evidence(src, key)
    _sha(src, "source_sha256")
    for layer in ("image", "annotation"):
        link = urlsplit(_text(src, layer + "_license_url"))
        _check(
            src[layer + "_license"] in policy["public_detection"]["licenses"]
            and link.scheme == "https"
            and link.hostname
            and link.username is None
            and not link.query
            and not link.fragment,
            "unsupported terms",
        )
    clips = data["clips"]
    _check(isinstance(clips, list) and 1 <= len(clips) <= 17, "expected 1–17 selected clips")
    seen: set[tuple[str, str]] = set()
    groups: dict[tuple[str, str], str] = {}
    for clip in clips:
        split = clip["split"]
        _check(split in SPLITS, "invalid split")
        xml = clip["xml"]
        name = _reference(xml)
        _check(name.suffix.lower() == ".xml", "expected an XML file")
        keys = (
            ("clip", _group(clip, "id")),
            ("path", str(name).casefold()),
            ("video", _sha(clip, "video_sha256")),
            ("xml", _sha(xml, "sha256")),
        )
        for payload_key in keys:
            _check(payload_key not in seen, "repeated clip or payload")
            seen.add(payload_key)
        count = clip["frames"]
        _check(type(count) is int and 1 <= count <= 10000, "invalid frame count")
        for field in (*GROUPS, "recording_id"):
            group = (field, _group(clip, field))
            _check(groups.setdefault(group, split) == split, f"{field} leakage")
        tracks = clip["track_groups"]
        _check(isinstance(tracks, dict) and tracks, "supply anonymous track groups")
        for track in tracks:
            _check(re.fullmatch("0|[1-9][0-9]*", track), "invalid track ID")
            actor = ("actor", _group(tracks, track))
            _check(groups.setdefault(actor, split) == split, "track leakage")
    return list(clips)


def _bit(node: ET.Element, name: str, default: str = "") -> bool:
    value = node.get(name, default)
    _check(value in ("0", "1"), f"invalid {name}")
    return value == "1"


def _action(node: ET.Element) -> str:
    values = [
        (attr.text or "").strip().casefold()
        for attr in node.findall("attribute")
        if attr.get("name", "").strip().casefold() in {"action", "actions", "behavior", "behaviour"}
    ]
    _check(len(values) <= 1, "ambiguous action")
    return values[0] if values and values[0] in {"walking", "standing", "running"} else "unknown"


def tracks(raw: bytes, clip: Row) -> list[Row]:
    """Keep only explicit visible observations. No interpolation or invented negatives."""
    text = raw.decode("utf-8-sig")
    _check("<!" not in text and "\x00" not in text, "unsafe XML")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError("invalid CVAT XML") from exc
    _check(
        root.tag == "annotations" and all(c.tag in {"version", "meta", "track"} for c in root),
        "expected CVAT video tracks",
    )
    _check(
        len(root.findall("version")) == 1 and root.findtext("version") in {"1.0", "1.1"},
        "unsupported CVAT version",
    )
    # Screen decoded scalars too. Do not copy metadata, free text or contributor names to COCO.
    _screen(
        list(
            {
                v.strip()
                for n in root.iter()
                for v in (n.tag, n.text, n.tail, *n.attrib.keys(), *n.attrib.values())
                if v and v.strip()
            }
        ),
        gate.exclusions(),
    )
    _check(
        len(root.findall("meta"))
        == len(root.findall("meta/task"))
        == len(root.findall("meta/task/original_size"))
        == 1,
        "require one video task and original size",
    )
    task = root.find("meta/task")
    assert task is not None
    for field, expected in (
        ("size", clip["frames"]),
        ("original_size/width", WIDTH),
        ("original_size/height", HEIGHT),
        ("start_frame", 0),
        ("stop_frame", clip["frames"] - 1),
    ):
        values = task.findall(field)
        if not values and field in {"start_frame", "stop_frame"}:
            continue
        _check(
            len(values) == 1 and int(values[0].text or "-1") == expected, "clip metadata mismatch"
        )
    for field, allowed in (
        ("mode", {"interpolation"}),
        ("flipped", {"false", "0"}),
        ("frame_filter", {"", "step=1"}),
    ):
        nodes = task.findall(field)
        _check(
            len(nodes) <= 1 and all((n.text or "").strip().casefold() in allowed for n in nodes),
            f"unsupported CVAT {field}",
        )
    actors: set[tuple[int, str]] = set()
    boxes: set[tuple[int, float, float, float, float]] = set()
    seen: set[str] = set()
    rows: list[Row] = []
    for track in root.findall("track"):
        tid = track.get("id", "")
        _check(tid in clip["track_groups"] and tid not in seen, "unknown or duplicate track")
        seen.add(tid)
        _check(
            track.get("label", "").strip().casefold() in {"person", "pedestrian"},
            "review unexpected label",
        )
        _check(len(track) > 0 and all(c.tag == "box" for c in track), "expected boxes")
        frames: set[int] = set()
        for b in track:
            frame = int(b.attrib["frame"])
            _check(
                0 <= frame < clip["frames"] and frame not in frames, "invalid or duplicate frame"
            )
            frames.add(frame)
            if _bit(b, "outside"):
                continue
            observation = (frame, _group(clip["track_groups"], tid))
            _check(observation not in actors, "actor repeated in one frame")
            actors.add(observation)
            _check(float(b.get("rotation", "0")) == 0, "rotated box requires review")
            x, y, r, bottom = (float(b.attrib[k]) for k in ("xtl", "ytl", "xbr", "ybr"))
            rect = box([x, y, r - x, bottom - y], WIDTH, HEIGHT)
            key = (frame, x, y, r, bottom)
            _check(key not in boxes, "duplicate observation across tracks")
            boxes.add(key)
            rows.append(
                dict(
                    frame=frame,
                    track_id=tid,
                    bbox=rect,
                    action=_action(b),
                    occluded=_bit(b, "occluded"),
                    keyframe=_bit(b, "keyframe"),
                )
            )
    _check(seen == set(clip["track_groups"]) and rows, "unmatched tracks or no observations")
    return sorted(rows, key=lambda r: (r["frame"], int(r["track_id"])))


def convert(root: Path, manifest: Path, pin: str, dest: Path) -> None:
    _check(not dest.exists() and not dest.is_symlink(), "fresh output required")
    _check(root.is_dir() and root.absolute() == root.resolve(), "invalid root")
    _screen([str(root.absolute()), str(manifest.absolute())], gate.exclusions())
    data: Row = json.loads(read_checked(manifest, pin), object_pairs_hook=_fields)
    clips = _approved_inventory(data)
    docs: dict[str, Row] = {}
    counts: Counter[str] = Counter()
    for clip in sorted(clips, key=lambda c: c["id"]):
        xml = clip["xml"]
        path = root / _reference(xml)
        _check(path.stat().st_size <= 32 * 1024 * 1024, "unexpected XML size")
        rows = tracks(read_checked(path, xml["sha256"]), clip)
        doc = docs.setdefault(
            clip["split"],
            dict(
                info=dict(
                    status=PENDING,
                    scope=SCOPE,
                    training_allowed=False,
                    release=REVISION,
                    intake_sha256=pin,
                    split=clip["split"],
                ),
                categories=[dict(id=i, name=c) for i, c in enumerate(CLASSES, 1)],
                images=[],
                annotations=[],
            ),
        )
        images: dict[int, int] = {}
        for row in rows:
            frame = row.pop("frame")
            if frame not in images:
                images[frame] = len(doc["images"]) + 1
                doc["images"].append(
                    dict(
                        id=images[frame],
                        file_name=f"{clip['id']}_{frame:06d}.jpg",
                        frame_index=frame,
                        width=WIDTH,
                        height=HEIGHT,
                        source_id="IPID_subset",
                        clip_id=clip["id"],
                        all_six_checked=False,
                        **{k: clip[k] for k in (*GROUPS, "recording_id")},
                    )
                )
            counts[row["action"]] += 1
            doc["annotations"].append(
                dict(
                    id=len(doc["annotations"]) + 1,
                    image_id=images[frame],
                    category_id=PERSON,
                    iscrowd=0,
                    area=row["bbox"][2] * row["bbox"][3],
                    actor_group=clip["track_groups"][row["track_id"]],
                    **row,
                )
            )
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        stage = Path(folder) / "review"
        stage.mkdir(mode=0o700)
        summary: Row = dict(
            status=PENDING,
            training_allowed=False,
            intake_sha256=pin,
            actions=dict(counts),
            splits={},
        )
        for split, doc in docs.items():
            raw = encode(doc)
            (stage / f"{split}.proposals.json").write_bytes(raw)
            summary["splits"][split] = dict(
                frames=len(doc["images"]), boxes=len(doc["annotations"]), sha256=digest(raw)
            )
        (stage / "review.json").write_bytes(encode(summary))
        stage.rename(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("template").add_argument("output", type=Path)
    command = sub.add_parser("convert")
    command.add_argument("root", type=Path)
    command.add_argument("manifest", type=Path)
    command.add_argument("pin")
    command.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.action == "template":
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(template(), f, indent=2)
    else:
        convert(args.root, args.manifest, args.pin, args.output)
    print(PENDING, "Local proposals only.")
