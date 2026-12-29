"""Independent regressions for the virtual merge, including an unchanged wet control."""

import csv
import json
from typing import Any

import numpy as np
import pytest

from mechanical.ansys.rf_hfss_openems.awr2944_asa_radome_openems import BAND
from mechanical.ansys.rf_hfss_openems.wet_radome import (
    BASE,
    FILMS,
    OUT,
    TUNED,
    analytic,
    screen,
    summarize,
)
from validation.virtual_lab.cross_solver_correlation import (
    BLOCKED,
    OPEN,
    PASS,
    ROOT,
    build,
    load,
    validate,
)


def test_signed_virtual_snapshot() -> None:
    data = load()
    for path, expected in build(data).items():
        assert path.read_text("utf8") == expected, path
    register = json.loads((ROOT / "docs/evidence_register_v2.json").read_text("utf8"))[
        "run9_virtual"
    ]
    assert register["release"] == "BLOCKED" and set(register["physical_gates"].values()) == {OPEN}
    assert {"BIS CRS", "WPC ETA", "RF chamber", "Optical lab", "Hardware"} <= register[
        "physical_gates"
    ].keys()
    entries = {r["id"]: r for r in register["entries"]}
    assert {key for key, e in entries.items() if e["status"] == PASS} == {
        "R9-NGSPICE",
        "R9-OPENEMS",
        "R9-MATLAB",
        "R9-WET",
        "R9-ZEPHYR",
        "R9-KICAD",
        "R9-CARLA",
        "R9-OPENSCAD",
        "R9-MAPDL",
        "R9-FLUENT",
        "R9-SPACECLAIM",
    }
    assert entries["R9-MAPDL"]["requirements_status"] == "OPEN_MODEL_SCOPE"
    assert entries["R9-FLUENT"]["requirements_status"] == "OPEN_MODEL_SCOPE"
    assert entries["R9-SPACECLAIM"]["requirements_status"] == "PASS_MASS_BALANCE_ENVELOPE"
    assert "R9-FUSION360" not in entries
    assert set(register["release_decisions"]) == {"fluent", "mapdl", "hfss", "spaceclaim"}
    assert all(d["status"] == "BLOCKED" and d["blockers"] for d in register["release_decisions"].values())
    with (ROOT / "docs/RTM_V2.csv").open(encoding="utf8") as handle:
        matrix = {r["req_id"]: r for r in csv.DictReader(handle)}
    for key, entry in entries.items():
        for rid in entry["requirements"]:
            assert f"[{key}](evidence_register_v2.json)" in matrix[rid]["verification_method"]
            assert key + " " + entry["status"] in matrix[rid]["evidence_type"]
            assert OPEN in matrix[rid]["status"]


@pytest.mark.parametrize("key", list(BLOCKED))
def test_cannot_promote_college_blocker(key: str) -> None:
    data = load()
    data[key]["status"] = PASS
    with pytest.raises(ValueError, match=key):
        validate(data)


@pytest.mark.parametrize(
    ("key", "field", "wrong"),
    [
        ("mapdl", "requirements_status", "PASS"),
        ("mapdl", "physical_gates", {"hardware": "PASS"}),
        ("zephyr", "exit_code", 1),
        ("hfss", "native_samples_count", 41),
        ("fluent", "T_skin_max_c", 40.7),
        ("spaceclaim", "exit_code", 1),
        ("wet", "max_mesh_difference_db", float("nan")),
        ("wet", "reduction_of_max_db", 22.779),
    ],
)
def test_evidence_mutations_fail_closed(key: str, field: str, wrong: Any) -> None:
    data = load()
    data[key][field] = wrong
    with pytest.raises(ValueError):
        validate(data)


def test_fixed_water_film_and_dry_tradeoff() -> None:
    with (OUT / "openems_wet.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2 * 7 * 81 and 0.2 in FILMS
    measured = summarize(rows)
    assert measured["reduction_of_max_db"] == pytest.approx(2.016, abs=0.001)
    assert measured["min_improvement_db"] > 1.77
    assert measured["max_loss_db"]["matched"]["0.2"] > 20
    assert (
        measured["dry_max"]["control"]["two_way_db"]
        < measured["dry_max"]["matched"]["two_way_db"]
        <= 1.5
    )
    for label, pair in [("control", BASE), ("matched", TUNED)]:
        for film in FILMS:
            sample = [r for r in rows if r["model"] == label and float(r["film_mm"]) == film]
            assert [float(r["ghz"]) for r in sample] == list(BAND)
            sparams = np.array([[float(r["s11_db"]), float(r["s21_db"])] for r in sample])
            assert np.allclose(analytic(*pair, film).T, sparams, atol=0.1, rtol=0)
            assert np.all((10 ** (sparams / 10)).sum(axis=1) <= 1)
    bad = rows[0].copy()
    with pytest.raises(ValueError, match="Incomplete"):
        summarize(rows[1:])
    with pytest.raises(ValueError, match="duplicate"):
        summarize(rows + [bad])
    bad["s21_db"] = "nan"
    with pytest.raises(ValueError, match="Invalid"):
        summarize([bad] + rows[1:])


def test_wet_thickness_tolerance_corners() -> None:
    selected = screen()
    assert (selected["wall_mm"], selected["liner_mm"]) == TUNED
    assert selected["worst_corner_db"] < selected["bare_worst_corner_db"]
    for da in [-0.05, 0, 0.05]:
        for db in [-0.05, 0, 0.05]:
            pair = TUNED[0] + da, TUNED[1] + db
            assert sum(pair) <= 2.3
            r, t = analytic(*pair, 0)
            assert r.max() <= -10 and (-2 * t).max() <= 1.5
            assert (-2 * analytic(*pair, 0.2)[1]).max() <= selected["worst_corner_db"] + 1e-8
