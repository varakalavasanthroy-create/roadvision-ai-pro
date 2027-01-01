import ast
import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from ml.training import r34, r34_data
from ml.training.r34_train import retained
from ml.training.synthetic import ROOT, Row, digest
from pod.bench.edge import R34, decode
from pod.bench.rl_policy import Evidence, shield
from protocol.hazard_packet import Kind
from scripts.ci.run_virtual_5gate_suite import GATES, scoreboard
from sim.rl_fusion_env import reward
from virtual_gates import BADGE


def test_r34_notebook_private_and_clean() -> None:
    notebook = json.loads((ROOT / "notebooks/RoadVision_RTDETRv2_R34_T4x2.ipynb").read_bytes())
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            ast.parse("".join(cell["source"]))
            assert cell["execution_count"] is None and cell["outputs"] == []
    data = json.dumps(notebook)
    assert (
        "RUN_TRAINING = False" in data
        and "nproc-per-node=2" in data
        and "ml.training.r34_train" in data
    )


def test_wrong_weight_or_alternate_checkpoint(tmp_path: Path) -> None:
    for file in r34.FILES:
        (tmp_path / file).write_bytes(b"untrusted")
    with pytest.raises(ValueError, match="SHA-256"):
        r34.verified(tmp_path)
    (tmp_path / "yolox_s.pth").touch()
    with pytest.raises(ValueError, match="only the pinned"):
        r34.verified(tmp_path)


def test_r34_one_assignment_for_both_heads() -> None:
    x = np.full((1, 300, 6), -15, np.float32)
    x[0, 0, 2] = 4
    y = np.full((1, 300, 4), 0.25, np.float32)
    y[0, 0, 0] = 0.5
    predicted = decode(R34, [x, y])
    assert len(predicted) == 1 and predicted[0].label == "pedestrian"
    xr, yr = x[:, ::-1], y[:, ::-1]
    assert r34.predictions_match([x, y], [xr, yr])["reordered"] >= 2
    with pytest.raises(ValueError):
        r34.predictions_match([x, y], [xr, y])
    with pytest.raises(ValueError):
        r34.predictions_match([x, y], [x, y + 0.002])


def test_r34_threshold_crossing_is_not_roundoff() -> None:
    x = np.full((1, 300, 6), -np.log(3), np.float32)
    boxes = np.zeros((1, 300, 4), np.float32)
    with pytest.raises(ValueError):
        r34.predictions_match([x + 1e-6, boxes], [x - 1e-6, boxes])


def test_paired_mixer_cannot_use_evaluation() -> None:
    fleet = [dict(source=r34_data.FLEET, split="train", index=i) for i in range(15)]
    replay: list[Row] = [
        dict(condition=c, source="CARLA-synthetic", split="train") for c in ("fog", "glare")
    ]
    result = r34_data.mix(fleet, replay, 1)
    assert len(result) == 40 and result == r34_data.mix(fleet, replay, 1)
    for i in range(0, len(result), 10):
        assert sum(r["source"] == r34_data.FLEET for r in result[i : i + 10]) == 7
    for c in ("fog", "glare"):
        assert sum(r.get("condition") == c for r in result) == 6
    for bad in (
        dict(source=r34_data.EVAL, split="train"),
        dict(source=r34_data.FLEET, split="evaluation"),
    ):
        with pytest.raises(ValueError):
            r34_data.mix([bad], replay, 1)
        with pytest.raises(ValueError):
            r34_data.mix(fleet, [*replay, bad], 1)


def test_before_reading_pixels_require_current_independent_grant(tmp_path: Path) -> None:
    registry = tmp_path / "review.json"
    registry.write_bytes(b"{}")
    with pytest.raises(ValueError, match="unapproved fleet"):
        r34_data.fleet(tmp_path / "images", registry, digest(b"{}"), "0" * 64, set())
    (tmp_path / "evaluation.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="EVAL_ONLY"):
        r34_data.benchmark(tmp_path, {}, set())


def test_redaction_required_even_for_digest_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = tmp_path / "review.json"
    registry.write_bytes(b"{}")
    monkeypatch.setattr(
        r34_data,
        "original_review",
        lambda *_: {"a": dict(dataset="proprietary_fleet", edge_redacted=False)},
    )
    monkeypatch.setattr(r34_data, "replay_review", lambda *_: None)
    with pytest.raises(ValueError, match="DPDP"):
        r34_data.grants(tmp_path / "fleet", registry, "a", "b")


@pytest.mark.parametrize("hits,total,ok", [(104, 120, False), (105, 120, True), (120, 121, False)])
def test_retention(hits: int, total: int, ok: bool) -> None:
    assert retained(dict(pedestrian_hits=hits, pedestrian_frames=total)) is ok


def test_no_learned_override_even_on_failure() -> None:
    called = []

    def faulty(e: Evidence) -> bool:
        called.append(e)
        raise ValueError("fault")

    e = Evidence(0.95, True, True, False)
    assert shield(Kind.FCW, eligible=True, evidence=e, policy=faulty)
    for kind in (Kind.FCW, Kind.POTHOLE):
        assert not shield(kind, eligible=False, evidence=e, policy=faulty)
        assert not shield(
            kind, eligible=True, evidence=Evidence(0.99, True, False, True), policy=faulty
        )
    assert not called
    assert shield(Kind.POTHOLE, eligible=True, evidence=e, policy=faulty) and called == [e]
    assert not shield(Kind.POTHOLE, eligible=True, evidence=e, policy=lambda _: False)


def test_asymmetric_costs() -> None:
    normal = Evidence(0.91, False, False, False)
    glare = Evidence(0.91, True, False, False)
    assert reward(True, normal, False) == 5 * reward(False, normal, True)
    assert reward(False, glare, True) < reward(True, normal, False)


def test_scoreboard_fails_on_any_late_packet_or_expiration() -> None:
    report: dict[str, Any] = dict(
        gates={k: dict(passed=True, badge=BADGE) for k in GATES},
        failed=[],
        link=dict(count=1000, over_10ms=0, max_ms=0.1),
        loaded=dict(
            count=250,
            timer_over_10ms=0,
            over_10ms=0,
            timer_to_sink_max_ms=0.5,
            max_ms=0.1,
            event_max_ms=0.3,
            watchdog_expirations=0,
            max_observation_age_ms=62,
        ),
    )
    assert scoreboard(report, dict(passed=True))["passed"]
    assert not scoreboard(report, dict(passed=False))["passed"]
    for key, v in (
        ("timer_to_sink_max_ms", 10),
        ("watchdog_expirations", 1),
        ("max_observation_age_ms", 150),
    ):
        changed = dict(report, loaded={**report["loaded"], key: v})
        assert not scoreboard(changed, dict(passed=True))["passed"]
    del report["gates"]["1V"]
    assert not scoreboard(report, dict(passed=True))["passed"]


@pytest.mark.parametrize("fault", ["valid", "external", "batch", "head", "uint8"])
def test_r34_static_hailo_contract(tmp_path: Path, fault: str) -> None:
    onnx = pytest.importorskip("onnx")
    create = onnx.helper.make_tensor_value_info
    inp = create(
        "pixels", 2 if fault == "uint8" else 1, [0 if fault == "batch" else 1, 3, 640, 640]
    )
    dims = [[1, 300, 6], [1, 300, 4]]
    outputs = [create(n, 1, d) for n, d in zip(["logits", "boxes"], dims, strict=True)]
    weights = [
        onnx.numpy_helper.from_array(np.zeros(d, dtype=np.float32), name=n)
        for n, d in zip(["logits", "boxes"], dims, strict=True)
    ]
    graph = onnx.helper.make_graph(
        [],
        "synthetic-io",
        [inp],
        outputs[::-1] if fault == "head" else outputs,
        initializer=weights,
    )
    model = onnx.helper.make_model(graph)
    path = tmp_path / "test.onnx"
    onnx.save_model(
        model, str(path), save_as_external_data=fault == "external", location="weights.bin"
    )
    if fault == "valid":
        checked = r34.static_check(path)
        assert checked["model_zoo"] == "2.20.0" and checked["hef"] == "BLOCKED_SDK_UNAVAILABLE"
    else:
        with pytest.raises(ValueError):
            r34.static_check(path)


def test_policy_reuses_distinct_per_thread_buffers(tmp_path: Path) -> None:
    """Exercise the same bound ORT session concurrently without a PyTorch dependency."""
    from concurrent.futures import ThreadPoolExecutor
    from hashlib import sha256
    from threading import Barrier

    from pod.bench.rl_policy import load

    onnx = pytest.importorskip("onnx")
    pytest.importorskip("onnxruntime")
    helper = onnx.helper
    fp = onnx.TensorProto.FLOAT
    graph = helper.make_graph(
        [helper.make_node("Gather", ["state", "index"], ["q"], axis=1)],
        "two_scores",
        [helper.make_tensor_value_info("state", fp, [1, 5])],
        [helper.make_tensor_value_info("q", fp, [1, 2])],
        initializer=[helper.make_tensor("index", onnx.TensorProto.INT64, [2], [0, 1])],
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)], ir_version=9)
    path = tmp_path / "scores.onnx"
    onnx.save(model, path)
    policy = load(path, sha256(path.read_bytes()).hexdigest())
    sync = Barrier(2, timeout=10)

    def check(invert: bool) -> None:
        for i in range(16):
            glare = bool(i % 2) != invert
            sync.wait()
            assert policy(Evidence(0.5, glare, True, False)) is glare

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(check, [False, True]))
    with pytest.raises(ValueError, match="confidence"):
        policy(Evidence(float("nan"), False, True, True))
