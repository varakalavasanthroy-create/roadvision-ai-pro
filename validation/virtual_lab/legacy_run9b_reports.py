"""Frozen Run 9B archive readers, separate from current native release gates.

Fusion authentication remains historical evidence. Current CAD acceptance uses
SpaceClaim in test_release_acceptance.py; no archive result is promoted here.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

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
