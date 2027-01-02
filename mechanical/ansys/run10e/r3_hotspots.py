"""Read native R2 result sets and localize the governing element/nodal peaks."""

import argparse
import csv
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import OUT, ROOT, sha, write
from mechanical.ansys.run10e.full_screening import execute


def extract(product: str, candidate: str | None = None, body: str | None = None,
            revised_d5: bool = False, report: Path | None = None) -> dict[str, Any]:
    revision = "r3" if candidate else "r2"
    suffix = "_edge" if revised_d5 else ""
    data = json.loads((report or OUT / f"{revision}_{product}{suffix}_mapdl.sha256.json").read_text())
    density = data["densities"][candidate or "locally_refined"]
    cases = density["cases"]
    job, peak = min(cases.items(), key=lambda entry: entry[1]["material_fos"][body] if body else entry[1]["candidate_fos"])
    source = ROOT / (density if candidate else peak)["work_local_only"]
    study = (f"{report.stem}_{candidate}_hotspots" if report else
             f"r3_candidate_{candidate}{suffix}_hotspots" if candidate else "r3_hotspots")
    work = ROOT / "build/run10e" / study / product / (body.lower() if body else "governing")
    work.mkdir(parents=True, exist_ok=True)
    result = source / ("r3screen.rst" if candidate else f"{job}.rst")
    if sha(result) != (density if candidate else peak)["result_sha256"]:
        raise ValueError(f"Archived result hash changed: {result}")
    shutil.copyfile(source / "rvmodel.db", work / "archive.db")
    shutil.copyfile(result, work / "archive.rst")
    rows = json.loads((source / "model-metadata.json").read_text())["materials"]
    materials = {row["mat"]: row for row in rows}
    step = f"{list(cases).index(job)+1},1" if candidate else "LAST"
    body_mat = next(row["mat"] for row in rows if row["name"] == (body or peak["governing_body"]))
    material_scope = f"ESEL,R,MAT,,{body_mat}" if candidate else ""
    deck = f"""/BATCH
RESUME,archive,db
/POST1
/GRAPHICS,FULL
FILE,archive,rst
SET,{step}
ALLSEL,ALL
ESEL,S,ENAME,,185,187
{material_scope}
ETABLE,peakvm,S,EQV,MAX
CM,solidscan,ELEM
*CFOPEN,hotspots,csv
*VWRITE
('element,node,mat,x_m,y_m,z_m,element_max_pa,node_von_mises_pa')
*DO,k,1,5
ESORT,ETAB,peakvm,0
*GET,rv_el,SORT,0,IMAX
*GET,rv_eq,SORT,0,MAX
EUSORT
ESEL,S,ELEM,,rv_el
NSLE,S
NSORT,S,EQV,0,0
*GET,rv_nd,SORT,0,IMAX
*GET,rv_nv,SORT,0,MAX
NUSORT
*GET,rv_mat,ELEM,rv_el,ATTR,MAT
*GET,rv_x,NODE,rv_nd,LOC,X
*GET,rv_y,NODE,rv_nd,LOC,Y
*GET,rv_z,NODE,rv_nd,LOC,Z
*VWRITE,rv_el,rv_nd,rv_mat,rv_x,rv_y,rv_z,rv_eq,rv_nv
(F12.0,2(',',F12.0),5(',',E20.12))
CMSEL,S,solidscan
ESEL,U,ELEM,,rv_el
CM,solidscan,ELEM
ALLSEL,BELOW,ELEM
*ENDDO
*CFCLOS
ALLSEL,ALL
ESEL,S,ENAME,,185,187
{material_scope}
CM,allsolids,ELEM
NSLE,S
CM,solidscope,NODE
*CFOPEN,unique_nodes,csv
*VWRITE
('element,node,mat,x_m,y_m,z_m,element_max_pa,node_von_mises_pa')
*DO,k,1,5
NSORT,S,EQV,0,0
*GET,rv_nd,SORT,0,IMAX
*GET,rv_nv,SORT,0,MAX
NUSORT
NSEL,S,NODE,,rv_nd
ESLN,S,0
CMSEL,R,allsolids
ESORT,ETAB,peakvm,0
*GET,rv_el,SORT,0,IMAX
*GET,rv_eq,SORT,0,MAX
EUSORT
*GET,rv_mat,ELEM,rv_el,ATTR,MAT
*GET,rv_x,NODE,rv_nd,LOC,X
*GET,rv_y,NODE,rv_nd,LOC,Y
*GET,rv_z,NODE,rv_nd,LOC,Z
*VWRITE,rv_el,rv_nd,rv_mat,rv_x,rv_y,rv_z,rv_eq,rv_nv
(F12.0,2(',',F12.0),5(',',E20.12))
CMSEL,S,allsolids
CMSEL,S,solidscope
NSEL,U,NODE,,rv_nd
CM,solidscope,NODE
*ENDDO
*CFCLOS
FINISH
"""
    native = execute(work, "localize", deck)
    def read_csv(name: str) -> list[dict[str, Any]]:
        with (work / name).open(newline="") as stream:
            return [{"element": int(float(row["element"])), "node": int(float(row["node"])),
                     "body": materials[int(float(row["mat"]))]["name"],
                     "xyz_mm": [float(row[f"{axis}_m"])*1000 for axis in "xyz"],
                     "element_max_pa": float(row["element_max_pa"]), "node_von_mises_pa": float(row["node_von_mises_pa"])}
                    for row in csv.DictReader(stream)]
    top = read_csv("hotspots.csv")
    unique = read_csv("unique_nodes.csv")
    if len({row["element"] for row in top}) != 5 or any(row["node"] <= 0 for row in top):
        raise ValueError("Native extraction did not produce five valid stress peaks")
    if len({row["node"] for row in unique}) != 5 or any(row["element"] <= 0 for row in unique):
        raise ValueError("Native extraction did not produce five distinct nodes and adjacent elements")
    print(product, json.dumps(top), flush=True)
    scope = (body or "Governing body") if candidate else "All solid bodies"
    return {"case": job, "scope": f"{scope}. Five solid elements with the largest elemental-nodal von Mises stress in the governing FoS case",
            "source_result": result.relative_to(ROOT).as_posix(), "source_result_sha256": sha(result),
            "source_database_sha256": sha(source / "rvmodel.db"),
            "work_local_only": work.relative_to(ROOT).as_posix(), "native": native,
            "extraction_csv_sha256": sha(work / "hotspots.csv"), "top_five": top,
            "distinct_node_csv_sha256": sha(work / "unique_nodes.csv"), "top_five_distinct_nodes": unique,
            "distinct_node_stress_definition": "Nodal averaged von Mises, with highest-stress incident solid element ID"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", choices=("glasses", "pod"))
    parser.add_argument("--density", choices=("coarse", "medium", "fine"), default="coarse")
    parser.add_argument("--body", choices=("D5_KEYED_QUICK_RELEASE", "IP67_HOUSING_PROPOSAL"))
    parser.add_argument("--revised-d5", action="store_true")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.revised_d5 and args.candidate != "pod":
        parser.error("--revised-d5 requires --candidate pod")
    if args.report and (not args.candidate or not args.out):
        parser.error("--report requires --candidate and --out")
    if args.candidate:
        suffix = f"_{args.body.lower()}" if args.body else ""
        revision = "_edge" if args.revised_d5 else ""
        write(args.out or OUT / f"r3_{args.candidate}{revision}_{args.density}{suffix}_hotspots.sha256.json",
              extract(args.candidate, candidate=args.density, body=args.body, revised_d5=args.revised_d5, report=args.report))
    else:
        with ThreadPoolExecutor(max_workers=2) as pool:
            products = ("glasses", "pod")
            write(OUT / "r3_r2_hotspots.sha256.json", dict(zip(products, pool.map(extract, products), strict=True)))
