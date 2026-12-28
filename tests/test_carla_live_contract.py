import json
from pathlib import Path

import pytest

from simulation.virtual_loop import carla_odd as lab


class Client:
    def get_client_version(self) -> str:
        return "0.9.16"

    def get_server_version(self) -> str:
        return "0.9.15"


def test_handshake_rejects_version_mismatch() -> None:
    with pytest.raises(RuntimeError, match="mismatch"):
        lab.handshake(Client())


def test_three_cases_through_udp_and_c(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lab, "OUT", tmp_path)
    report = lab.suite(23970, True)
    assert report["status"] == "SIL_HARNESS_PASS" and len(report["cases"]) == 3
    assert not (tmp_path / "carla_live_summary.json").exists()
    trace = [
        json.loads(row)
        for row in (tmp_path / "carla_contract_trace.jsonl").read_text().splitlines()
    ]
    for name, stats in report["cases"].items():
        assert stats["flash_hz"] == 4 and stats["sim_e2e_ms"] <= 120 and stats["udp_frames"] > 0
        assert stats["modeled_blank_us"] == 8000 and stats["foveal_pixels"] == 0
        rows = [r for r in trace if r["case"] == name]
        assert len(rows) == lab.FRAMES and rows[-1]["braking"]
        assert stats["sensor_udp_frames"] == lab.FRAMES
        with pytest.raises(ValueError):
            lab.evaluate(rows[1:])
        rows[-1]["cutoff_us"] = 15000
        with pytest.raises(ValueError):
            lab.evaluate(rows)
        rows[0]["strokes"] = [[0.0, 0.0, 8.0, 0.0]]
        with pytest.raises(ValueError, match="unsafe HUD"):
            lab.evaluate(rows)


@pytest.mark.parametrize("archive", [lab.OUT, lab.OUT / "run9_final"])
def test_archived_live_trace_matches_all_three_summaries(archive: Path) -> None:
    summary = json.loads((archive / "carla_live_summary.json").read_text("utf8"))
    assert summary["status"] == "NATIVE_SOLVER_PASS"
    assert set(summary["cases"]) == set(lab.CASES)
    frames = [
        json.loads(line)
        for line in (archive / "carla_live_trace.jsonl").read_text("utf8").splitlines()
    ]
    for name, stats in summary["cases"].items():
        rows = [r for r in frames if r["case"] == name and r["phase"] == "drive"]
        assert lab.evaluate(rows) == stats
        assert stats["target"] != "offline" and stats["wall_first_under_limit"]
        assert stats["processing_over_120_ms"] == 0
        assert all(r["sensor_udp_bytes"] == 526 and len(r["imu"]) == 5 for r in rows)
        assert sum(r["cutoff_us"] > 0 for r in rows) == 1
        if name == "fog30":
            assert all(
                r["target_contrast_ratio"] == pytest.approx(0.05 ** (r["gap"] / 30)) for r in rows
            )
        if name == "monsoon":
            assert all(r["hydroplaning_risk"] and r["speed"] >= 58.55 for r in rows)


def test_sensor_udp_sequence_and_sample_order() -> None:
    wire = lab.SENSOR.pack(b"RVS1", 5, 40, 72.0, 28.0, 18.0, 0.5, *range(60))
    speed, depth, closing, bearing, hits, pairs = lab.decode_sensor(wire, 5)
    assert (speed, depth, closing, bearing, hits) == (72, 28, 18, 0.5, 40)
    assert pairs[0][0] == list(range(6)) and pairs[-1][1] == list(range(54, 60))
    with pytest.raises(ValueError):
        lab.decode_sensor(wire, 10)
    with pytest.raises(ValueError):
        lab.decode_sensor(wire[:-1], 5)
    with pytest.raises(ValueError):
        lab.decode_sensor(lab.SENSOR.pack(b"RVS1", 5, 0, 72.0, 28.0, 18.0, 0.0, *range(60)), 5)
    with pytest.raises(ValueError):
        lab.decode_sensor(
            lab.SENSOR.pack(b"RVS1", 5, 1, 72.0, 28.0, 18.0, 0.0, *([float("nan")] * 60)), 5
        )
