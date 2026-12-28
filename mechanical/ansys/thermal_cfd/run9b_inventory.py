"""Reproducible desktop preflight; absence never becomes solver verification."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
ANSYS_ROOT = Path(r"C:\Program Files\ANSYS Inc\v261")
FUSION_ROOT = Path.home() / "AppData/Local/Autodesk/webdeploy/production"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf8")


def file_version(path: Path) -> str | None:
    if not path.is_file():
        return None
    escaped = str(path).replace("'", "''")
    result = subprocess.run([
        "powershell", "-NoProfile", "-Command",
        f"(Get-Item -LiteralPath '{escaped}').VersionInfo.ProductVersion",
    ], capture_output=True, text=True, check=True)
    return result.stdout.strip() or None


def main() -> None:
    fluent = ANSYS_ROOT / "fluent/ntbin/win64/fluent.exe"
    mapdl = ANSYS_ROOT / "ansys/bin/winx64/ANSYS261.exe"
    fusion = sorted(FUSION_ROOT.glob("*/Fusion360.exe"))
    search_roots = [
        Path("C:/Program Files/ANSYS Inc"), Path("C:/Program Files (x86)/AnsysEM"),
        Path("C:/Program Files/AnsysEM"), Path("D:/Ansys"),
    ]
    hfss = [p for root in search_roots if root.exists() for p in root.rglob("ansysedt.exe")]
    summary_path = ROOT / "mechanical/ansys/structural_fea/outputs/mapdl_fea_summary.json"
    native = json.loads(summary_path.read_text("utf8")) if summary_path.exists() else {}
    inventory: dict[str, Any] = {
        "schema_version": 1,
        "probed_utc": datetime.now(UTC).isoformat(),
        "repository": "https://github.com/varakalavasanthroy-create/roadvision-ai-pro.git",
        "branch": subprocess.check_output(
            ["git", "branch", "--show-current"], cwd=ROOT, text=True,
        ).strip(),
        "base_origin_main_commit": subprocess.check_output(
            ["git", "rev-parse", "origin/main"], cwd=ROOT, text=True,
        ).strip(),
        "software": {
            "fluent": {
                "installed": fluent.is_file(), "executable": str(fluent),
                "version": file_version(fluent),
                "build": (ANSYS_ROOT / "fluent/FLUENT.Build.win64").read_text().splitlines()[0],
                "run_status": "BLOCKED_MISSING_INPUT",
                "reason": "glasses_cht.cas.h5 is absent; template has no mesh or zone bindings",
            },
            "mapdl": {
                "installed": mapdl.is_file(), "executable": str(mapdl),
                "version": native.get("software_version"),
                "run_status": native.get("status", "NOT_RUN"),
                "requirements_status": native.get("requirements_status", "NOT_RUN"),
                "license_product": "Ansys Mechanical Enterprise Academic Research",
            },
            "hfss": {
                "installed": bool(hfss), "executables": [str(p) for p in hfss],
                "version": file_version(hfss[0]) if hfss else None,
                "searched_roots": [str(r) for r in search_roots],
                "run_status": "BLOCKED_SOLVER_UNAVAILABLE" if not hfss else "NOT_RUN",
                "reason": "No AEDT executable found; fluid/structures media is not HFSS",
            },
            "fusion360": {
                "installed": bool(fusion), "executables": [str(p) for p in fusion],
                "version": file_version(fusion[0]) if fusion else None,
                "run_status": "BLOCKED_AUTHENTICATION",
                "reason": "Fusion sign-in UI observed; user cannot sign in in this session",
            },
        },
        "ansys_environment_roots": {
            key: {"path": value, "exists": Path(value).exists()}
            for key, value in os.environ.items() if key.startswith(("AWP_ROOT", "ANSYS"))
            and key.endswith(("_DIR", "251", "261"))
        },
        "physical_gates": {
            key: "PHYSICAL_GATE_OPEN" for key in ("hardware", "EMC", "optical_lab", "BIS_WPC")
        },
    }
    dump(ROOT / "mechanical/ansys/college_desktop_solver_inventory.json", inventory)
    out = ROOT / "mechanical/ansys/thermal_cfd/outputs"
    thermal = {
        "schema_version": 1,
        "status": "BLOCKED_MISSING_INPUT",
        "requirements_status": "OPEN",
        "software_version": file_version(fluent),
        "native_run_attempted": False,
        "ambient_c": 38.0, "requested_power_range_w": [0.50, 0.65],
        "materials": ["AZ91D brow spreader", "TR90 rear temple sleeves"],
        "T_skin_max_c": None, "T_brow_max_c": None,
        "margin_below_43_c": None, "converged": None,
        "run8_analytical_bound_c": 41.0, "native_minus_run8_bound_c": None,
        "analytical_screen_only": [
            {"power_w": p, "upper_c_including_uncertainty": round(38 + p * 4.8 + 0.3, 6),
             "status": "SCREENING_ONLY", "threshold_pass": 38 + p * 4.8 + 0.3 <= 41.0 + 1e-9}
            for p in (0.5, 0.5625, 0.65)
        ],
        "blockers": [
            "The referenced glasses_cht.cas.h5 is not in this clone.",
            "coupon.geo is a Gmsh coupon, not a prepared Fluent CHT case or glasses assembly.",
            "Journal requires case zone/material/UDF bindings and convergence monitoring.",
            "No converged residual history or native surface temperature field is available.",
        ],
        "input_sha256": {
            name: digest(ROOT / "mechanical/ansys/thermal_cfd" / name)
            for name in ("glasses_thermal_fluent.jou", "thermal_profiles.c",
                         "thermal_boundary_conditions.yaml", "coupon.geo")
        },
        "physical_gates": inventory["physical_gates"],
    }
    dump(out / "fluent_thermal_summary.json", thermal)
    with (out / "fluent_residuals.csv").open("w", newline="", encoding="ascii") as handle:
        csv.writer(handle).writerow([
            "case_id", "iteration", "continuity", "x_velocity", "y_velocity", "z_velocity", "energy",
        ])
    fusion_report = {
        "schema_version": 1, "status": "BLOCKED_AUTHENTICATION", "requirements_status": "OPEN",
        "software_version": inventory["software"]["fusion360"]["version"],
        "native_run_attempted": False,
        "geometry_built": False,
        "glasses": {"mass_g": None, "rear_fraction": None, "center_of_mass_mm": None,
                    "openscad_reference_mass_g": 38.505, "analytical_reference_rear_pct": 51.19},
        "pod": {"mass_g": None, "bounding_box_mm": None, "radome_wall_mm": None,
                "openscad_reference_mass_g": 302.829,
                "ip67_gasket_and_d5_clearance_verified": None},
        "radome_optimization_applied": False,
        "blockers": [
            "Fusion opened at Autodesk sign-in; user confirmed sign-in unavailable.",
            "Existing builder scripts have not executed and no native CAD properties exist.",
            "No HFSS optimum exists to propagate into the pod geometry.",
        ],
        "physical_gates": inventory["physical_gates"],
    }
    dump(ROOT / "mechanical/cad/fusion360/outputs/fusion360_mass_cog_report.json", fusion_report)
    print(json.dumps(inventory, indent=2))


if __name__ == "__main__":
    main()
