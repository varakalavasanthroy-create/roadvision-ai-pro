"""No ML extras or network access required for these CI checks."""

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from ml.training import reviewed
from ml.training.detector import compare_outputs
from ml.training.metrics import evaluate
from ml.training.roadvision_train_pipeline import approved, pins, verify_blob
from ml.training.synthetic import CLASSES, REVIEW, SPLITS, digest, encode, generate, review, weather
from scripts.check_license_firewall import TRAINING_DENY, guard_training_source, training_self_test


@pytest.mark.parametrize("alias", TRAINING_DENY)
def test_preflight_blocks_every_alias(alias: str) -> None:
    with pytest.raises(ValueError):
        guard_training_source("https://example.invalid/parent/" + alias.upper() + "/data")


def test_mirrors_and_positive_controls() -> None:
    assert training_self_test() == 19
    for name in ("r%2564d2022", "27c8pwsd6v", "2%31%34%33%31%35%34%37.zip", "cc-by-sa-4.0"):
        with pytest.raises(ValueError):
            guard_training_source(name)


def test_locked_origins() -> None:
    for row in pins():
        if row["scope"].startswith("HOLD"):
            with pytest.raises(ValueError):
                approved(row)
        else:
            approved(row)
        for tamper in ({"license": "unknown"}, {"revision": "main"}, {"name": "unreviewed/model"}):
            with pytest.raises(ValueError):
                approved({**row, **tamper})
    hf = next(row for row in pins() if row["kind"] == "weights")
    with pytest.raises(ValueError):
        approved({**hf, "files": {"python.py": {}}})
    hailo = next(row for row in pins() if row["name"].startswith("hailo-ai/"))
    with pytest.raises(ValueError):
        approved({**hailo, "ref": "master"})


def test_corrupt_blob(tmp_path: Path) -> None:
    f = tmp_path / "data"
    f.write_bytes(b"test")
    with pytest.raises(ValueError, match="digest"):
        verify_blob(f, {"bytes": 4, "sha256": "0" * 64})


def test_trace_and_pixel_integrity() -> None:
    rows, images = generate()
    record = json.loads(REVIEW.read_text())["training"]
    hashes = review(rows, images, record)
    assert len(set(hashes.values())) == 3
    for split in SPLITS:
        data = [r for r in rows if r["split"] == split]
        assert {r["class_id"] for r in data} == set(range(len(CLASSES)))
        assert len(data) == record["split_counts"][split]
        for r in data:
            x, y, u, v = r["xyxy"]
            assert 0 <= x < u <= 1 and 0 <= y < v <= 1
    for attr in ("route_id", "vehicle_id", "capture_session_id", "pixel_sha256"):
        changed = [*rows[:-1], {**rows[-1], attr: rows[0][attr]}]
        with pytest.raises(ValueError):
            review(changed, images, record)
    for attr, value in [
        ("dataset", "unknown"),
        ("trace_sha256", "0" * 64),
        ("original_pixels_reviewed", False),
    ]:
        with pytest.raises(ValueError):
            review(rows, images, {**record, attr: value})
    images[1][0, 0, 0] ^= 1
    with pytest.raises(ValueError, match="pixels"):
        review(rows, images, record)


@pytest.mark.parametrize("effect", ["night", "fog", "rain", "glare", "blur"])
def test_weather_repeatability(effect: str) -> None:
    im = generate()[1][0]
    result = weather(im, effect, 22, 24.0)
    assert not np.array_equal(result, im)
    assert np.array_equal(result, weather(im, effect, 22, 24.0))


def test_ap_matches_known_detections() -> None:
    truth: list[dict[str, Any]] = [dict(class_id=0, xyxy=[0, 0, 1, 1])]
    hit = dict(index=0, score=0.4, **truth[0])
    miss = dict(index=0, score=0.9, class_id=0, xyxy=[0.1, 0.1, 0.2, 0.2])
    assert evaluate(truth, [hit]) == {"mAP50": 1.0, "mAP50_95": 1.0}
    assert evaluate(truth, [miss, hit])["mAP50"] == 0.5
    assert evaluate(truth, [])["mAP50"] == 0
    assert evaluate(truth, [dict(hit, xyxy=[0, 0, 0.5, 1])])["mAP50_95"] == pytest.approx(0.1)


def test_review_precedes_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    registry = tmp_path / "registry.json"
    registry.write_text("{}")
    monkeypatch.setattr(reviewed, "REGISTRY", registry)
    monkeypatch.setattr(reviewed, "LOCAL", tmp_path)
    with pytest.raises(ValueError, match="registry"):
        reviewed.load_release("not_granted")
    grant = {"dataset": "proprietary_fleet", "edge_redacted": True}
    registry.write_text(json.dumps({"r1": grant}))
    with pytest.raises(ValueError, match="DPDP"):
        reviewed.load_release("r1")
    with pytest.raises(ValueError):
        reviewed.load_release("../r1")


@pytest.mark.parametrize(
    "missing",
    [
        "edge_redacted",
        "consent_active",
        "retention_current",
        "faces_verified",
        "plates_verified",
        "purpose",
    ],
)
def test_fleet_no_partial_approval(missing: str) -> None:
    record = dict(
        edge_redacted=True,
        consent_active=True,
        retention_current=True,
        faces_verified=True,
        plates_verified=True,
        purpose="detector_training",
    )
    reviewed.checked("proprietary_fleet", record)
    with pytest.raises(ValueError, match="DPDP"):
        reviewed.checked("proprietary_fleet", {**record, missing: False})


def test_reviewed_crops_bound_to_approval(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reviewed, "LOCAL", tmp_path)
    registry = tmp_path / "registry.json"
    monkeypatch.setattr(reviewed, "REGISTRY", registry)
    folder = tmp_path / "r1"
    folder.mkdir()
    rows, images = generate()
    for row, image in zip(rows, images, strict=True):
        del row["frame"]
        (folder / (row["pixel_sha256"] + ".rgb")).write_bytes(image.tobytes())
    labels = folder / "labels.json"
    labels.write_bytes(encode(rows))
    registry.write_text(
        json.dumps(
            {
                "r1": dict(
                    dataset="CARLA-synthetic",
                    source_sha256="a" * 64,
                    reviewer="fixture",
                    rights_record="fixture",
                    synthetic_asset_rights=True,
                    training_run="run10b",
                    dataset_sha256=digest(encode(rows)),
                )
            }
        )
    )
    assert reviewed.load_release("r1")[0] == rows
    (folder / (rows[0]["pixel_sha256"] + ".rgb")).write_bytes(b"changed")
    with pytest.raises(ValueError, match="bad crop"):
        reviewed.load_release("r1")
    labels.write_bytes(b"[]")
    with pytest.raises(ValueError, match="IP-009"):
        reviewed.load_release("r1")


def test_onnx_query_set_parity_is_one_to_one() -> None:
    logits = np.arange(1800, dtype=float).reshape(1, 300, 6) / 100
    boxes = np.arange(1200, dtype=float).reshape(1, 300, 4) / 1200
    reference = [logits, boxes]
    reversed_pairs = [arr[:, ::-1, :] for arr in reference]
    assert compare_outputs(reference, reversed_pairs, False) == (0.0, 300)
    with pytest.raises(AssertionError):
        compare_outputs(reference, [logits, reversed_pairs[1]], False)
    duplicates = [arr.copy() for arr in reference]
    for arr in duplicates:
        arr[:, 0, :] = arr[:, 1, :]
    with pytest.raises(AssertionError):
        compare_outputs(reference, duplicates, False)
    with pytest.raises(AssertionError):
        compare_outputs([boxes], [boxes + 0.01], True)
    with pytest.raises(ValueError):
        compare_outputs([boxes], [boxes * np.nan], True)
