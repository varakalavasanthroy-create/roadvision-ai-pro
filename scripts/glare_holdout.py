"""Replay detection lists against the synthetic test set. No model files are opened."""

import argparse
import json
import re
import tempfile
from pathlib import Path

from PIL import Image

from datasets.commercial.public_detection import Row, _fields
from ml.training.glare import CONDITIONS, MODE, diagnostics, prepare
from ml.training.synthetic import CLASSES, digest, encode


def _read(path: Path) -> Row:
    data: Row = json.loads(path.read_bytes(), object_pairs_hook=_fields)
    if not isinstance(data, dict):
        raise ValueError("expected an object")
    return data


def _rebuild(audit: Row, cache: Path) -> list[Row]:
    """Check the entire procedural split independently of any supplied labels or predictions."""
    if (
        audit["mode"] != MODE
        or audit["public_images"] != 0
        or audit["baseline_loaded"] is not False
        or tuple(audit["classes"]) != CLASSES
    ):
        raise ValueError("unexpected data audit")
    count = audit["splits"]["evaluation"]["per_class"]
    rebuilt = prepare(cache, [5, 5, count])
    if (
        rebuilt["trace_sha256"] != audit["trace_sha256"]
        or rebuilt["splits"]["evaluation"] != audit["splits"]["evaluation"]
    ):
        raise ValueError("test set mismatch, verify renderer and dependency versions")
    return list(_read(cache / "index.json")["evaluation"])


def export(audit: Row, dest: Path) -> None:
    """Regenerate independently. Require the exact test pixels and labels used in Kaggle."""
    if dest.exists() or dest.is_symlink():
        raise ValueError("fresh destination required")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        cache = Path(tmp) / "scenes"
        test = _rebuild(audit, cache)
        output = Path(tmp) / "test"
        output.mkdir(mode=0o700)
        for row in test:
            key = row["sha"]
            im = Image.frombytes("RGB", (256, 256), (cache / (key + ".rgb")).read_bytes())
            im.save(output / (key + ".png"))
        (output / "labels.json").write_bytes(encode(test))
        output.rename(dest)


def score(audit: Row, labels: bytes, predictions: Row, expected_model: str) -> Row:
    """Score every held-out frame, including explicit empty lists for no detections."""
    if digest(labels) != audit["splits"]["evaluation"]["sha256"]:
        raise ValueError("wrong test labels")
    if (
        not re.fullmatch("[0-9a-f]{64}", expected_model)
        or predictions["model_sha256"] != expected_model
        or predictions["evaluation_sha256"] != digest(labels)
    ):
        raise ValueError("wrong model or split identifier")
    rows = json.loads(labels, object_pairs_hook=_fields)
    by_sha = predictions["frames"]
    if (
        not isinstance(by_sha, dict)
        or set(by_sha) != {row["sha"] for row in rows}
        or len(rows) != len(by_sha)
        or any(row["condition"] not in CONDITIONS for row in rows)
    ):
        raise ValueError("require a prediction list for each exact frame")
    boxes = [by_sha[row["sha"]] for row in rows]
    if any(
        not isinstance(frame, list)
        or len(frame) > 100
        or any(
            not isinstance(b, list) or any(type(x) not in (int, float) for x in b) for b in frame
        )
        for frame in boxes
    ):
        raise ValueError("expected numeric detection lists")
    with tempfile.TemporaryDirectory() as tmp:
        if encode(_rebuild(audit, Path(tmp) / "scenes")) != labels:
            raise ValueError("unexpected test labels")
    return dict(
        scope="PREDICTIONS_ONLY",
        reported_model_sha256=expected_model,
        evaluation_sha256=digest(labels),
        diagnostics=diagnostics(rows, boxes),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    build = sub.add_parser("export")
    build.add_argument("audit", type=Path)
    build.add_argument("out", type=Path)
    replay = sub.add_parser("score")
    replay.add_argument("audit", type=Path)
    replay.add_argument("labels", type=Path)
    replay.add_argument("predictions", type=Path)
    replay.add_argument("model_sha256")
    args = parser.parse_args()
    if args.action == "export":
        export(_read(args.audit), args.out)
    else:
        print(
            json.dumps(
                score(
                    _read(args.audit),
                    args.labels.read_bytes(),
                    _read(args.predictions),
                    args.model_sha256,
                ),
                indent=2,
            )
        )
