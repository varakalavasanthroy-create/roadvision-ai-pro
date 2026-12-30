"""All positive controls use temporary local fixtures. No release credentials."""

import ast
import hashlib
import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest
import yaml
from PIL import Image

from datasets.commercial import public_detection as gate
from ml.training.synthetic import CLASSES, SPLITS
from scripts.acquire_public_detection import acquire, pixel_hash
from scripts.check_license_firewall import TRAINING_DENY, public_registry_pins

Row = dict[str, Any]


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def sample(tmp_path: Path) -> tuple[Row, dict[str, bytes]]:
    fixture = "https://example.invalid/fixture"
    src: Row = {k: True for k in gate.FLAGS}
    src.update({k: "fixture" for k in gate.RECORDS})
    src.update({k: fixture for k in gate.URLS})
    src.update(
        country="IN", source_sha256="f" * 64, image_license="CC0-1.0", annotation_license="MIT"
    )
    grants: Row = {}
    files = {}
    with ZipFile(tmp_path / "fixture.zip", "w") as z:
        for s in SPLITS:
            buf = BytesIO()
            Image.new("RGB", (100, 100), (SPLITS.index(s) * 90, 0, 0)).save(buf, "JPEG")
            image = buf.getvalue()
            doc = dict(
                categories=[dict(id=i, name=name) for i, name in enumerate(CLASSES)],
                images=[
                    dict(
                        id=1,
                        file_name="photo.jpg",
                        width=100,
                        height=100,
                        sha256=digest(image),
                        source_id="A",
                        vehicle_id=s,
                        route_id=s,
                        capture_session_id=s,
                    )
                ],
                annotations=[
                    dict(id=i, category_id=i, image_id=1, bbox=[10 * i, 0, 8, 8]) for i in range(6)
                ],
            )
            raw = json.dumps(doc).encode()
            files[s] = raw
            z.writestr(s + "/annotations.json", raw)
            z.writestr(s + "/photo.jpg", image)
            grants[digest(raw)] = dict(
                dataset="verified_public",
                training_run="roadvision-t4x2",
                split=s,
                kaggle_processing_permitted=True,
                reviewer="fixture",
                rights_record="fixture",
                policy_record="fixture",
                valid_until="2099-01-01",
                sources={"A": src.copy()},
                package_url=fixture,
            )
    archive = (tmp_path / "fixture.zip").read_bytes()
    for row in grants.values():
        row.update(package_sha256=digest(archive), package_bytes=len(archive))
    return grants, files


def pinned(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, grants: Row) -> tuple[Path, str]:
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(grants))
    pin = digest(path.read_bytes())
    policy = yaml.safe_load(gate.POLICY.read_bytes())
    policy["public_detection"]["registry_sha256"] = [pin]
    config = tmp_path / "policy.yaml"
    config.write_text(yaml.safe_dump(policy))
    monkeypatch.setattr(gate, "POLICY", config)
    return path, pin


def test_unreviewed_cannot_fetch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    grants, _ = sample(tmp_path)
    reg = tmp_path / "registry.json"
    reg.write_text(json.dumps(grants))
    monkeypatch.setattr(
        "scripts.acquire_public_detection.build_opener", lambda *_: pytest.fail("network")
    )
    with pytest.raises(ValueError, match="not approved"):
        acquire(reg, digest(reg.read_bytes()), tmp_path / "new")
    policy = yaml.safe_load(gate.POLICY.read_bytes())
    policy["approved"]["verified_public"] = "permission-required"
    with pytest.raises(ValueError):
        public_registry_pins(policy)


def test_exact_release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    grants, files = sample(tmp_path)
    registry, pin = pinned(tmp_path, monkeypatch, grants)
    monkeypatch.setattr(gate, "_current_policy", gate.POLICY.read_bytes)
    dest = tmp_path / "new"
    archive = tmp_path / "fixture.zip"
    acquire(registry, pin, dest, archive)
    assert (dest / "train" / "annotations.json").read_bytes() == files["train"]
    archive.write_bytes(b"changed")
    with pytest.raises(ValueError, match="archive"):
        acquire(registry, pin, tmp_path / "bad", archive)
    with pytest.raises(ValueError, match="changed"):
        gate.reviewed_sources(registry.read_bytes() + b" ", pin)
    with pytest.raises(ValueError, match="swapped"):
        gate.bind_annotations(grants, dict(files, train=files["evaluation"]))


@pytest.mark.parametrize(
    "token",
    [
        *TRAINING_DENY,
        "pandar128",
        "potholeai",
        "thirdeyelabs/indian-road-dataset",
        "CC-BY-SA-4.0",
        "CC-BY-NC-4.0",  # firewall: ignore IP-006
    ],
)
def test_blocked_ancestor(token: str) -> None:
    with pytest.raises(ValueError):
        gate._screen({"ancestor": [{"nested": token.upper()}]}, gate.exclusions())


@pytest.mark.parametrize(
    "key",
    [
        *gate.FLAGS,
        "annotation_license",
        "image_license",
        "privacy_record",
        "label_lineage",
        "source_sha256",
    ],
)
def test_missing_evidence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    grants, _ = sample(tmp_path)
    next(iter(grants.values()))["sources"]["A"].pop(key)
    registry, pin = pinned(tmp_path, monkeypatch, grants)
    with pytest.raises(ValueError):
        gate.reviewed_sources(registry.read_bytes(), pin)


@pytest.mark.parametrize("case", ["expired", "cloud", "missing", "class", "group", "conflict"])
def test_binding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    grants, files = sample(tmp_path)
    row = grants.pop(digest(files["train"]))
    doc = json.loads(files["train"])
    if case == "expired":
        row["valid_until"] = "2000-01-01"
    elif case == "cloud":
        row["kaggle_processing_permitted"] = False
    elif case == "missing":
        doc["images"][0]["source_id"] = "B"
    elif case == "class":
        doc["annotations"].pop()
    elif case == "group":
        doc["images"][0]["vehicle_id"] = "evaluation"
    else:
        row["sources"]["A"]["release"] = "changed"
    files["train"] = json.dumps(doc).encode()
    grants[digest(files["train"])] = row
    registry, pin = pinned(tmp_path, monkeypatch, grants)
    with pytest.raises(ValueError):
        gate.bind_annotations(gate.reviewed_sources(registry.read_bytes(), pin), files)


def test_notebook() -> None:
    n = json.loads((gate.ROOT / "notebooks/RoadVision_Run10E.ipynb").read_bytes())
    for c in n["cells"]:
        if c["cell_type"] == "code":
            assert not c["outputs"]
            src = "".join(c["source"])
            ast.parse(src.partition("\n")[2] if src.startswith("%%writefile") else src)
    setup = "".join(n["cells"][2]["source"])
    assert 'MODE = "PUBLIC_COCO"' in setup
    with pytest.raises(ValueError, match="Supply an approved"):
        exec(setup, {})


def test_digest_is_not_a_source_name() -> None:
    incidental = "1cae69acdc3a3b939e5359180bc68e47ba48249de69491591ec35c9d1a7ae43f"
    gate._screen(
        dict(sha256=incidental, package_sha256=incidental, source_sha256=incidental), set()
    )
    for record in (dict(source_id=incidental), dict(sha256="ac" + "dc")):
        with pytest.raises(ValueError):
            gate._screen(record, set())


def test_revocation_and_mode_switch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    grants, _ = sample(tmp_path)
    revoked = gate.POLICY.read_bytes()
    registry, pin = pinned(tmp_path, monkeypatch, grants)
    monkeypatch.setattr(gate, "_current_policy", lambda: revoked)
    monkeypatch.setattr(
        "scripts.acquire_public_detection.build_opener", lambda *_: pytest.fail("package fetch")
    )
    with pytest.raises(ValueError, match="withdrawn"):
        acquire(registry, pin, tmp_path / "stage")
    with pytest.raises(ValueError, match="fleet/CARLA"):
        gate.original_review(registry.read_bytes(), pin)
    policy = yaml.safe_load(gate.POLICY.read_bytes())
    policy["fleet_carla_t4x2_registry_sha256"] = [pin]
    with pytest.raises(ValueError, match="overlapping"):
        public_registry_pins(policy)


@pytest.mark.parametrize(
    "mod",
    [
        {"bbox": [0, 0, 0, 1]},
        {"bbox": [0, 0, 101, 10]},
        {"bbox": [0, 0, True, 1]},
        {"bbox": [0, 0, float("nan"), 1]},
        {"iscrowd": 1},
        {"ignore": 1},
        {"image_id": 7},
        {"image_id": True},
        {"id": 1},
        {"category_id": False},
    ],
)
def test_bad_targets_cannot_establish_coverage(tmp_path: Path, mod: Row) -> None:
    grants, files = sample(tmp_path)
    row = grants.pop(digest(files["train"]))
    doc = json.loads(files["train"])
    doc["annotations"][0].update(mod)
    files["train"] = json.dumps(doc).encode()
    grants[digest(files["train"])] = row
    with pytest.raises(ValueError):
        gate.bind_annotations(grants, files)


def test_numeric_archive_reference() -> None:
    policy = yaml.safe_load(gate.POLICY.read_bytes())
    alias = policy["quarantined_datasets"]["IP-011"]["RDD" + "2022"]["archive"]
    with pytest.raises(ValueError, match="IP-011"):
        gate._screen({"parent": int(Path(alias).stem)}, gate.exclusions())


def test_reject_invalid_images() -> None:
    row = dict(file_name="frame.png", width=12, height=12)
    with pytest.raises(OSError):
        pixel_hash(b"pretend image", row)
    buf = BytesIO()
    exif = Image.Exif()
    exif[270] = "fixture"
    Image.new("RGB", (12, 12)).save(buf, "PNG", exif=exif)
    with pytest.raises(ValueError, match="metadata"):
        pixel_hash(buf.getvalue(), row)
    with pytest.raises(ValueError, match="shape"):
        pixel_hash(buf.getvalue(), dict(row, height=10))


def test_changed_cache_cannot_launch(tmp_path: Path) -> None:
    n = json.loads((gate.ROOT / "notebooks/RoadVision_Run10E.ipynb").read_bytes())
    launch = "".join(n["cells"][10]["source"])
    (tmp_path / "run.json").write_bytes(b"changed")
    with pytest.raises(ValueError, match="configuration changed"):
        exec(
            launch,
            dict(
                CACHE=tmp_path,
                MODE="PUBLIC_COCO",
                REGISTRY_SHA256="a" * 64,
                AUDIT=dict(mode="PUBLIC_COCO", registry_sha256="a" * 64),
                RUN_SHA256=digest(b"original"),
                hashlib=hashlib,
            ),
        )
