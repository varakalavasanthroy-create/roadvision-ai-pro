from hashlib import sha256

import pytest

from datasets.commercial.provenance import Approval, validate_manifest
from datasets.pipelines.ontology import load_ontology
from datasets.pipelines.split_validator import validate_splits


@pytest.mark.parametrize("field", ["route_id", "vehicle_id", "capture_session_id"])
@pytest.mark.parametrize(("left", "right"), [
    ("train", "calibration"), ("train", "evaluation"), ("calibration", "evaluation"),
])
def test_capture_groups(field: str, left: str, right: str) -> None:
    splits = {s: [dict.fromkeys(("route_id", "vehicle_id", "capture_session_id"), s)]
              for s in ("train", "calibration", "evaluation")}
    validate_splits(splits)
    splits[right][0][field] = " " + left.upper()
    with pytest.raises(ValueError, match="leakage"):
        validate_splits(splits)


def test_ontology_and_ancestry() -> None:
    labels = load_ontology()
    assert len(labels) == 8 and "waterlogged" in labels["pothole"]
    data = b"synthetic artifact"
    digest = sha256(data).hexdigest()
    for dataset in ("proprietary_fleet", "CARLA-synthetic"):
        approval = Approval(dataset, "v1", "b" * 64, "run-1", True,
                            synthetic_asset_rights=dataset == "CARLA-synthetic")
        registry = {digest: approval}
        parent = dict(dataset=dataset, release="v1", sha256="b" * 64, edge_redacted=True)
        m = {"sha256": digest, "dataset_lineage": parent, "training_lineage": "run-1"}
        validate_manifest(m, data, registry)
        for bad in [
            {**m, "sha256": "x"}, {**m, "training_lineage": "other"},
            {**m, "credentials": "sandbox"}, {**m, "dataset_lineage": []},
            {**m, "dataset_lineage": {**parent, "dataset": "RDD2022"}},
            {**m, "dataset_lineage": {**parent, "dataset": "N-RDD2024"}},
            {**m, "dataset_lineage": {**parent, "path": "datasets/rnd_sandbox/"}},
            {**m, "dataset_lineage": {**parent, "edge_redacted": False}},
        ]:
            with pytest.raises(ValueError):
                validate_manifest(bad, data, registry)
        with pytest.raises(ValueError):
            validate_manifest(m, data, {})
        with pytest.raises(ValueError):
            validate_manifest(m, b"changed", registry)
