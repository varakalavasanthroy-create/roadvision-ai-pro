"""Execute the inherited MAPDL coupons and export evidence without assembly claims."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
EXE = Path(r"C:\Program Files\ANSYS Inc\v261\ansys\bin\winx64\ANSYS261.exe")


def run_case(name: str, job: str) -> dict[str, Any]:
    """Keep native binaries and the full solver transcript in an ignored job folder."""
    source = ROOT / f"{name}.mac"
    work = ROOT / "outputs" / f"native_{job}"
    work.mkdir(parents=True, exist_ok=True)
    output = work / f"{job}.out"
    args = [
        str(EXE), "-b", "-smp", "-np", "2", "-dir", str(work),
        "-j", job, "-i", str(source), "-o", str(output),
    ]
    started = datetime.now(UTC).isoformat()
    result = subprocess.run(args, cwd=work, check=False, timeout=300, capture_output=True)
    transcript = output.read_text(errors="replace") if output.exists() else ""
    counts = re.search(r"NUMBER OF ERROR\s+MESSAGES ENCOUNTERED=\s*(\d+)", transcript)
    warnings = re.search(r"NUMBER OF WARNING MESSAGES ENCOUNTERED=\s*(\d+)", transcript)
    version = re.search(r"Release: (.*?)\s+Platform: WINDOWS x64", transcript)
    errors = int(counts[1]) if counts else None
    passed = result.returncode == 0 and errors == 0 and "RUN COMPLETED" in transcript
    return {
        "status": "NATIVE_SOLVER_PASS" if passed else "NATIVE_SOLVER_FAIL",
        "started_utc": started,
        "version": version[1].strip() if version else None,
        "license_product": "Ansys Mechanical Enterprise Academic Research"
        if "Ansys Mechanical Enterprise Academic Research" in transcript else None,
        "command": args,
        "exit_code": result.returncode,
        "error_count": errors,
        "warning_count": int(warnings[1]) if warnings else None,
        "input_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "transcript_sha256": hashlib.sha256(output.read_bytes()).hexdigest()
        if output.exists() else None,
        "transcript_local_only": str(output.relative_to(ROOT.parents[2])),
    }


def read_metrics(path: Path, fields: list[str]) -> list[dict[str, float]]:
    with path.open(newline="", encoding="ascii") as handle:
        return [dict(zip(fields, map(float, row), strict=True)) for row in csv.reader(handle)]


def write_metrics(path: Path, rows: list[dict[str, float]]) -> None:
    with path.open("w", newline="", encoding="ascii") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    out = ROOT / "outputs"
    fit_run = run_case("glasses_frame_fit_apdl", "fit")
    mount_run = run_case("pod_mount_120kmh_apdl", "mount")
    fit: list[dict[str, float]] = []
    mount: list[dict[str, float]] = []
    mode = None
    if fit_run["status"] == "NATIVE_SOLVER_PASS":
        fit = read_metrics(out / "native_fit/fit_metrics.csv", [
            "head_width_mm", "clamp_n", "nose_pad_pa", "peak_vm_pa", "peak_deflection_m",
        ])
        mode = read_metrics(out / "native_fit/fit_modal.csv", ["first_unloaded_coupon_mode_hz"])[
            0
        ]["first_unloaded_coupon_mode_hz"]
        write_metrics(out / "mapdl_fit_metrics.csv", fit)
        plots = sorted((out / "native_fit").glob("fit*.png"))
        if plots:
            shutil.copyfile(plots[-1], out / "glasses_von_mises.png")
    if mount_run["status"] == "NATIVE_SOLVER_PASS":
        mount = read_metrics(out / "native_mount/mount_metrics.csv", [
            "case_id", "path_id", "peak_vm_pa", "peak_deflection_m", "drag_n", "axial_n",
        ])
        write_metrics(out / "mapdl_mount_metrics.csv", mount)
        plots = sorted((out / "native_mount").glob("mount*.png"))
        if plots:
            shutil.copyfile(plots[-1], out / "pod_mount_120kmh_stress.png")
    report = {
        "schema_version": 1,
        "status": "NATIVE_SOLVER_PASS" if all(
            r["status"] == "NATIVE_SOLVER_PASS" for r in (fit_run, mount_run)
        ) else "NATIVE_SOLVER_FAIL",
        "requirements_status": "OPEN_MODEL_SCOPE",
        "native_execution_scope": "Inherited linear elastic beam and isolated lug coupons only",
        "software_version": fit_run["version"],
        "runs": {"glasses": fit_run, "mount": mount_run},
        "glasses": {
            "head_widths_mm": [r["head_width_mm"] for r in fit],
            "max_clamp_force_n_per_temple": max((r["clamp_n"] for r in fit), default=None),
            "tr90_peak_von_mises_pa": max((r["peak_vm_pa"] for r in fit), default=None),
            "az91d_peak_von_mises_pa": None,
            "peak_deflection_m": max((r["peak_deflection_m"] for r in fit), default=None),
            "first_unloaded_coupon_mode_hz": mode,
            "zero_plastic_yielding_verified": None,
            "cases": fit,
        },
        "mount": {
            "speed_kmh": 120.0,
            "independent_paths": ["key", "secondary_tether_lug"],
            "load_cases": ["aero", "aero_plus_equivalent_road_vibration", "aero_plus_drop"],
            "factor_of_safety_min": None,
            "no_permanent_deformation_verified": None,
            "cases": mount,
        },
        "limitations": [
            "AZ91D brow, hinges, joints and actual frame assembly are absent from the fit mesh.",
            "First mode belongs to the unloaded TR90 cantilever, not the complete glasses.",
            "Fit displacements reach 13 mm on a 120 mm beam; geometric nonlinearity is absent.",
            "No reviewed yield allowables or plastic material curves are supplied for either deck.",
            "Mount is isolated ideal fixed lugs; no mating mount, contacts, tether or fasteners.",
            "Road PSD and impact stop assumptions are inherited and unqualified.",
            "Linear elastic solution does not establish zero plasticity or permanent set.",
            "No FoS plot is emitted without reviewed material strength allowables.",
        ],
        "physical_gates": {
            name: "PHYSICAL_GATE_OPEN"
            for name in ("hardware", "EMC", "optical_lab", "BIS_WPC", "fit", "120kmh_retention")
        },
    }
    target = out / "mapdl_fea_summary.json"
    target.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
