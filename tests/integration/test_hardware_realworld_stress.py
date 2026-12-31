"""Indian road formats and fault injection only. No real data, RF or GPU needed."""

import asyncio

from scripts.hardware.stress import run


def test_monsoon_overlapping_faults() -> None:
    report = asyncio.run(run())
    assert report["status"] == "PHYSICAL_GATE_OPEN"
    assert report["frames"] == report["c_ticks"] == 1024 and report["packets"] > 500
    assert report["first_confirmation_us"] == 50000
    assert 0 < report["modeled_packet_p95_us"] <= report["modeled_packet_max_us"] < 10000
    assert 0 < report["host_packet_p95_us"] <= report["host_packet_max_us"] < 10000
    assert report["resynced"] == 60 and report["dropped_camera"] >= 50
    assert report["thermal"] == "off" and 0 < report["modeled_c_watchdog_us"] <= 8000
    counts = report["counts"]
    assert counts["checked_strokes"] > 0
    assert counts["glare_only_frames"] >= 80 and not counts["unconfirmed"]
    assert counts["visible"] >= 400 and not counts["foveal"]
    assert all(counts[k] > 0 for k in ("failover", "wet", "holdover", "shock", "denied"))
    assert set(report["labels"]) == {"pedestrian", "2w_3w", "animal_cattle_dog"}
