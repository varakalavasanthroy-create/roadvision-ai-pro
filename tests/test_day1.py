"""Bench evidence only. No serial writes, model downloads or rights changes."""

import csv
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

from hardware.pcb import generate_pod_carrier_netlist as pcb
from hardware.pcb import prefab
from ml.training import physics_replay
from ml.training.synthetic import ROOT, SPLITS, Row, digest
from pod.bench import day1, edge
from pod.bench.process_slot import ProcessSlot
from pod.bench.runtime import VisionResult
from pod.dpdp_anonymizer import LoggingConsent
from scripts.datasets import ingest_proprietary_fleet as ingest
from scripts.hardware import validate_radar_profiles as radar
from scripts.hardware.validate_pinmux import PinLoader, load
from sim.virtual_world import engine
from virtual_gates import BADGE


@pytest.mark.parametrize("name", radar.SETTINGS)
def test_profiles(name: str, tmp_path: Path) -> None:
    profile = radar.DIR / (name + ".cfg")
    result = radar.validate(profile)
    assert result["hz"] == 40 and result["bandwidth_ghz"] <= 4
    if name.startswith("urban"):
        assert result["virtual_channels"] == 12 and result["velocity_bin_mps"] < 0.21
    else:
        assert result["range_if_m"] > 150 and result["vmax_mps"] >= 80 / 3.6
    other = tmp_path / profile.name
    for raw in (
        profile.read_text() + "\nsensorStart",
        profile.read_text().replace("77.1", "80.99"),
        profile.read_text().replace(" 25 1 0", " 2 1 0"),
    ):
        other.write_text(raw)
        with pytest.raises(ValueError):
            radar.validate(other)


def test_placement_hold_and_pins(tmp_path: Path) -> None:
    target = tmp_path / "carrier"
    pcb.generate(target)
    pcb.verify_export(target)
    with (target / "placement_review.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len(prefab.ANCHORS) == 34
    assert all(r["Candidate_MPN"] and r["Fab_release"] == "HOLD" for r in rows)
    (target / "placement_review.csv").write_bytes(b"")
    with pytest.raises(ValueError):
        pcb.verify_export(target)
    board = pcb.parts(load())
    del board["J2"][1][2]
    with pytest.raises(ValueError):
        pcb.erc(board)


def test_stackup_screen() -> None:
    spec = yaml.load(prefab.SPEC.read_bytes(), Loader=PinLoader)
    assert min(prefab.verify(spec).values()) >= 25
    spec["routing"]["usb3"]["ohms"] = 88
    with pytest.raises(ValueError):
        prefab.verify(spec)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux service ABI")
def test_process_slot(tmp_path: Path) -> None:
    lib = tmp_path / "slot.so"
    subprocess.run(
        [
            "cc",
            "-std=c11",
            "-O2",
            "-fPIC",
            "-shared",
            str(ROOT / "deploy/rpi5/slot.c"),
            "-o",
            str(lib),
        ],
        check=True,
    )
    slot = tmp_path / "slot"
    slot.write_bytes(bytes(4168))
    slot.chmod(0o660)
    worker, safety = ProcessSlot(slot, lib), ProcessSlot(slot, lib)
    assert safety.take(0) is None
    for at in range(1, 10):
        worker.offer(
            VisionResult(at, (0, 0, 0, 0), (edge.Detection("vehicle", 0.75, (1, 2, 3, 4)),))
        )
    result = safety.take(10)
    assert result and result.exposure_us == 9 and result.objects[0].score == 0.75
    assert safety.take(11) is None
    for now in (0, 35011):
        worker.offer(VisionResult(10, (0, 0, 0, 0), ()))
        assert safety.take(now) is None
    worker.mapping[0] = 1
    assert safety.take(11) is None
    worker.mapping.close()
    safety.mapping.close()


def test_service_contract() -> None:
    deploy = ROOT / "deploy/rpi5"
    cfg = json.loads((deploy / "bench.example.json").read_bytes())
    with pytest.raises(ValueError):
        day1.check(cfg)
    cfg.update(
        max_radar_age_us=8000,
        max_gnss_age_us=15000,
        reference_forward_m=15,
        reference_right_m=3,
        dry_snr_db=25,
    )
    day1.check(cfg)
    cfg["max_radar_age_us"] = 25000
    with pytest.raises(ValueError):
        day1.check(cfg)
    assert "CPUSchedulingPolicy=fifo" in (deploy / "roadvision-safety-pod.service").read_text()
    assert "LoadCredential" not in (deploy / "roadvision-vision-worker.service").read_text()


def test_coupled_world() -> None:
    report = engine.regression()
    assert report["passed"] and report["badge"] == BADGE
    assert 5e-10 < engine.mie_cross_section() < 8e-10
    assert report["cases"][1]["gnss_speed_mps"] is None
    with pytest.raises(ValueError):
        engine.Weather(1, 0.1, 5, 5, 38, 800, False)


def test_only_training_replay(tmp_path: Path) -> None:
    data = bytes([42]) * 256 * 256 * 3
    path = tmp_path / "in.rgb"
    path.write_bytes(data)
    rows: list[Row] = [
        dict(path=path, sha=digest(data), condition=k, split="train", source="CARLA-synthetic")
        for k in ("fog", "glare")
    ]
    results, sha = physics_replay.prepare(rows, tmp_path / "a")
    assert sha == physics_replay.prepare(rows, tmp_path / "b")[1]
    assert all(r["sha"] != digest(data) for r in results)
    rows[1]["source"] = "proprietary_fleet"
    with pytest.raises(ValueError):
        physics_replay.prepare(rows, tmp_path / "c")


def plan() -> Row:
    return dict(
        dataset="proprietary_fleet",
        release="test",
        reviewer="fixture",
        rights_record="fixture",
        deletion_record="fixture",
        consent_active=True,
        lawful_indian_capture=True,
        commercial_training=True,
        private_kaggle=True,
        ip011_reviewed=True,
        offline_prelabels=True,
        dpdp_review=True,
        original_capture=True,
        annotation_rights=True,
        expires_utc="2099-01-01T00:00:00Z",
        videos=[
            dict(
                split=s,
                file=s + ".mp4",
                count=1,
                stride=1,
                sha256=digest(s.encode()),
                route_id=s,
                video_id=s,
                vehicle_id=s,
                capture_session_id=s,
                scene_id=s,
                reviews={
                    "0": dict(
                        complete=True,
                        face=[[4, 4, 12, 14]],
                        plate=[[26, 15, 40, 20]],
                        sha256=digest(bytes([i + 50]) * 48 * 24 * 3),
                    )
                },
            )
            for i, s in enumerate(SPLITS)
        ],
    )


@pytest.mark.parametrize("fault", ["expiry", "overlap", "scope", "pin", "coverage", "excluded"])
def test_custodian_guards(tmp_path: Path, fault: str) -> None:
    review = plan()
    if fault == "expiry":
        review["expires_utc"] = "2020-01-01T00:00:00Z"
    if fault == "overlap":
        review["videos"][0]["vehicle_id"] = review["videos"][1]["vehicle_id"]
    if fault == "scope":
        review["offline_prelabels"] = False
    if fault == "coverage":
        review["videos"][0]["reviews"] = {}
    if fault == "excluded":
        review["videos"][0]["file"] = "RDD2022.mp4"
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(review))
    with pytest.raises(ValueError):
        ingest.authority(path, "0" * 64 if fault == "pin" else digest(path.read_bytes()))


def test_custodian_review(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan()))
    review = ingest.authority(path, digest(path.read_bytes()))
    raw = [np.full((24, 48, 3), 50 + i, np.uint8) for i in range(3)]

    def decode(_: Path, v: Row) -> Any:
        yield 0, raw[list(SPLITS).index(v["split"])]

    def infer(rgb: edge.Tensor) -> list[edge.Tensor]:
        assert (
            rgb.shape == (1, 3, 640, 640)
            and rgb[0, 0, 270, 105] < 0.05
            and rgb[0, 1, 400, 420] < 0.05
        )
        scores = np.full((1, 300, 6), -10, np.float32)
        scores[0, 0, 2] = 10
        return [scores, np.full((1, 300, 4), 0.5, np.float32)]

    monkeypatch.setattr(ingest, "frames", decode)
    ingest.stage(tmp_path, tmp_path, review, infer)
    assert all(not row.any() for row in raw)
    for k in SPLITS:
        data = json.loads((tmp_path / k / "proposals.json").read_bytes())
        assert data["annotations"][0]["category_id"] == 3
        assert not (tmp_path / k / "manifest.json").exists()


def test_uncertain_pixels_erased() -> None:
    arr = np.ones((24, 48, 3), np.uint8)
    with pytest.raises(ValueError):
        ingest.sanitize(
            arr, dict(sha256="0" * 64), LoggingConsent(True, "shadow-mode", ingest.now() + 50000)
        )
    assert not arr.any()
