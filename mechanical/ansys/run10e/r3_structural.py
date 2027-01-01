"""Run the R3 full-assembly static-equivalent mesh study in native MAPDL."""

import argparse
import csv
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e import export_screening_mesh, full_screening
from mechanical.ansys.run10e.common import PHYSICAL, ROOT, sha, write

DENSITIES = (("coarse", None), ("medium", 1.8), ("fine", 1.25))


def load_steps(materials: list[dict[str, Any]]) -> tuple[str, list[str]]:
    deck = ["RESUME,rvmodel,db", "/SOLU", "ANTYPE,STATIC", "NLGEOM,OFF", "EQSLV,SPARSE", "KBC,1", "OUTRES,ALL,ALL"]
    cases = []
    for axis, letter in enumerate("xyz"):
        for sign, label in ((1, "p"), (-1, "m")):
            acceleration = [0., 0., 9.80665]
            acceleration[axis] += sign*30*9.80665
            cases.append(f"screen_{letter}_{label}")
            deck += [f"TIME,{len(cases)}", "ACEL," + ",".join(f"{value:.12g}" for value in acceleration), "SOLVE"]
    for step, case in enumerate(cases, 1):
        deck.append(full_screening.post_macro(materials, case, step=step))
    return "\n".join(deck)+"\n", cases


def density(cad: Path, product: str, work: Path, sizing: float | None) -> dict[str, Any]:
    work.mkdir(parents=True, exist_ok=False)
    mesh, solution = work / "mesh", work / "solution"
    export_screening_mesh.main(cad, product, mesh, refine_mm=sizing)
    solution.mkdir()
    meta = full_screening.setup(mesh, solution, product, elastic_head=product == "glasses", r3=True)
    deck, names = load_steps(meta["materials"])
    native = full_screening.execute(solution, "r3screen", deck)
    bodies = {row["body_id"]: row["name"] for row in meta["materials"]}
    cases = {}
    for name in names:
        path = solution / f"{name}.csv"
        with path.open(newline="") as stream:
            rows = [{key: float(value) for key, value in record.items()} for record in csv.DictReader(stream)]
        if len(rows) != meta["bodies"] or any(row["peak_eqv_pa"] < 0 for row in rows):
            raise ValueError(f"Incomplete or invalid native result in {path}")
        ratios = sorted((row["candidate_yield_pa"]/row["peak_eqv_pa"], bodies[int(row["body_id"])])
                        for row in rows if row["candidate_yield_pa"] > 0 and row["peak_eqv_pa"] > 0)
        peak = max(row["peak_eqv_pa"] for row in rows)
        if not ratios or peak <= 0:
            raise ValueError(f"Missing loaded structural stresses in {path}")
        cases[name] = {"candidate_fos": ratios[0][0], "governing_body": ratios[0][1],
                       "peak_von_mises_pa": peak, "csv_sha256": sha(path), "material_fos": dict((b, f) for f,b in ratios)}
    return {"elements": meta["elements"], "nodes": meta["nodes"], "local_mm": sizing,
            "support_patches": meta["distributed_support_patches"], "mesh_sha256": meta["mesh_sha256"],
            "work_local_only": solution.relative_to(ROOT).as_posix(), "native": native,
            "result_sha256": sha(solution / "r3screen.rst"), "cases": cases}


def run(cad: Path, product: str, work: Path, output: Path) -> None:
    study: dict[str, Any] = {"product": product, "cad_sha256": sha(cad), "physical_gates": PHYSICAL,
                             "requirements_status": "OPEN_MODEL_SCOPE", "densities": {},
                             "status": "IN_PROGRESS", "scope": "Linear 30 g signed XYZ equivalent loads plus gravity; pod also includes inherited drag and nominal prestrain"}
    try:
        for level, sizing in DENSITIES:
            study["active_density"] = level
            write(output, study)
            study["densities"][level] = density(cad, product, work / level, sizing)
        coarse, medium, fine = (study["densities"][level] for level, _ in DENSITIES)
        if not coarse["elements"] < medium["elements"] < fine["elements"]:
            raise ValueError("Native element counts did not increase at all three densities")
        changes = {case: abs(entry["peak_von_mises_pa"] / medium["cases"][case]["peak_von_mises_pa"] - 1)*100
                   for case, entry in fine["cases"].items()}
        minimum = min(case["candidate_fos"] for grid in (medium, fine) for case in grid["cases"].values())
        study.update(status="NATIVE_SCREEN_COMPLETED", medium_fine_peak_change_pct=changes, acceptance_case_count=12,
                     medium_fine_min_candidate_fos=minimum, candidate_fos_pass=minimum >= 2,
                     mesh_independence_pass=max(changes.values()) < 5)
    except Exception as error:
        study.update(status="NATIVE_SCREEN_FAILED", blocker=f"{type(error).__name__}: {error}")
        raise
    finally:
        write(output, study)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--product", choices=("glasses", "pod"), required=True)
    for argument in ("cad", "work", "out"):
        parser.add_argument(f"--{argument}", type=Path, required=True)
    args = parser.parse_args()
    run(args.cad.resolve(), args.product, args.work.resolve(), args.out.resolve())
