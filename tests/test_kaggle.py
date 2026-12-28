import ast
import json
import runpy
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest

from datasets.pipelines.ontology import load_ontology
from scripts.kaggle.detector import parity
from scripts.kaggle.kaggle_train_rtdetr import REAL, SMOKE, approval
from scripts.kaggle.lineage import AUDIT, ROOT, SPLITS, Split, screen, source, verify

MODULE = "scripts.kaggle.kaggle_train_rtdetr"
CARLA = "CARLA-synthetic"


def test_kaggle_notebook() -> None:
    doc = json.loads((ROOT / "scripts/kaggle/roadvision_kaggle_t4x2.ipynb").read_text())
    assert doc["nbformat"] == 4 and doc["cells"]
    for cell in doc["cells"]:
        if cell["cell_type"] == "code":
            assert not cell["outputs"] and cell["execution_count"] is None
            tree = ast.parse("".join(cell["source"]))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Assign)
                    and isinstance(node.value, ast.Constant)
                    and any(isinstance(t, ast.Name) and t.id == "upload" for t in node.targets)
                ):
                    assert isinstance(node.value.value, str)
                    ast.parse(node.value.value)


@pytest.mark.parametrize(
    "name",
    [r["name"] for r in AUDIT["sources"] if r["disposition"] in {"QUARANTINE", "EVALUATION_ONLY"}]
    + [
        "RDD" + "2022",
        "N-RDD" + "2024",
        "21431547" + ".zip",
        "Pandar128",
        "AG" + "PL-3.0",
        "ultra" + "lytics",
        "seg" + "former",
        "depth-anything-" + "v2-base",
        "depth-anything-" + "v2-large",
        "rf-detr-" + "xl",
        "rf-detr-" + "2xl",
        "I" + "DD",
        "Indus" + "-AD",
        "BDD" + "100K",
        "AC" + "DC",
        "Seeing" + "ThroughFog",
        "nu" + "Scenes",
        "Oxford" + "-RobotCar",
        "Roadscapes" + "QA",
    ],
)
def test_restricted_input(name: str, tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        source(name)
    with pytest.raises(ValueError):
        screen("origin/" + name.upper() + "/sample.png")
    for key in ("train", "calibration"):
        splits = {k: Split(CARLA, "", []) for k in SPLITS}
        splits[key].origin = name
        with pytest.raises(ValueError):
            approval(tmp_path / "unused", splits, None)


def fixture(root: Path, registry: Path, leak: bool = False) -> None:
    reviews = {}
    for k in SPLITS:
        folder = root / k
        folder.mkdir(parents=True)
        data = k.encode()
        (folder / "image.png").write_bytes(data)
        raw = json.dumps(
            dict(
                categories=[dict(id=i + 1, name=n) for i, n in enumerate(load_ontology())],
                images=[
                    dict(
                        id=1,
                        file_name="image.png",
                        width=10,
                        height=10,
                        sha256=sha256(data).hexdigest(),
                        route_id="fixed" if leak else k,
                        vehicle_id=k,
                        capture_session_id=k,
                    )
                ],
                annotations=[dict(image_id=1, category_id=2, bbox=[0, 0, 5, 5])],
            )
        ).encode()
        (folder / "annotations.json").write_bytes(raw)
        digest = sha256(raw).hexdigest()
        origin = CARLA if k != "calibration" else "proprietary consented Indian dataset"
        parent = dict(dataset=origin, release="r1", sha256="a" * 64, edge_redacted=True)
        (folder / "manifest.json").write_text(
            json.dumps(dict(sha256=digest, dataset_lineage=parent, training_lineage="run1"))
        )
        reviews[digest] = dict(
            dataset=origin,
            release="r1",
            source_sha256="a" * 64,
            training_run="run1",
            edge_redacted=True,
            synthetic_asset_rights=origin == CARLA,
        )
    registry.write_text(json.dumps(reviews))


def test_registry_and_approval(tmp_path: Path) -> None:
    root = tmp_path / "data"
    registry = tmp_path / "registry.json"
    fixture(root, registry)
    splits = verify(root, registry)
    assert splits["train"].frames[0].boxes == [[0.25, 0.25, 0.5, 0.5]]
    image = root / "calibration/image.png"
    model = tmp_path / "test.onnx"
    model.write_bytes(b"model")
    recipe = tmp_path / "recipe.yaml"
    recipe.write_bytes(b"recipe")
    check = runpy.run_path(str(ROOT / "tools/run10c/hailo8l.py"))["approved"]
    record = approval(model, splits, recipe)
    digest = sha256(b"model").hexdigest()
    assert set(record) == {
        "rights_record",
        "sha256",
        "dataset_lineage",
        "calibration_source",
        "recipe_sha256",
        "calibration_sha256",
    }
    assert not check(record, digest, recipe, [image])
    record["rights_record"] = "test-review"
    assert check(record, digest, recipe, [image])
    assert not check(approval(model, {}, None), digest, recipe, [image])
    image.write_bytes(b"changed")
    assert not check(record, digest, recipe, [image])
    with pytest.raises(ValueError, match="changed"):
        verify(root, registry)
    registry.write_text("{}")
    with pytest.raises(ValueError, match="review"):
        verify(root, registry)


def test_leakage(tmp_path: Path) -> None:
    root = tmp_path / "data"
    registry = tmp_path / "registry.json"
    fixture(root, registry, True)
    with pytest.raises(ValueError, match="leakage"):
        verify(root, registry)


def test_parity() -> None:
    boxes = np.eye(2, 4)
    scores = np.eye(2, 8)
    assert parity([boxes, scores], [boxes[::-1], scores[::-1]]) == 0
    with pytest.raises(AssertionError):
        parity([boxes, scores], [boxes[::-1], scores])


def test_dry_run(tmp_path: Path) -> None:
    out = tmp_path / "result"
    cmd = [sys.executable, "-m", MODULE, "--dry-run", "--out", str(out), "--mode"]
    assert subprocess.run([*cmd, REAL], check=False).returncode != 0
    assert subprocess.run([*cmd, SMOKE, "--dataset", str(tmp_path)], check=False).returncode != 0
    subprocess.run([*cmd, SMOKE], check=True)
    result = json.loads((out / "run10d_kaggle_summary.json").read_text())
    assert result["mode"] == SMOKE and result["dry_run"] and not result["deployment_approved"]
    assert not (out / "detector.onnx").exists()
