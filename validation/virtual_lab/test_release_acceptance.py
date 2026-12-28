"""Release-only suite. Run with python -m pytest validation/virtual_lab/test_release_acceptance.py."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

import pytest

BASE = Path(__file__).resolve().parents[2]
REPORTS = {
    "fluent": "mechanical/ansys/thermal_cfd/outputs/fluent_thermal_summary.json",
    "mapdl": "mechanical/ansys/structural_fea/outputs/mapdl_fea_summary.json",
    "hfss": "mechanical/ansys/rf_hfss_openems/outputs/hfss_radome_summary.json",
    "fusion360": "mechanical/cad/fusion360/outputs/fusion360_mass_cog_report.json",
}


def report(name: str) -> dict[str, Any]:
    result: dict[str, Any] = json.loads((BASE / REPORTS[name]).read_text("utf8"))
    return result


def finite(value: Any) -> bool:
    return isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value)


def require_number(data: dict[str, Any], key: str) -> float:
    assert finite(data.get(key)), f"Missing or nonfinite native metric: {key}"
    return float(data[key])


def require_native(data: dict[str, Any]) -> None:
    assert data["status"] == "NATIVE_SOLVER_PASS", f"Native execution: {data['status']}"
    assert data["software_version"], "Exact native software version is required"
    assert data["requirements_status"] == "PASS", (
        f"Architecture C acceptance: {data['requirements_status']}"
    )


def validate_fluent(data: dict[str, Any]) -> None:
    require_native(data)
    assert data["converged"] is True
    assert data["temperature_includes_uncertainty"] is True
    assert data["ambient_c"] == 38.0
    assert 38.0 <= require_number(data, "T_skin_max_c") <= 41.0
    assert require_number(data, "T_brow_max_c") >= 38.0
    assert require_number(data, "margin_below_43_c") >= 2.0
    assert math.isclose(data["margin_below_43_c"], 43 - data["T_skin_max_c"], abs_tol=1e-6)
    assert {0.5, 0.65} <= {r["power_w"] for r in data["cases"]}
    for row in data["cases"]:
        assert row["converged"] is True
        assert require_number(row, "T_skin_max_c") <= 41.0
    assert finite(data["native_minus_run8_bound_c"])


def validate_mapdl(data: dict[str, Any]) -> None:
    require_native(data)
    glasses = data["glasses"]
    assert glasses["zero_plastic_yielding_verified"] is True
    for key in (
        "max_clamp_force_n_per_temple",
        "tr90_peak_von_mises_pa",
        "az91d_peak_von_mises_pa",
        "peak_deflection_m",
        "first_unloaded_coupon_mode_hz",
    ):
        assert require_number(glasses, key) > 0
    assert require_number(data["mount"], "factor_of_safety_min") >= 2.0
    assert data["mount"]["no_permanent_deformation_verified"] is True
    assert data["mount"]["speed_kmh"] == 120.0


def validate_hfss(data: dict[str, Any], rows: list[dict[str, str]]) -> None:
    require_native(data)
    assert 0.8 <= require_number(data, "t_wall_opt_mm") <= 2.4
    assert 1.2 <= require_number(data, "d_gap_opt_mm") <= 2.8
    assert require_number(data, "native_effective_average_eirp_dbm") < 50.0
    assert require_number(data, "native_effective_peak_eirp_dbm") < 55.0
    assert require_number(data, "dry_worst_s11_db") <= -10.0
    assert 0 <= require_number(data, "dry_worst_two_way_insertion_loss_db") <= 1.5
    assert require_number(data, "wet_worst_two_way_insertion_loss_db") >= 0
    assert len(rows) == data["native_samples_count"] > 0
    for film in (0.0, 0.1, 0.2):
        samples = [r for r in rows if math.isclose(float(r["water_film_mm"]), film)]
        assert {round(float(r["frequency_ghz"]) * 10) for r in samples} == set(range(770, 811))
        assert len(samples) == 41, "Duplicate or missing frequency samples"
        for row in samples:
            assert row["status"] == "NATIVE_SOLVER_PASS"
            assert float(row["t_wall_mm"]) == data["t_wall_opt_mm"]
            assert float(row["d_gap_mm"]) == data["d_gap_opt_mm"]
            s11, s21, loss = map(
                float, (row["s11_db"], row["s21_db"], row["two_way_insertion_loss_db"])
            )
            assert all(map(math.isfinite, (s11, s21, loss)))
            assert s21 <= 0 and math.isclose(loss, -2 * s21, abs_tol=1e-6)
            if film == 0:
                assert s11 <= -10.0 and 0 <= loss <= 1.5


def validate_fusion(data: dict[str, Any]) -> None:
    require_native(data)
    assert data["geometry_built"] is True
    assert 0 < require_number(data["glasses"], "mass_g") <= 44.0
    assert 0.50 <= require_number(data["glasses"], "rear_fraction") <= 0.55
    assert 0 < require_number(data["pod"], "mass_g") <= 340.0
    envelope = data["pod"]["bounding_box_mm"]
    assert len(envelope) == 3
    assert all(finite(x) and 0 < x <= y for x, y in zip(envelope, [115, 68, 42], strict=True))
    assert data["pod"]["ip67_gasket_and_d5_clearance_verified"] is True


@pytest.mark.release_gate
@pytest.mark.parametrize("name", list(REPORTS))
def test_native_architecture_c_acceptance(name: str) -> None:
    """These are release gates: blocked evidence must fail, never skip or pass."""
    data = report(name)
    if name == "fluent":
        validate_fluent(data)
    elif name == "mapdl":
        validate_mapdl(data)
    elif name == "fusion360":
        validate_fusion(data)
    else:
        with (BASE / REPORTS[name]).with_name("hfss_s_params.csv").open(newline="") as handle:
            validate_hfss(data, list(csv.DictReader(handle)))
