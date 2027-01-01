"""Run 8 follow-up. Offline controls and analytical source reconciliation only."""

import json
from pathlib import Path

import numpy as np
import pytest
import yaml

from pod.dual_imu_decoupler import clocked_rate_hz, retime_imu
from pod.silicon import BASELINES
from simulation.scenarios.scenario_runner import (
    LIBRARY,
    braking_friction,
    hydroplaning_speed_kmh,
    nasa_reference_kmh,
    prepare,
)
from validation.eol.wpc_eta import FORM, template, validate

ROOT = Path(__file__).resolve().parents[1]


def test_wpc_schedule() -> None:
    source = json.loads(FORM.read_text("utf8"))
    text = (ROOT / "docs/REGULATORY_INDIA.md").read_text("utf8")
    for name, numbers in (("A", range(1, 5)), ("B", range(5, 21)), ("C", range(21, 31))):
        section = source["sections"][name]
        assert list(section["items"]) == [f"{n:02}" for n in numbers]
        for num, entry in section["items"].items():
            (line,) = [s for s in text.splitlines() if s.startswith(f"- [ ] {num} · ")]
            if num != "26":
                assert entry["label"] in line
            for part, title in entry.get("parts", {}).items():
                assert f"({part}) {title}" in line
    assert "Extended Reality Products → AR Glasses → AR Glasses" in text
    assert "Audio Glasses filing" in text
    assert "4,87,707" in (ROOT / "docs/STAGE_2_5_FEASIBILITY_REVIEW.md").read_text("utf8")
    assert [len(v) for v in template().values()] == [4, 19, 11, 3]


def test_wpc_missing_responses() -> None:
    record = template()
    with pytest.raises(ValueError):
        validate(record)
    for responses in record.values():
        for key in responses:
            responses[key] = "synthetic fixture"
    validate(record)
    for fields in record.values():
        for name in list(fields):
            response = fields.pop(name)
            with pytest.raises(ValueError):
                validate(record)
            fields[name] = " TBD "
            with pytest.raises(ValueError):
                validate(record)
            fields[name] = response
    with pytest.raises(ValueError):
        validate({**record, "approval": True})


def test_clocked_stream_retiming() -> None:
    cfg = BASELINES["icm42688p"]
    rate = clocked_rate_hz(cfg["ext_rtc_clk_khz"])
    assert rate == pytest.approx(204.8) and cfg["clkin_pin"] == 9
    assert rate * 125 / 128 == pytest.approx(200)
    assert clocked_rate_hz(32) == 200
    for bad in (30, 51, float("nan")):
        with pytest.raises(ValueError):
            clocked_rate_hz(bad)
    grid = np.arange(201) / 200
    for phase in (0, -0.0004):
        ticks = np.arange(207) / rate + phase
        readings = np.column_stack([np.sin(ticks * 2)] * 6)
        out = retime_imu(ticks, readings, grid)
        np.testing.assert_allclose(out[:, 2], np.sin(grid * 2), atol=1.3e-5)
        with pytest.raises(ValueError):
            retime_imu(ticks[1:], readings[1:], grid)
        with pytest.raises(ValueError):
            retime_imu(np.delete(ticks, 10), np.delete(readings, 10, axis=0), grid)
    model = json.loads((ROOT / "simulation/matlab/outputs/summary.json").read_text())
    assert model["fusion"]["clocked_odr_hz"] == pytest.approx(rate)


def test_physical_units_independent_of_early_warning() -> None:
    assert nasa_reference_kmh(32) == pytest.approx(94.22458, abs=1e-5)
    assert hydroplaning_speed_kmh(32) == pytest.approx(58.54844, abs=1e-5)
    with pytest.raises(ValueError):
        nasa_reference_kmh(0)
    model = json.loads((ROOT / "simulation/matlab/outputs/summary.json").read_text())
    assert model["fusion"]["nasa_reference_kmh"] == pytest.approx(nasa_reference_kmh(32))
    cases = yaml.safe_load(LIBRARY.read_text("utf8"))["compound"]
    for case in cases:
        if case.get("wet"):
            speed = case.get("speed", 60)
            assert case["nasa_reference_exceeded"] is (speed >= nasa_reference_kmh(32))
            assert case["hydroplaning_risk"] is (braking_friction(case, speed) == 0.32)
    wet = next(x for x in cases if x["id"] == "wet80")
    with pytest.raises(ValueError, match="NASA"):
        prepare({**wet, "nasa_reference_exceeded": True}, "nominal", 40)


def test_datasheet_interpretation() -> None:
    gnss = BASELINES["max_m10s"]
    assert gnss["internal_safeboot_series_ohm"] == 1000 and gnss["safeboot_pin"] == 18
    assert gnss["reacquisition_sens_dbm"] == -160
    assert gnss["default_gps_galileo_bds_b1i_nav_hz"] == [3, 12]
    radar = BASELINES["awr2944"]
    assert radar["average_integrated"] and not radar["peak_integrated"]
    rules = (ROOT / "hardware/kicad/pod_awr2944_ro4350b/pod_awr2944_ro4350b.kicad_dru").read_text()
    assert "0.65 mm pitch" in rules and "intersectsCourtyard('U2')" in rules


def test_delivery_inventory() -> None:
    audit = json.loads((ROOT / "docs/evidence_register_v2.json").read_text("utf8"))
    locks, delivery = audit["source_locks"], audit["delivery"]
    assert len(set(locks.values())) == 39 and locks.keys() == audit["card_targets"].keys()
    assert (
        delivery["drive_inventory"]
        == delivery["drive_unique_pdf"] + len(delivery["duplicates_trashed"]) + 1
        == 39
    )
    assert delivery["additional_local_pdf"] == 3
    assert locks["PAPER-009"] == delivery["duplicate_sha256"]
    archive = delivery["dataset_archive"]
    assert archive["included_in_corpus"] is False and archive["drive_sha256"] not in locks.values()
    manifest = json.loads((ROOT / "docs/DATA_PROVENANCE_MANIFEST.json").read_bytes())
    metadata = manifest["quarantine_metadata"]
    assert metadata["archive"] == archive["name"]
    assert metadata["drive_bytes"] == archive["bytes"] == 13_267_425_313
    assert metadata["included_in_corpus"] is False
    for key, value in archive["external_record"].items():
        assert metadata[key] == value
    assert metadata["file"]["bytes"] == 13_264_172_619
    assert metadata["file"]["local_sha256"] is None
    assert metadata["datacite_license"] == "CC-BY-4.0"
    assert metadata["disposition"] == "QUARANTINE" and metadata["rule"] == "IP-011"
    india = metadata["india"]
    assert india["train"] + india["test"] == india["images"] == 9665
    assert sum(india["train_labels"].values()) == 6831
    assert "/datasets/rnd_sandbox/" in (ROOT / ".gitignore").read_text().splitlines()
    assert "/datasets/rnd_sandbox/" not in (ROOT / "docs/RTM_V2.csv").read_text("utf8")
