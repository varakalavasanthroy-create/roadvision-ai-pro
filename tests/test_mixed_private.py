import json
from hashlib import sha256
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image

from ml.training.synthetic import CLASSES
from pod.dpdp_anonymizer import LoggingConsent, RedactionResult, Region
from scripts.hardware import export_hailo_calib_set as calib
from scripts.hardware import indian_data as data
from scripts.hardware import mixed


@pytest.mark.parametrize("provider", [data.SCENE, data.BENCH])
def test_metadata_review_only(provider: str) -> None:
    cats = [
        "car",
        "auto rickshaw",
        "person",
        "cow",
        "pothole",
        "speed_breaker",
        "animal",
        "rider",
        "dog",
    ]
    doc = dict(
        categories=[dict(id=i, name=c) for i, c in enumerate(cats)],
        images=[
            dict(
                id=11, width=1920, height=994, clip_id="g", rain=True, file_name="../../never-read"
            )
        ],
        annotations=[
            dict(id=i, image_id=11, category_id=i, bbox=[i, 4, 150, 131], iscrowd=int(i == 8))
            for i in range(len(cats))
        ],
    )
    raw = json.dumps(doc).encode()
    result = data.review(provider, raw)
    assert result["status"] == data.PENDING
    assert result["annotation_sha256"] == sha256(raw).hexdigest()
    assert all(result[k] is False for k in ("training", "calibration", "evaluation"))
    assert result["counts"] == dict.fromkeys(CLASSES, 1)
    assert result["unmapped"] == {"animal": 1, "rider": 1}
    assert result["proposals"][-1]["ignore"]


def test_sidecar_and_split_integrity() -> None:
    s = data.scene_sidecar(
        {"format": "yolo", "image": {"path": "road.jpg"}},
        b"0 .5 .5 .2 .2",
        ["motorcycle"],
        640,
        480,
    )
    assert s[0]["target"] == "2w_3w" and s[0]["review"] == data.PENDING
    parts = {
        key: [dict.fromkeys(["route_id", "capture_session_id", "vehicle_id", "clip_id"], key)]
        for key in ("train", "calibration", "evaluation")
    }
    data.grouped(parts)
    parts["calibration"][0]["video_id"] = " Train "
    with pytest.raises(ValueError, match="leaking"):
        data.grouped(parts)


@pytest.mark.parametrize("purpose", ["mixed_training", "int8_calibration", "evaluation"])
def test_registry_gate_before_images(tmp_path: Path, purpose: str) -> None:
    p = tmp_path / "registry.json"
    p.write_bytes(b"{}")
    with pytest.raises(ValueError, match="registry|unsupported use"):
        data.reviewed(tmp_path / "missing", p, sha256(b"{}").hexdigest(), purpose=purpose)
    with pytest.raises(ValueError, match="LOCAL_EVALUATION_ONLY"):
        data.weight_review({"commercial_training": True})


@pytest.mark.parametrize("ok", [True, False])
def test_local_redaction_dual_and_destroy(ok: bool) -> None:
    image = np.full((64, 64, 3), 80, np.uint8)
    consent = LoggingConsent(True, "shadow-mode", 10)

    def show() -> Any:
        return data.local_redaction(
            image,
            consent,
            lambda: 1,
            lambda frame: RedactionResult((Region("face", (10, 10, 16, 16)),), True, True),
            lambda frame: RedactionResult((Region("plate", (32, 32, 48, 48)),), True, ok),
        )

    if ok:
        result = show()
        assert not result[11, 11].any() and not result[40, 40].any() and result[60, 60].all()
    else:
        with pytest.raises(ValueError):
            show()
    assert not image.any()


def test_exact_distributed_composition_and_balance() -> None:
    real: list[data.Row] = [dict(idx=i, targets=[[min(i, 5)]]) for i in range(14)]
    synth: list[data.Row] = [dict(condition=k) for k in ("glare", "fog")]
    cfg = mixed.config()
    ranks = [mixed.schedule(real, synth, cfg["seed"], rank) for rank in (0, 1)]
    seen: list[int] = []
    for a, b in zip(*ranks, strict=True):
        assert len(a) == len(b) == 4 and {a[-1]["condition"], b[-1]["condition"]} == {
            "fog",
            "glare",
        }
        seen.extend(r["idx"] for r in a[:3] + b[:3])
    assert len(set(seen)) == len(seen) == 12
    weights = mixed.balance(real)
    assert weights[0] == pytest.approx(3 * weights[5])
    with pytest.raises(ValueError):
        mixed.balance(real[:5])
    with pytest.raises(ValueError):
        mixed.schedule(real, synth[:1], 0, 0)


def test_private_calibration_uses_only_calibration(tmp_path: Path) -> None:
    source = tmp_path / "sample.png"
    Image.new("RGB", (128, 64), (255, 0, 0)).save(source)
    row = dict(
        width=128,
        height=64,
        path=source,
        targets=[[0, 0, 0, 128, 64]],
        sha=sha256(source.read_bytes()).hexdigest(),
        split="calibration",
    )
    assert data.example(row)[1] == [[0, 0, 0.25, 1, 0.75]]
    out = tmp_path / "pack"
    with pytest.raises(ValueError):
        calib._pack([dict(row, split="evaluation")], out, source, source, "0" * 64)
    # Exercise only the internal tensor writer with synthetic bytes, no approved release or DFC.
    result = calib._pack([row], out, source, source, "0" * 64)
    assert result["hef"] == "BLOCKED_SDK_UNAVAILABLE"
    assert {r["source"] for r in result["records"]} == {"indian", "fog", "glare"}
    assert result["compile_after_independent_review"].endswith("--hw-arch hailo8l")
    arr = np.load(out / "normalized/000000_indian.npy", allow_pickle=False)
    assert arr.shape == (640, 640, 3) and arr.dtype == np.float32
    assert arr[320, 320].tolist() == [1, 0, 0] and arr[0, 0, 0] == pytest.approx(114 / 255)
    source.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed pixels"):
        data.example(row)


def test_smoke_replay_not_implicitly_cleared(tmp_path: Path) -> None:
    registry = tmp_path / "review.json"
    index = "a" * 64
    raw = json.dumps(
        dict.fromkeys(
            ("train", "calibration", "evaluation"),
            dict(
                synthetic_replay=dict(
                    source="CARLA-synthetic", rights_record="fixture", mixed_training=index
                )
            ),
        )
    ).encode()
    registry.write_bytes(raw)
    pin = sha256(raw).hexdigest()
    data.replay_review(registry, pin, "mixed_training", index)
    with pytest.raises(ValueError):
        data.replay_review(registry, pin, "int8_calibration", index)
    with pytest.raises(ValueError):
        data.replay_review(registry, pin, "mixed_training", "0" * 64)
    with pytest.raises(ValueError):
        data.reviewed(tmp_path, registry, pin, purpose="mixed_training")


def test_kaggle_private_notebook() -> None:
    import ast

    from ml.training.synthetic import ROOT

    nb = json.loads((ROOT / "notebooks/RoadVision_Mixed_Real_Synth_T4x2.ipynb").read_bytes())
    assert nb["nbformat"] == 4 and nb["metadata"]["kaggle"]["isInternetEnabled"]
    code = []
    for cell in nb["cells"]:
        if cell["cell_type"] == "code":
            assert not cell["outputs"] and cell["execution_count"] is None
            src = "".join(cell["source"])
            ast.parse(src)
            code.append(src)
    joined = "\n".join(code)
    assert "START_TRAINING = False" in joined and 'PIN = ""' in joined
    assert "--nproc_per_node=2" in joined and "scripts.hardware.mixed" in joined
    assert "GIT_ASKPASS" in joined and "https://{token}" not in joined
    assert joined.count("worker(True)") >= 2
