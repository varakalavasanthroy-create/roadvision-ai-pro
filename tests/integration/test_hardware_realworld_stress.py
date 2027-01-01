"""Indian road formats and fault injection only. No real data, RF or GPU needed."""

import json
import subprocess
import sys
from typing import Any

import pytest

from pod.bench.edge import RT, YOLO


@pytest.fixture(scope="module")
def measured() -> dict[str, dict[str, Any]]:
    # Run the bench CLI once, outside the test runner's heap and plugins.
    # Preserve every wall-clock observation, including the slowest packet.
    raw = subprocess.check_output([sys.executable, "-m", "scripts.hardware.stress"], timeout=180)
    reports = json.loads(raw)
    assert [r["model"] for r in reports] == [YOLO, RT]
    return {r["model"]: r for r in reports}


@pytest.mark.parametrize("model,n", [(YOLO, 1344), (RT, 1360)])
def test_monsoon_overlapping_faults(
    model: str, n: int, measured: dict[str, dict[str, Any]]
) -> None:
    report = measured[model]
    assert report["status"] == "PHYSICAL_GATE_OPEN"
    assert report["frames"] == report["c_ticks"] == n and report["packets"] > 500
    assert report["first_confirmation_us"] == 50000
    assert 0 < report["modeled_packet_p95_us"] <= report["modeled_packet_max_us"] < 10000
    assert report["host_packet_over_10ms"] == 0, report
    assert 0 < report["host_packet_p95_us"] <= report["host_packet_max_us"] < 10000
    assert (
        report["resynced"] == sum(i % 17 == 7 for i in range(n)) and report["dropped_camera"] >= 50
    )
    assert report["thermal"] == "off" and 0 < report["modeled_c_watchdog_us"] <= 8000
    assert 0 < report["modeled_thermal_us"] <= 8000
    counts = report["counts"]
    assert counts["combined_thermal_veto"] == 1
    assert counts["checked_strokes"] > 0
    assert counts["glare_only_frames"] >= 80 and not counts["unconfirmed"]
    assert counts["visible"] >= 400 and not counts["foveal"]
    assert all(counts[k] > 0 for k in ("failover", "wet", "holdover", "shock", "denied"))
    assert set(report["labels"]) == {"pedestrian", "2w_3w", "animal_cattle_dog"}
