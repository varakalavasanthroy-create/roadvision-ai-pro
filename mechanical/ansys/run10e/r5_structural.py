"""Native two-mesh R5 screening of the D5 insert and polymer bearing seat."""

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e import export_screening_mesh, full_screening
from mechanical.ansys.run10e.common import PHYSICAL, ROOT, sha, write
from mechanical.ansys.run10e.r3_structural import load_steps

KEY = "D5_KEYED_QUICK_RELEASE"
HOUSING = "IP67_HOUSING_PROPOSAL"
LEVELS_MM = {"medium": 1.8, "fine": 1.25}
SEAT_BOUNDS_MM = ((34, 81), (19, 51), (4, 8))


def read(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_bytes())
    return data


def seat_macro(component: str, step: int, case: str) -> str:
    rows = ["/POST1", f"SET,{step},1", "CSYS,0", f"CMSEL,S,{component}"]
    rows.extend(f"ESEL,R,CENT,{axis},{lo/1000},{hi/1000}"
                for axis, (lo, hi) in zip("XYZ", SEAT_BOUNDS_MM, strict=True))
    rows.extend(["*GET,rvne,ELEM,0,COUNT", "ETABLE,ERAS", "ETABLE,rvseat,S,EQV,MAX", "ESORT,ETAB,rvseat,0",
                 "*GET,rvpeak,SORT,0,MAX", "EUSORT", f"*CFOPEN,{case}_seat,csv", "*VWRITE",
                 "('elements,peak_eqv_pa')", "*VWRITE,rvne,rvpeak", "(F10.0,',',E22.14)",
                 "*CFCLOS", "ALLSEL,ALL", "FINISH"])
    return "\n".join(rows) + "\n"


def records(path: Path) -> list[dict[str, float]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return [{key: float(value) for key, value in row.items()} for row in csv.DictReader(stream)]


def run_level(cad: Path, work: Path, level: str) -> dict[str, Any]:
    mesh, solution = work / "mesh", work / "solution"
    if not mesh.exists():
        export_screening_mesh.main(cad, "pod", mesh, refine_mm=LEVELS_MM[level], r5=True)
    receipt = read(mesh / "result.json")
    native_mesh = receipt["native_export"]
    if (receipt["cad_sha256"] != sha(cad) or native_mesh["status"] != "NATIVE_MESH_EXPORT_COMPLETED"
            or read(mesh / "config.json")["refine_mm"] != LEVELS_MM[level]):
        raise ValueError(f"Native {level} mesh did not match the R5 CAD or named contact requirements")
    solution.mkdir()
    meta = full_screening.setup(mesh, solution, "pod", r3=True, r5=True)
    deck, cases = load_steps(meta["materials"])
    deck = deck.replace("EQSLV,SPARSE", "EQSLV,SPARSE\nBCSOPTION,,OUTOFCORE,0,PERFORMANCE", 1)
    deck = deck.replace("OUTRES,ALL,ALL", "OUTRES,ALL,NONE\nOUTRES,NSOL,ALL\nOUTRES,STRS,ALL", 1)
    materials = {row["name"]: row for row in meta["materials"]}
    housing, key = materials[HOUSING], materials[KEY]
    for index, case in enumerate(cases, 1):
        deck += seat_macro(f"RVE{housing['body_id']:03d}", index, case)
    native = full_screening.execute(solution, "r5screen", deck)
    output = {}
    for case in cases:
        body_path, seat_path = solution / f"{case}.csv", solution / f"{case}_seat.csv"
        bodies = {int(row["body_id"]): row for row in records(body_path)}
        if len(bodies) != meta["bodies"]:
            raise ValueError(f"Incomplete native case CSV: {body_path}")
        seat, = records(seat_path)
        peaks = {"key": bodies[key["body_id"]]["peak_eqv_pa"], "bearing_seat": seat["peak_eqv_pa"],
                 "whole_housing": bodies[housing["body_id"]]["peak_eqv_pa"]}
        if seat["elements"] <= 0 or any(not math.isfinite(stress) or stress <= 0 for stress in peaks.values()):
            raise ValueError(f"Missing finite native insert or seat stresses in {case}")
        allowables = {"key": key["candidate_yield_pa"], "bearing_seat": housing["candidate_yield_pa"],
                      "whole_housing": housing["candidate_yield_pa"]}
        output[case] = {"peak_pa": peaks, "candidate_fos": {name: allowables[name]/stress for name, stress in peaks.items()},
                        "seat_elements": int(seat["elements"]), "body_csv_sha256": sha(body_path), "seat_csv_sha256": sha(seat_path)}
    return {"elements": meta["elements"], "nodes": meta["nodes"], "local_size_mm": LEVELS_MM[level],
            "native": native, "cases": output, "support_patches": meta["distributed_support_patches"],
            "insert_contact": meta["d5_insert_contact"], "materials": {KEY: key, HOUSING: housing},
            "mesh_sha256": meta["mesh_sha256"], "body_map_sha256": meta["body_map_sha256"],
            "work_local_only": solution.relative_to(ROOT).as_posix(), "result_sha256": sha(solution / "r5screen.rst")}


def summary(densities: dict[str, Any]) -> dict[str, Any]:
    regions = ("key", "bearing_seat", "whole_housing")
    medium, fine = (densities[level] for level in LEVELS_MM)
    if fine["elements"] <= medium["elements"] or set(medium["cases"]) != set(fine["cases"]):
        raise ValueError("Expected a genuine refinement with the same six load cases")
    minima = {level: {region: min(case["candidate_fos"][region] for case in mesh["cases"].values())
                      for region in regions} for level, mesh in densities.items()}
    maxima = {level: {region: max(case["peak_pa"][region] for case in mesh["cases"].values())
                      for region in regions} for level, mesh in densities.items()}
    deltas = {region: 100 * abs(maxima["fine"][region] / maxima["medium"][region] - 1) for region in regions}
    criteria = {region: {"both_fos_ge_2": all(mesh[region] >= 2 for mesh in minima.values()),
                         "peak_delta_lt_5_pct": deltas[region] < 5} for region in regions}
    return {"min_fos": minima, "max_stress_pa": maxima, "peak_refinement_change_pct": deltas, "criteria": criteria,
            "d5_retention_screen_pass": all(all(criteria[name].values()) for name in ("key", "bearing_seat"))}


def run(cad: Path, work: Path, output: Path) -> None:
    report: dict[str, Any] = {"status": "IN_PROGRESS", "requirements_status": "OPEN_MODEL_SCOPE",
                              "cad_sha256": sha(cad), "densities": {}, "physical_gates": PHYSICAL,
                              "scope": "Full-assembly signed 30 g static equivalents, gravity, inherited drag and nominal preload",
                              "seat_bounds_mm": dict(zip("xyz", SEAT_BOUNDS_MM, strict=True))}
    try:
        for level in LEVELS_MM:
            report["active_density"] = level
            write(output, report)
            report["densities"][level] = run_level(cad, work / level, level)
        report.update(status="NATIVE_SCREEN_COMPLETED", **summary(report["densities"]))
    except Exception as error:
        report.update(status="NATIVE_SCREEN_FAILED", blocker=f"{type(error).__name__}: {error}")
        raise
    finally:
        write(output, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cad", "work", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    run(args.cad.resolve(), args.work.resolve(), args.out.resolve())
