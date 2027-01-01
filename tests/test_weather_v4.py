"""The weather harness must work on the CI host with no training packages or images."""

import json
from pathlib import Path

import numpy as np
import pytest

from ml.training.surface_v4 import CODES, sample, target
from pod.vision_entropy import VisionMonitor, fuse_features
from validation.weather_v4 import (
    glare_stress,
    load_evaluation,
    recycle_rain_pairs,
    relative_depth_cue,
    sun_glare,
    surface_warning,
    uncertainty_recall,
)


def test_confidence_per_cell_and_double_loss() -> None:
    camera = np.array([[[5.0, 0.0], [0.0, 0.0]]], dtype=np.float32)
    radar = np.array([[[0.0, 0.0], [0.0, 5.0]]], dtype=np.float32)
    fused, weights = fuse_features(camera, radar, camera_health=1, radar_health=1)
    np.testing.assert_allclose(fused, camera + radar)
    np.testing.assert_allclose(weights, [[[1, 0], [0, 1]]])
    fused, weights = fuse_features(camera, radar, camera_health=0, radar_health=0)
    assert not weights.any() and not fused.any()
    _, weights = fuse_features(camera, radar, camera_health=0, radar_health=1)
    assert not weights[..., 0].any()
    with pytest.raises(ValueError):
        fuse_features(camera, radar, camera_health=float("nan"), radar_health=1)


def test_unknown_benchmark_refused_before_open(tmp_path: Path) -> None:
    with pytest.raises(PermissionError):
        list(load_evaluation("unreviewed", tmp_path / "not-present.jsonl"))


@pytest.mark.parametrize(
    ("code", "speed", "rain", "fcw", "expected"),
    [
        ("D40", 45, False, False, "LOW_PRIORITY"),
        ("D20", 20, False, False, "LOW_PRIORITY"),
        ("D40", 45.01, False, False, None),
        ("D20", 5, True, False, None),
        ("D40", 30, False, True, None),
        ("D40", float("nan"), False, False, None),
        ("D10", 2, False, False, None),
    ],
)
def test_auxiliary_veto(
    code: str, speed: float, rain: bool, fcw: bool, expected: str | None
) -> None:
    assert surface_warning(code, speed, heavy_rain=rain, fcw=fcw) == expected


def test_renderer_and_label_contract() -> None:
    for i in range(24):
        rgb, cls, box = sample(i, 96)
        assert rgb.shape == (96, 96, 3) and np.array_equal(rgb, sample(i, 96)[0])
        if cls == 2:
            assert not box
        else:
            assert target(CODES[cls], box) == cls
    for bad in ([0.0, 1.0, 0.1, 0.1], [0.5, 0.5, 0.0, 0.1], [0.5, 0.5, np.nan, 0.1]):
        with pytest.raises(ValueError):
            target("D40", bad)


def test_glare_saturation_and_camera_native_gate() -> None:
    rgb = np.full((80, 80, 3), 80, dtype=np.uint8)
    augmented = sun_glare(rgb, seed=8)
    assert augmented.max() == 255 and rgb.max() == 80
    assert glare_stress(rgb, lambda im: bool(im.max() < 255), seed=8) == {
        "reference": True,
        "glare": False,
        "glare_jitter": False,
    }
    with pytest.raises(ValueError):
        VisionMonitor(1).update(augmented[..., 0], provenance="offline")


def test_uncertainty_strata() -> None:
    truth = np.array([[True, True, False]])
    detected = np.array([[True, False, False]])
    uncertain = np.array([[False, True, False]])
    assert uncertainty_recall(truth, detected, uncertain) == {
        "all": 0.5,
        "clear": 1,
        "uncertain": 0,
    }
    assert uncertainty_recall(truth, detected, np.zeros_like(truth))["uncertain"] is None
    with pytest.raises(ValueError):
        uncertainty_recall(truth, detected, uncertain.T)


def test_depth_is_rank_only() -> None:
    plane = np.array([[2.0, 5.0, 5.0, 100.0]], dtype=np.float32)
    cue = relative_depth_cue(plane, blocked=True)
    assert cue is not None and cue.relative_cue_only
    np.testing.assert_allclose(cue.rank_map, [[0, 0.5, 0.5, 1]])
    assert relative_depth_cue(plane, blocked=False) is None
    assert relative_depth_cue(plane * 0, blocked=True) is None


def test_offline_recycling_requires_consistency_and_improvement() -> None:
    rgb = np.full((32, 32, 3), 10, dtype=np.uint8)
    assert recycle_rain_pairs(rgb, [rgb], lambda a: float(a.mean()), lambda a, b: True) is None
    pair = recycle_rain_pairs(
        rgb, [rgb + 5, rgb + 9], lambda a: float(a.mean()), lambda a, b: bool(b.max() < 18)
    )
    assert pair is not None and pair[1].max() == 15
    assert not np.shares_memory(pair[0], rgb)


def test_standalone_gpu_source_matches_reviewed_renderer() -> None:
    root = Path(__file__).resolve().parents[1]
    book = json.loads((root / "notebooks/surface_v4.ipynb").read_text(encoding="utf8"))
    assert book["metadata"]["kaggle"]["dataSources"] == []
    source = (root / "ml/training/surface_v4.py").read_text(encoding="utf8")
    assert "".join(book["cells"][1]["source"]) == "%%writefile surface_v4.py\n" + source
    assert "nproc_per_node=2" in "".join(book["cells"][2]["source"])
