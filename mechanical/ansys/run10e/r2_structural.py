"""Native static-equivalent shock check and peak-stress mesh sensitivity."""

import argparse
import csv
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e import export_screening_mesh, full_screening
from mechanical.ansys.run10e.common import PHYSICAL, ROOT, sha, write


def load_case(materials: list[dict[str, Any]], label: str, axis: int, sign: int) -> str:
    acceleration = [0., 0., 9.80665]
    acceleration[axis] += sign * 30 * 9.80665
    deck = ("/SOLU\nANTYPE,STATIC\nNLGEOM,OFF\nEQSLV,SPARSE\n"
            f"ACEL,{acceleration[0]:.12g},{acceleration[1]:.12g},{acceleration[2]:.12g}\n"
            "OUTRES,ALL,ALL\nSOLVE\n")
    return deck + full_screening.post_macro(materials, label)


def solve_density(cad: Path, product: str, work: Path, refinement_mm: float | None) -> dict[str, Any]:
    work.mkdir(parents=True, exist_ok=False)
    mesh, solution = work / "mesh", work / "solution"
    export_screening_mesh.main(cad, product, mesh, refine_mm=refinement_mm)
    solution.mkdir()
    metadata = full_screening.setup(mesh, solution, product, elastic_head=product == "glasses")
    data: dict[str, Any] = {
        "solid_elements": metadata["elements"], "solid_nodes": metadata["nodes"],
        "local_size_mm": refinement_mm, "mesh_sha256": metadata["mesh_sha256"], "cases": {},
    }
    for axis, axis_name in enumerate("xyz"):
        for sign, direction in ((1, "p"), (-1, "m")):
            job = f"screen_{axis_name}_{direction}"
            deck = "RESUME,rvmodel,db\n" + load_case(metadata["materials"], job, axis, sign)
            native = full_screening.execute(solution, job, deck)
            path = solution / f"{job}.csv"
            with path.open(newline="") as stream:
                rows = [{name: float(value) for name, value in row.items()} for row in csv.DictReader(stream)]
            assert len(rows) == metadata["bodies"] and max(row["peak_eqv_pa"] for row in rows) > 0
            by_id = {material["body_id"]: material["name"] for material in metadata["materials"]}
            ratios = [(row["candidate_yield_pa"]/row["peak_eqv_pa"], by_id[int(row["body_id"])])
                      for row in rows if row["candidate_yield_pa"] > 0 and row["peak_eqv_pa"] > 0]
            minimum, governing = min(ratios)
            data["cases"][job] = {
                **native, "peak_von_mises_pa": max(row["peak_eqv_pa"] for row in rows),
                "candidate_fos": minimum, "governing_body": governing, "csv_sha256": sha(path),
                "result_sha256": sha(solution / f"{job}.rst"),
                "work_local_only": solution.relative_to(ROOT).as_posix(),
            }
            write(work / "progress.json", data)
    return data


def main(cad: Path, product: str, work: Path, output: Path) -> None:
    evidence: dict[str, Any] = {
        "product": product, "cad_sha256": sha(cad),
        "scope": "Linear static-equivalent 30 g signed XYZ screening with gravity and inherited analytical pod drag",
        "head_support": "Provisional distributed bilateral elastic springs, stiffness per contact in source",
        "requirements_status": "OPEN_MODEL_SCOPE", "physical_gates": PHYSICAL,
        "native_execution_status": "IN_PROGRESS", "densities": {},
    }
    try:
        for density, size in (("coarse", None), ("locally_refined", 1.25)):
            evidence["densities"][density] = solve_density(cad, product, work / density, size)
            write(output, evidence)
        coarse, fine = (evidence["densities"][density] for density in ("coarse", "locally_refined"))
        assert fine["solid_elements"] > coarse["solid_elements"]
        delta = {job: 100*abs(case["peak_von_mises_pa"]-coarse["cases"][job]["peak_von_mises_pa"])
                 / coarse["cases"][job]["peak_von_mises_pa"] for job, case in fine["cases"].items()}
        evidence["peak_stress_change_pct"] = delta
        evidence["mesh_independence_pass"] = max(delta.values()) < 5
        evidence["candidate_min_fos"] = min(case["candidate_fos"] for case in fine["cases"].values())
        evidence["candidate_fos_pass"] = evidence["candidate_min_fos"] >= 2
        evidence["native_execution_status"] = "NATIVE_SCREEN_COMPLETED"
    except Exception as error:
        evidence["native_execution_status"] = "NATIVE_SCREEN_FAILED"
        evidence["blocker"] = str(error)
        raise
    finally:
        write(output, evidence)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--product", required=True, choices=["glasses", "pod"])
    for name in ("cad", "work", "out"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    args = parser.parse_args()
    main(args.cad.resolve(), args.product, args.work.resolve(), args.out.resolve())
