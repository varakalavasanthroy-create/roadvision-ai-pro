import ast
import csv
import json
import math
from pathlib import Path

import numpy as np
import pytest

from mechanical.ansys.rf_hfss_openems.awr2944_asa_radome_openems import (
    BAND,
    CFG,
    GAPS,
    ROOT,
    WALLS,
    qualifies,
    responses,
    select,
    transfer,
)
from validation.virtual_lab.package_run9b import render_radome

OUT = ROOT / "outputs"


@pytest.mark.parametrize("film", [0.0, 0.2, 0.5, 1.0])
def test_passive_stack_and_wet_film(film: float) -> None:
    for f in CFG["frequency_ghz"]:
        r, t = transfer(f, film)
        assert 0 < abs(r) ** 2 + abs(t) ** 2 < 1
        if film:
            assert abs(t) < abs(transfer(f, 0)[1])


def test_mesh_refinement_and_targets(tmp_path: Path) -> None:
    coarse = responses(tmp_path, False, 0.0125)
    fine = responses(tmp_path, False, 0.00625)
    assert max(abs(fine[k] - v).max() for k, v in coarse.items()) < 0.25
    assert fine[0][0].max() <= -10 and (-2 * fine[0][1]).max() <= 1.5
    r, t = transfer(79, 0)
    assert np.allclose(fine[0][:, 2], 20 * np.log10(np.abs([r, t])), atol=0.02)
    assert 35.23 + fine[0][1].max() < 50


def test_original_failing_window_retained() -> None:
    with (OUT / "baseline_2mm/openems_s_params.csv").open() as f:
        dry = {float(r["ghz"]): r for r in csv.DictReader(f) if float(r["film_mm"]) == 0}
    assert float(dry[77]["s11_db"]) > -10
    for freq in (77, 78):
        assert float(dry[freq]["two_way_db"]) > 1.5
        assert -40 * math.log10(abs(transfer(freq, 0, 2.0)[1])) > 1.5


def test_native_sweep_has_complete_geometry_and_selection() -> None:
    result = json.loads((OUT / "openems_tuning.json").read_text())
    grid = result["geometry"]
    assert (result["engine"], result["version"]) == ("openEMS", "0.37.0")
    assert result["frequencies_ghz"] == list(BAND)
    assert len(grid) == 145 and len(GAPS) == 5 and len(WALLS) == 29
    assert (min(WALLS), max(WALLS), min(GAPS), max(GAPS)) == (0.9, 2.3, 1.2, 2.6)
    chosen = select(grid)
    assert chosen == result["selection"]
    assert chosen["t_wall_opt_mm"] == CFG["t_wall_opt_mm"] == CFG["asa"]["thickness_mm"]
    assert chosen["d_gap_opt_mm"] == CFG["d_gap_opt_mm"] == (min(GAPS) + max(GAPS)) / 2
    assert chosen["window_two_way_db"] <= 1.5 and chosen["window_s11_db"] <= -10
    # Varying the standoff must rotate the reflected field, not just relabel a row.
    phase = [r["phase_79_deg"] for r in grid if r["wall_mm"] == chosen["t_wall_opt_mm"]]
    assert len(phase) == len(GAPS) and np.ptp(phase) > 90
    with pytest.raises(ValueError, match="incomplete"):
        select(grid[:-1] + grid[:1])
    with pytest.raises(ValueError, match="no robust"):
        select([dict(row, two_way_max_db=1.51) for row in grid])


def test_native_dense_band_evidence() -> None:
    with (OUT / "openems_s_params.csv").open() as f:
        rows = list(csv.DictReader(f))
    films = {0, 0.2, 0.5, 1.0}
    assert len(rows) == 324
    assert {(float(r["ghz"]), float(r["film_mm"])) for r in rows} == {
        (77 + i / 20, film) for i in range(81) for film in films
    }
    dry = []
    for r in rows:
        assert float(r["wall_mm"]) == CFG["t_wall_opt_mm"]
        assert float(r["gap_mm"]) == CFG["d_gap_opt_mm"]
        s11, s21, loss, power = [
            float(r[k]) for k in ("s11_db", "s21_db", "two_way_db", "eirp_dbm")
        ]
        assert all(math.isfinite(v) for v in [s11, s21, loss, power])
        assert loss == pytest.approx(-2 * s21) and s21 < 0 and s11 < 0
        assert power == pytest.approx(35.23 + s21) and power <= 50
        if float(r["film_mm"]) == 0:
            dry.append((s11, loss, power))
            assert qualifies(s11, loss, power)
            assert abs(loss - 2 * float(r["analytic_db"])) < 0.05
        else:
            assert r["dry_loss_ok"] == ""
    report = json.loads((OUT / "openems_correlation.json").read_text())
    assert report["physical"] == "PHYSICAL_GATE_OPEN"
    assert report["dry_targets_met"] and report["status"] == "NATIVE_SOLVER_PASS"
    assert report["mesh_change_db"] <= 0.25
    assert report["frequency_ghz"] == list(BAND)
    assert report["dry_worst_s11_db"] == max(x[0] for x in dry)
    assert report["dry_max_two_way_db"] == max(x[1] for x in dry)
    assert report["max_effective_dbm"] == max(x[2] for x in dry)


def test_strict_screen_and_continuous_band_crosscheck() -> None:
    assert qualifies(-10, 1.5, 50)
    assert not qualifies(-9.999, 1.5, 50)
    assert not qualifies(-10, 1.501, 50)
    assert not qualifies(-10, 1.5, 50.001)
    assert not qualifies(-10, float("nan"), 50)
    for wall in (CFG["t_wall_opt_mm"] - 0.05, CFG["t_wall_opt_mm"], CFG["t_wall_opt_mm"] + 0.05):
        for mhz in range(77000, 81001):
            reflection, transmission = transfer(mhz / 1000, 0, wall)
            loss = -40 * math.log10(abs(transmission))
            assert qualifies(20 * math.log10(abs(reflection)), loss, 35.23 - loss / 2)


def test_desktop_geometry_matches_window() -> None:
    program = render_radome(ROOT / "hfss_radome_params.yaml")
    ast.parse(program)
    assert f"wall_mm = {CFG['t_wall_opt_mm']}" in program
    assert f"gap_mm = {CFG['d_gap_opt_mm']}" in program
    assert "front = plane_mm + gap_mm" in program and "back = front + wall_mm" in program
