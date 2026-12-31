"""Verify reproducible screens and explicitly retain the negative stopping-distance result."""

import io
import json
import shutil
import subprocess
from collections import Counter
from copy import copy
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from mechanical.ansys.rf_hfss_openems.coated_window import COAT, oblique
from pod.bench.sensors import ImuMonitor
from virtual_gates import BADGE
from virtual_gates import gate1v_optics_heat as heat
from virtual_gates import gate2v_pod_radio as radio
from virtual_gates import gate3v_human_factors as pilot
from virtual_gates import gate4v_arai_track as track
from virtual_gates import gate5v_shadow_fleet as fleet
from virtual_gates.__main__ import evaluate


@pytest.fixture(scope="module")
def evidence(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    out = tmp_path_factory.mktemp("twin") / "evidence"
    report = evaluate(out)
    assert report["badge"] == BADGE and report["link"]["count"] == 1000
    assert report["failed"] == ["4V.stopping_margin", "4V.default_early_margin"]
    with pytest.raises(FileExistsError):
        evaluate(out)
    metrics: dict[str, Any] = json.loads((out / "metrics.json").read_bytes())
    assert all(r["badge"] == BADGE for r in metrics["gates"].values())
    metrics["telemetry"] = out / "shadow.jsonl"
    return metrics


def test_nominal_contact_and_hot_veto(evidence: dict[str, Any]) -> None:
    item = evidence["gates"]["1V"]
    m = item["metrics"]
    assert item["passed"] and 38 < m["nominal_upper_c"] <= 41.1
    assert len(m["regulated"]) == len(m["full_power_stress"]) == 12
    assert all(row["final_w"] == 0 for row in m["regulated"] if row["cabin_c"] > 38)
    assert m["full_power_stress"][-1]["contact_peak_c"] > 43
    assert m["ladder"] == ["normal", "dim", "audio", "off", "off"]
    refined = heat.transient(38, 1000, regulated=False, dt=0.125)
    assert refined["upper_c"] == pytest.approx(m["nominal_upper_c"], abs=0.01)


def test_cutoff_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda tool: None)
    r = heat.cutoff()
    assert r["spice_ms"] is None and 0 < r["rc_ms"] < r["worst_ms"] <= 8


def test_bad_spice_output_fails_instead_of_falling_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda tool: "ngspice")
    monkeypatch.setattr(
        subprocess, "run", lambda *args, **kwargs: SimpleNamespace(stdout="cutoff = 0.015")
    )
    with pytest.raises(ValueError, match="differs"):
        heat.cutoff()


def test_night_layout_bounds() -> None:
    o = heat.optics()
    assert o["layouts"] == 30 and o["foveal_px"] == 0 and o["min_weber"] >= 1
    assert 6 <= o["inner_deg"] <= o["outer_deg"] <= 10 and o["vlt"] >= 0.85


def test_power_screen_and_headroom(evidence: dict[str, Any]) -> None:
    c = evidence["gates"]["2V"]["metrics"]["carrier"]
    assert c["matched_refs"] == 34 and c["arrays"] == 10 and c["reviewed_codes"] == 25
    with pytest.raises(ValueError, match="lacks matching"):
        radio.check_sources(
            {"unverified"}, Path(__file__).resolve().parents[1] / "docs/ARCH_C_REVIEW_SOURCES.json"
        )
    assert min(c["margin_pct"].values()) >= 25
    assert all(p["bus_v"] < p["clamp_v"] < 60 and p["energy_j"] > 0 for p in c["pulses"])
    assert radio.surge(24, 174, 0.5, 350, 125)["peak_a"] > 95


def test_firmware_ticks(evidence: dict[str, Any]) -> None:
    fw = evidence["gates"]["2V"]["metrics"]["firmware"][0]
    assert fw["passed"] and fw["target"] == "host C11"
    ticks = {t["us"]: t for t in fw["ticks"]}
    assert not ticks[200000]["accepted"] and ticks[240000]["accepted"]
    assert ticks[390000]["enabled"] and not ticks[391000]["mask"]
    assert ticks[400000]["enabled"] and not ticks[440000]["enabled"]


def test_oblique_monsoon_sweep(evidence: dict[str, Any]) -> None:
    m = evidence["gates"]["2V"]["metrics"]
    assert m["hef"] == "BLOCKED_SDK_UNAVAILABLE" and m["projection"] == [368, 320]
    sweep = m["wet"]
    assert len(sweep["cases"]) == 90 and sweep["points"] == 7290
    assert sweep["peak_db"] > sweep["min_excess_db"] > 2
    assert all(row["withdraw"] for row in sweep["cases"])
    with pytest.raises(ValueError):
        oblique(30, "TE", COAT, film=0.51)
    with pytest.raises(ValueError):
        oblique(30, "TE", COAT, deposit="unknown")


def test_carla_restore_on_abort() -> None:
    class World:
        settings = SimpleNamespace(synchronous_mode=False, fixed_delta_seconds=None)
        weather = SimpleNamespace(precipitation=0)

        def get_settings(self) -> SimpleNamespace:
            return copy(self.settings)

        def get_weather(self) -> SimpleNamespace:
            return copy(self.weather)

        def apply_settings(self, s: SimpleNamespace) -> None:
            self.settings = s

        def set_weather(self, w: SimpleNamespace) -> None:
            self.weather = w

    world = World()
    with pytest.raises(RuntimeError):
        with pilot.carla_trial(world, "monsoon"):
            assert (
                world.settings.fixed_delta_seconds == 0.025 and world.weather.precipitation == 100
            )
            raise RuntimeError
    assert world.weather.precipitation == 0 and not world.settings.synchronous_mode


def test_pilot_logger_and_veto(evidence: dict[str, Any]) -> None:
    p = evidence["gates"]["3V"]["metrics"]
    assert p["participants"] == 0 and len(p["synthetic_events"]) == 160
    log = io.StringIO()
    with pytest.raises(PermissionError):
        pilot.reaction(log, 1, 1, 1, 2, simulated=False, licensed=True)
    with pytest.raises(ValueError):
        pilot.reaction(log, 1, 1, 5, 4, simulated=True)
    assert pilot.reaction(log, 1, 1, 10, None, simulated=True) is None
    assert json.loads(log.getvalue())["reaction_ms"] is None
    assert "POTHOLE" in pilot.trial("clear", 45)["glyphs"]
    assert "POTHOLE" not in pilot.trial("clear", 45.01)["glyphs"]
    assert "POTHOLE" not in pilot.trial("monsoon", 35)["glyphs"]
    assert "VISION LIMITED" in pilot.trial("dense_fog", 35)["glyphs"]


def test_track_cannot_meet_braking_margin(evidence: dict[str, Any]) -> None:
    gate = evidence["gates"]["4V"]
    m = gate["metrics"]
    assert not gate["passed"] and m["lock_ms"] == 50 and m["ttc_ms"] == [3550, 3525, 3500]
    assert m["margin_m"] == pytest.approx(-51.27, abs=0.01)
    assert (
        m["default_150m"]["first"]["range_m"]
        < m["ssd_m"]
        < m["experimental_7s"]["first"]["range_m"]
    )
    assert m["pedestrian"]["unconfirmed"] == 0 and m["cut_in"]["first"]["lateral_m"] <= 1.5
    assert all(case["first"]["ttc_ms"] <= 2000 for case in m["unlit"])
    assert track.encounter("outside", 30, 12, lateral=3)["first"] is None


def test_imu_return_does_not_falsely_isolate_constant_healthy_peer() -> None:
    monitor = ImuMonitor()
    for i in range(20):
        sample = fleet.motion(i, 1)
        monitor.update((None if 9 <= i < 12 else sample, sample), i)
    assert monitor.failed is None


def test_10k_fleet_recount(evidence: dict[str, Any]) -> None:
    m = evidence["gates"]["5V"]["metrics"]
    assert m["km"] == 10000 and m["crashes"] == 0 and not m["hud_enabled"]
    events: Counter[str] = Counter()
    recovered: Counter[str] = Counter()
    missed = false = hits = 0
    with evidence["telemetry"].open(encoding="utf8") as stream:
        for i, line in enumerate(stream, 1):
            row = json.loads(line)
            assert row["km"] == i and len(row["frames"]) == 3 and row["badge"] == BADGE
            assert not any(f["fcw"] for f in row["frames"][:2])
            fired = any(f["fcw"] for f in row["frames"])
            events.update(row["events"])
            recovered.update(k for k, v in row["recovered"].items() if v)
            false += int(fired and not row["truth"])
            missed += int(not fired and row["truth"])
            hits += int(fired and row["truth"])
    assert i == 10000 and hits > 0 and missed == m["missed"] > 0
    assert events == recovered == m["events"] and set(events) == set(fleet.RATES)
    assert false / 100 == m["false_per_100km"] < 1 and m["recovery_pct"] == 100
