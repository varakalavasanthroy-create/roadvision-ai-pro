"""Prepare an HFSS-only experiment grid; never synthesize native S-parameters."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent


def prepare() -> dict[str, Any]:
    out = ROOT / "outputs"
    out.mkdir(parents=True, exist_ok=True)
    inventory = json.loads((ROOT.parent / "college_desktop_solver_inventory.json").read_text("utf8"))
    solver = inventory["software"]["hfss"]
    params = yaml.safe_load((ROOT / "hfss_radome_params.yaml").read_text("utf8"))
    report: dict[str, Any] = {
        "schema_version": 1,
        "status": solver["run_status"], "requirements_status": "OPEN",
        "software_version": solver["version"], "native_run_attempted": False,
        "native_samples_count": 0,
        "launcher_attempted": True,
        "launcher_blocker": "Missing licensed college installation of ansysedt.exe. Supply -Exe with the full path.",
        "current_repository_tem_candidate": {
            "t_wall_mm": params["t_wall_opt_mm"], "d_gap_mm": params["d_gap_opt_mm"],
            "source": "hfss_radome_params.yaml; inherited openEMS candidate, not an HFSS optimum",
            "hfss_verified": False,
        },
        "frequency_ghz": {"start": 77.0, "stop": 81.0, "proposed_step": 0.1},
        "dry_grid": {"wall_mm": [round(x / 10, 1) for x in range(8, 25)],
                     "gap_mm": [round(x / 10, 1) for x in range(12, 29)],
                     "planned_pairs": 289},
        "water_films_mm": [0.1, 0.2],
        "t_wall_opt_mm": None, "d_gap_opt_mm": None,
        "dry_worst_s11_db": None, "dry_worst_two_way_insertion_loss_db": None,
        "wet_worst_two_way_insertion_loss_db": None,
        "native_effective_average_eirp_dbm": None, "native_effective_peak_eirp_dbm": None,
        "requested_caps_dbm": {"average_strictly_below": 50.0, "peak_strictly_below": 55.0},
        "run8_baseline_average_eirp_dbm": 35.23,
        "baseline_average_headroom_db": 14.77,
        "peak_baseline_eirp_dbm": None,
        "eirp_status": "OPEN_INSTALLED_PATTERN_AND_PEAK_EVIDENCE",
        "run9a_context_user_supplied": {
            "software": "openEMS 0.37.0", "baseline_s11_db": -9.498,
            "baseline_two_way_insertion_loss_db": 1.690,
            "status": "FAIL_AT_77_78_GHZ", "independently_rerun_here": False,
        },
        "blockers": [
            "ANSYS AEDT/HFSS executable not found in the inventoried roots.",
            "hfss_radome_params.yaml describes a TEM slab fixture, not an AWR2944 patch/feed.",
            "Patch geometry, excitation and reviewed material dispersion are missing.",
            "Air-gap phase in a plane-wave slab is not patch-to-radome matching optimization.",
            "No native dry/wet solutions exist; no optimum or CAD synchronization is authorized by data.",
            "Average baseline alone cannot establish peak EIRP or installed antenna directivity.",
        ],
        "insertion_loss_definition": "S21_dB=20*log10(abs(S21)); two_way_loss_db=-2*S21_dB",
        "physical_gates": inventory["physical_gates"],
    }
    with (out / "hfss_s_params.csv").open("w", newline="", encoding="ascii") as handle:
        csv.writer(handle).writerow([
            "frequency_ghz", "t_wall_mm", "d_gap_mm", "water_film_mm", "s11_db", "s21_db",
            "two_way_insertion_loss_db", "status",
        ])
    with (out / "hfss_optimization_sweep.csv").open("w", newline="", encoding="ascii") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "t_wall_mm", "d_gap_mm", "dry_worst_s11_db", "dry_worst_two_way_insertion_loss_db",
            "status",
        ])
        for wall in report["dry_grid"]["wall_mm"]:
            for gap in report["dry_grid"]["gap_mm"]:
                writer.writerow([wall, gap, "", "", report["status"]])
    (out / "hfss_radome_summary.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8",
    )
    return report


if __name__ == "__main__":
    print(json.dumps(prepare(), indent=2))
