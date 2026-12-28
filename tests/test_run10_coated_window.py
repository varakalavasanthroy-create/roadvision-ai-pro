"""Independent checks for coated RF evidence and conditional drainage claims."""

import csv
import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from mechanical.ansys.rf_hfss_openems.awr2944_asa_radome_openems import BAND
from mechanical.ansys.rf_hfss_openems.coated_window import (
    CASES,
    COAT,
    FILMS,
    MESHES,
    REFINED,
    analyze,
    drainage,
    oblique,
    reference,
)
from mechanical.ansys.rf_hfss_openems.wet_radome import OUT, TUNED
from mechanical.ansys.rf_hfss_openems.window_tolerance import select


def recorded(prefix: str) -> dict[str, Any]:
    report: dict[str, Any] = json.loads((OUT / (prefix + ".json")).read_text("utf8"))
    return report


@pytest.mark.parametrize(
    ("prefix", "geometry"), [("openems_coated", TUNED), ("openems_drainage", REFINED)]
)
def test_native_coating_evidence(prefix: str, geometry: tuple[float, float]) -> None:
    report = recorded(prefix)
    assert report["version"] == "0.37.0" and report["status"] == "NATIVE_SOLVER_PASS"
    assert report["physical"] == "PHYSICAL_GATE_OPEN" and report["wet_qualification"] == "OPEN"
    assert report["gap_mm"] == 1.90 and report["coating"]["thickness_mm"] == 0.005
    assert (report["wall_mm"], report["liner_mm"]) == geometry
    assert report["frequencies_ghz"] == list(BAND)
    assert report["max_mesh_change_db"] <= 0.25 and report["max_analytic_error_db"] <= 0.1
    with (OUT / (prefix + ".csv")).open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 729
    reconstructed = {}
    for c, h in CASES:
        case = [row for row in rows if (float(row["coat_mm"]), float(row["film_mm"])) == (c, h)]
        assert [float(r["ghz"]) for r in case] == list(BAND)
        db = np.array([[float(row[k]) for row in case] for k in ("s11_db", "s21_db")])
        assert np.all(np.isfinite(db)) and np.all((10 ** (db / 10)).sum(axis=0) <= 1.0001)
        assert np.max(np.abs(reference(c, h, geometry) - db)) < 0.1
        assert np.allclose([float(r["two_way_db"]) for r in case], -2 * db[1])
        assert np.allclose([float(r["eirp_dbm"]) for r in case], 35.23 + db[1])
        reconstructed[c, h] = db
        if not h:
            assert db[0].max() <= -10 and (-2 * db[1]).max() <= 1.5 and (35.23 + db[1]).max() <= 50
        if c:
            assert report["coated_max_two_way_db"][str(h)] == pytest.approx((-2 * db[1]).max())
    for h in FILMS:
        differential = -2 * (reconstructed[COAT, h][1] - reconstructed[COAT, 0][1])
        assert report["worst_extra_loss_over_dry_db"][str(h)] == pytest.approx(differential.max())
    assert report["uncoated_control_db"] == pytest.approx(max(-2 * reconstructed[0, 0.2][1]))
    assert (OUT / (prefix + ".png")).read_bytes().startswith(b"\x89PNG")


def test_fixed_film_controls_and_conditional_targets() -> None:
    basic = recorded("openems_coated")
    candidate = recorded("openems_drainage")
    # The RF coating by itself has no demonstrated benefit on a continuous sheet.
    assert basic["uncoated_control_db"] == pytest.approx(20.763, abs=0.002)
    assert basic["coated_minus_control_db"] > 0
    assert candidate["coated_max_two_way_db"]["0.2"] > 20
    assert 0 < candidate["improvement_vs_run9_db"] < 0.1
    assert candidate["worst_extra_loss_over_dry_db"]["0.01"] < 2
    assert candidate["worst_extra_loss_over_dry_db"]["0.025"] > 2
    with (OUT / "openems_coated.csv").open(encoding="utf8") as f:
        control = [
            float(r["two_way_db"])
            for r in csv.DictReader(f)
            if float(r["film_mm"]) == 0.2 and not float(r["coat_mm"])
        ]
    with (OUT / "openems_drainage.csv").open(encoding="utf8") as f:
        new = [
            float(r["two_way_db"])
            for r in csv.DictReader(f)
            if float(r["film_mm"]) == 0.2 and float(r["coat_mm"]) == COAT
        ]
    assert len(control) == len(new) == 81 and min(np.subtract(control, new)) > 0


def test_angle_and_tolerance_screen() -> None:
    result = select()
    assert result["screened"] == 135 and result["dry_s11_max_db"] <= -10
    assert result["dry_loss_max_db"] <= 1.5 and not result["wide_qualified"]
    for pol in ("TE", "TM"):
        for film in (0.0, 0.2):
            assert np.allclose(oblique(0, pol, COAT, REFINED, film), reference(COAT, film, REFINED))
    grid = drainage(REFINED)
    assert len(grid["cases"]) == 12
    selected = grid["selection"]
    assert (selected["tilt_deg"], selected["contact_deg"]) == (15, 150)
    assert selected["drive_over_pinning"] > 1
    assert selected["estimated_sheet_mm"] > 0.05
    assert all(not case["feasible"] for case in grid["cases"] if case["tilt_deg"] >= 25)
    coupon = (
        Path(__file__).resolve().parents[1] / "mechanical/cad/opensource/run10_drainage_coupon.scad"
    ).read_text("utf8")
    assert all(
        x in coupon for x in ("wall = 1.4625;", "liner = 0.65;", "tilt = 15;", "coat = 0.005;")
    )


def test_bad_native_evidence_rejected() -> None:
    series = {(dz, c, h): reference(c, h) for dz, _ in MESHES for c, h in CASES}
    with pytest.raises(ValueError, match="incomplete"):
        analyze({})
    first = next(iter(series))
    series[first][0, 0] = np.nan
    with pytest.raises(ValueError, match="invalid"):
        analyze(series)
    series[first] = reference(0, 0)
    series[first][0, 0] -= 1
    with pytest.raises(ValueError, match="mesh"):
        analyze(series)
