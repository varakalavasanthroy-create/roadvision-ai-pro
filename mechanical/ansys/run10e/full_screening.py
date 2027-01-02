"""Native full-assembly MAPDL screening; qualified acceptance deliberately stays open."""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import EXES, ROOT, sha, write


def material(name: str) -> tuple[float, float, float, float | None]:
    """E, nu, CTE, candidate yield; all are provisional SCREENING_ASSUMPTION values."""
    name = name.lower()
    if "az91d" in name:
        return 45e9, .35, 26e-6, 160e6
    if "tr90" in name or "rx_clip" in name:
        return 1.6e9, .38, 100e-6, 40e6
    if "spring_hinge" in name:
        return 105e9, .34, 8.6e-6, 275e6
    if "waveguide" in name or "camera_lens" in name:
        return 70e9, .22, 9e-6, None
    if "clear_lens" in name:
        return 2.3e9, .37, 65e-6, 55e6
    if "tim_pad" in name or "seal" in name or "gasket" in name or "suction" in name:
        return 5e6, .45, 150e-6, None
    if any(key in name for key in ("aluminum", "al_heat_pedestal", "standoff", "camera_barrel")):
        return 69e9, .33, 23e-6, 160e6
    if "316ss" in name:
        return 193e9, .30, 17e-6, 170e6
    if "ptfe" in name:
        return .5e9, .46, 120e-6, 12e6
    if "magnet" in name:
        return 150e9, .24, 6e-6, None
    if "pcb" in name or "reference_board" in name:
        return 22e9, .13, 14e-6, None
    if "d5_key" in name or "gland" in name:
        return 1.6e9, .38, 100e-6, 40e6
    if "housing" in name or "radome" in name or "drip_edge" in name:
        return 2.5e9, .35, 80e-6, 25e6
    return 20e9, .25, 15e-6, None


def component(name: str, ids: list[int]) -> str:
    assert ids
    rows = [f"CMBLOCK,{name},NODE,{len(ids)}", "(8i10)"]
    rows += ["".join(f"{nid:10d}" for nid in ids[i:i+8]) for i in range(0, len(ids), 8)]
    return "\n".join(rows) + "\n"


def execute(work: Path, name: str, deck: str) -> dict[str, Any]:
    source, output = work / f"{name}.mac", work / f"{name}.out"
    source.write_text(deck, encoding="ascii", newline="\n")
    with (work / f"{name}.launch.log").open("w", encoding="utf8") as log:
        result = subprocess.run([str(EXES["mapdl"]), "-b", "-smp", "-np", "2", "-j", name,
                                 "-i", str(source), "-o", str(output)], cwd=work,
                                stdout=log, stderr=subprocess.STDOUT, check=False,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    text = output.read_text(errors="replace") if output.exists() else ""
    error = re.search(r"NUMBER OF ERROR\s+MESSAGES ENCOUNTERED=\s*(\d+)", text)
    warning = re.search(r"NUMBER OF WARNING MESSAGES ENCOUNTERED=\s*(\d+)", text)
    version = re.search(r"Release: (.*?)\s+Platform: WINDOWS x64", text)
    clean = (result.returncode == 0 and error is not None and int(error[1]) == 0
             and "RUN COMPLETED" in text and version is not None and "2026 R1" in version[1])
    entry = {"exit_code": result.returncode, "error_count": int(error[1]) if error else None,
             "warning_count": int(warning[1]) if warning else None,
             "software_version": version[1].strip() if version else None,
             "clean_native_exit": clean, "input_sha256": sha(source),
             "transcript_sha256": sha(output) if output.exists() else None}
    write(work / f"{name}.json", entry)
    print(name, json.dumps(entry), flush=True)
    if not clean:
        raise RuntimeError(f"Native {name} failed; inspect {output.relative_to(ROOT)}")
    return entry


def nearest(nodes: dict[int, list[float]], ids: list[int], center: list[float], count: int = 12) -> list[int]:
    return sorted(ids, key=lambda nid: sum((a-b)**2 for a, b in zip(nodes[nid], center, strict=True)))[:count]


def setup(mesh_dir: Path, work: Path, product: str, elastic_head: bool = False,
          r3: bool = False, r5: bool = False) -> dict[str, Any]:
    native = json.loads((mesh_dir / "export.json").read_text())
    assert native["status"] == "NATIVE_MESH_EXPORT_COMPLETED" and native["unit_system"] == "StandardMKS"
    text = (mesh_dir / "native-mesh.dat").read_text("ascii")
    assert "/units,MKS" in text and "nblock" in text.lower() and "eblock" in text.lower()
    split = re.search(r"(?im)^\s*/solu(?:tion)?\s*$", text)
    assert split and "eblock" in text[:split.start()].lower()
    prefix = text[:split.start()]
    (work / "native-mesh.dat").write_text(prefix, encoding="ascii", newline="\n")
    mapping = json.loads((mesh_dir / "body-map.json").read_text())
    nodes = {int(row[0]): [float(x) for x in row[1:]] for row in mapping["nodes"]}
    assert max(abs(p[0]) for p in nodes.values()) < .2, "Native coordinate units must be meters"
    body_nodes = {b["name"]: b["node_ids"] for b in mapping["bodies"]}
    parts = json.loads((mesh_dir / "config.json").read_text())["parts"]
    assert set(body_nodes) == {p["name"] for p in parts}
    rows = ["/BATCH", "/INPUT,native-mesh,dat", "/GOPR", "/PREP7", "SHPP,ON", "ALLSEL,ALL", "DDELE,ALL,ALL", "FDELE,ALL,ALL", "BFDELE,ALL,ALL", "TREF,20"]
    materials = []
    for index, part in enumerate(parts, 1):
        name, mid = part["name"], 1000+index
        young, poisson, cte, candidate_yield = material(name)
        if r3 and name.startswith(("D5_KEYED_QUICK_RELEASE", "M2P5_STANDOFF_")):
            # Minimum yield of reference 6061-T6 extruded stock. The actual
            # machined part, stock certificate and local temper are unqualified.
            young, poisson, cte, candidate_yield = 69e9, .33, 23e-6, 240e6
        if r5 and name == "D5_KEYED_QUICK_RELEASE":
            young, poisson, candidate_yield = 68.9e9, .33, 276e6
            if part["density_g_cm3"] != 2.7:
                raise ValueError("R5 key density must match the 6061-T6 CAD model")
        cname = f"RVB{index:03d}"
        rows += [component(cname, body_nodes[name]), f"MP,EX,{mid},{young:.12g}",
                 f"MP,PRXY,{mid},{poisson}", f"MP,DENS,{mid},{part['density_g_cm3']*1000:.12g}",
                 f"MP,ALPX,{mid},{cte}", f"CMSEL,S,{cname}", "ESLN,S,1", "ESEL,R,ENAME,,185,187",
                 "*GET,rv_count,ELEM,0,COUNT", "*IF,rv_count,LE,0,THEN", "/COM,RUN10E_MISSING_BODY_ELEMENTS",
                 "*MSG,ERROR", "Body has no structural elements; stop model preparation.", "*ENDIF",
                 f"EMODIF,ALL,MAT,{mid}", f"CM,RVE{index:03d},ELEM", "ALLSEL,ALL"]
        materials.append({"body_id": index, "name": name, "mat": mid, "E_pa": young,
                          "nu": poisson, "cte_per_k": cte, "density_kg_m3": part["density_g_cm3"]*1000,
                          "candidate_yield_pa": candidate_yield, "qualification": "SCREENING_ASSUMPTION"})
    payloads = json.loads((ROOT / "mechanical/cad/budget.json").read_text())["payloads"][product]
    hosts = (["MAIN_PCB_ENVELOPE", "RADAR_PATCH_REFERENCE_BOARD_AIRGAP_1P900MM", "CNC_ALUMINUM_TOP_HEATSINK"]
             if product == "pod" else ["AZ91D_BROW_D6_DATUM", "LEFT_200MAH_LIPO_ENVELOPE", "TR90_CURVED_TEMPLE_-1"])
    rows += ["ET,9000,MASS21", "KEYOPT,9000,3,2"]
    for index, ((_label, grams, y_mm), host) in enumerate(zip(payloads, hosts, strict=True)):
        center = [float(v)/1000 for v in next(p for p in parts if p["name"] == host)["centroid_mm"]]
        center[1] = y_mm/1000
        selected = nearest(nodes, body_nodes[host], center)
        # Distributed nodal masses avoid adding kinematic equations on bonded
        # contact nodes. Their total is the unchanged budget allowance.
        rows += [f"R,{9001+index},{grams/1000/len(selected):.14g}", "TYPE,9000", f"REAL,{9001+index}"]
        rows += [f"E,{nid}" for nid in selected]
    bolt_elements = []
    support_patches = []
    if product == "pod":
        # Mechanical exports auxiliary contact nodes beyond MeshData's solid
        # node IDs. Allocate above MAPDL's complete database, never that subset.
        rows += ["*GET,rv_nbefore,NODE,0,COUNT", "*GET,rv_nbase,NODE,0,NUM,MAX", "rv_nbase=rv_nbase+1000"]
        rows += ["MP,EX,9000,193E9", "MP,PRXY,9000,0.3", "MP,DENS,9000,8000", "MP,ALPX,9000,17E-6",
                 "ET,9001,BEAM188", "KEYOPT,9001,3,3", "SECTYPE,9001,BEAM,CSOLID",
                 f"SECDATA,{math.sqrt(5.03e-6/math.pi):.14g}"]
        for axis in range(3):
            rows += [f"ET,{9010+axis},COMBIN14", f"KEYOPT,{9010+axis},2,{axis+1}"]
        for axis in range(3):
            rows += [f"R,{9010+axis},1E8,0"]
        fixture = json.loads(Path(__file__).with_name("screening_inputs.json").read_text())["mount"]
        key_nodes = body_nodes["D5_KEYED_QUICK_RELEASE"]
        bottom = [nid for nid in key_nodes if abs(nodes[nid][2]) < 1e-7]
        assert len(bottom) > 12
        patch_anchors = 0
        for index, (x, y) in enumerate(fixture["fastener_xy_mm"]):
            pilot, anchor = f"rv_nbase+{10+2*index}", f"rv_nbase+{11+2*index}"
            if r5:
                pad = mapping["d5_bearing_faces"][index]
                selected = sorted(pad["nodes"])
                if pad["center_xy_mm"] != [x, y] or not set(selected).issubset(bottom):
                    raise ValueError("The R5 fixture must use only nodes of the native bearing face")
            else:
                selected = ([nid for nid in bottom if math.hypot(nodes[nid][0] - x/1000, nodes[nid][1] - y/1000) <= .00415]
                            if r3 else nearest(nodes, bottom, [x/1000, y/1000, 0], 10))
            assert len(selected) >= 4
            rows += [f"N,{pilot},{x/1000},{y/1000},0", f"N,{anchor},{x/1000},{y/1000},-.006",
                     f"D,{anchor},ALL,0", "TYPE,9001", "MAT,9000", "SECNUM,9001", f"E,{anchor},{pilot}",
                     f"*GET,rvbeam{index},ELEM,0,NUM,MAX", f"*DIM,RVBOLT{index},ARRAY,{len(selected)}"]
            rows += [f"RVBOLT{index}({i})={nid}" for i, nid in enumerate(selected, 1)]
            rows += [f"RBE3,{pilot},ALL,RVBOLT{index}(1)"]
            if r5:
                stiffness = [12_500., 12_500., 37_500.]
                for axis, value in enumerate(stiffness):
                    real = 9500+3*index+axis
                    rows += [f"R,{real},{value:.12g},0", f"TYPE,{9010+axis}", f"REAL,{real}", f"E,{anchor},{pilot}"]
                support_patches.append({"center_xy_mm": [x, y], "face_id": pad["face_id"],
                                        "face_area_mm2": pad["area_m2"]*1e6, "node_count": len(selected),
                                        "stiffness_n_m": stiffness, "formulation": "Full-face RBE3 with remote springs and preload shank"})
            elif r3:
                stiffness = [12_500., 12_500., 37_500.]
                rows += foundation(nodes, selected, stiffness, 9010, 9500+3*index, 100+patch_anchors)
                support_patches.append({"center_xy_mm": [x, y], "node_count": len(selected), "stiffness_n_m": stiffness})
                patch_anchors += len(selected)
            else:
                bearing = f"rv_nbase+{100+index}"
                rows += [f"N,{bearing},{x/1000},{y/1000},0", f"D,{bearing},UX,0", f"D,{bearing},UY,0", f"D,{bearing},UZ,0"]
                for axis in range(3):
                    rows += [f"TYPE,{9010+axis}", f"REAL,{9010+axis}", f"E,{bearing},{pilot}"]
            # Equivalent thermal prestrain creates a real solved preload; actual forces are reported separately.
            rows += [f"BFE,rvbeam{index},TEMP,1,{20-100/(193e9*5.03e-6*17e-6):.12g}"]
            bolt_elements.append(f"rvbeam{index}")
        # Aero screening load is the inherited analytical envelope, not an unconverged CFD force.
        load_nodes = nearest(nodes, body_nodes["CNC_ALUMINUM_TOP_HEATSINK"], [.0575, .04, .0286], 20)
        rows += [f"F,{nid},FY,{3.9445/len(load_nodes):.12g}" for nid in load_nodes]
        rows += ["*GET,rv_nafter,NODE,0,COUNT", f"*IF,rv_nafter-rv_nbefore,NE,{8+patch_anchors if r3 else 12},THEN", "*MSG,ERROR",
                 "Fixture node allocation changed existing nodes; reject the model.", "*ENDIF"]
    else:
        supports = []
        for name, ids in body_nodes.items():
            if name.startswith("TR90_CURVED_TEMPLE_"):
                supports += [nid for nid in ids if nodes[nid][1] > .135]
            elif name.startswith("TR90_NOSE_PAD_"):
                supports += nearest(nodes, ids, [0, .005, -.01], 6)
        assert len(set(supports)) > 12
        if elastic_head:
            rows += elastic_supports(nodes, body_nodes, r3=r3, patches=support_patches)
        else:
            rows += [f"D,{nid},ALL,0" for nid in sorted(set(supports))]
    # CHECK must see the complete model, including beam-connected fixture nodes.
    rows += ["ALLSEL,ALL", "CHECK", "FINISH", "SAVE,rvmodel,db"]
    deck = "\n".join(rows)+"\n"
    result = {"materials": materials, "bodies": len(parts), "nodes": native["nodes"], "elements": native["elements"],
              "body_nodes": body_nodes, "bolt_element_parameters": bolt_elements,
              "mesh_sha256": sha(mesh_dir / "native-mesh.dat"), "body_map_sha256": sha(mesh_dir / "body-map.json"),
              "payload_mass_g": sum(p[1] for p in payloads), "payload_allocation": list(zip(payloads, hosts, strict=True)),
              "mesh_work_local_only": mesh_dir.relative_to(ROOT).as_posix()}
    result["elastic_head_support_screen"] = elastic_head
    if r3:
        result["distributed_support_patches"] = support_patches
    if r5:
        result["d5_insert_contact"] = native["d5_insert_contact"]
    write(work / "model-metadata.json", result)
    execute(work, "prepare", deck)
    return result


def foundation(nodes: dict[int, list[float]], selected: list[int], stiffness: list[float],
               element_type: int, real: int, first_anchor: int) -> list[str]:
    rows = [f"R,{real+axis},{value/len(selected):.12g},0" for axis, value in enumerate(stiffness)]
    for offset, nid in enumerate(selected):
        anchor = f"rv_nbase+{first_anchor+offset}"
        rows += [f"N,{anchor}," + ",".join(f"{p:.12g}" for p in nodes[nid]),
                 f"D,{anchor},UX,0", f"D,{anchor},UY,0", f"D,{anchor},UZ,0"]
        for axis in range(3):
            rows += [f"TYPE,{element_type+axis}", f"REAL,{real+axis}", f"E,{anchor},{nid}"]
    return rows


def elastic_supports(nodes: dict[int, list[float]], body_nodes: dict[str, list[int]], r3: bool = False,
                     patches: list[dict[str, Any]] | None = None) -> list[str]:
    """Distributed linear springs with distinct normal and tangent stiffnesses."""
    rows = ["*GET,rv_nbase,NODE,0,NUM,MAX", "rv_nbase=rv_nbase+1000"]
    for axis in range(3):
        rows += [f"ET,{9030+axis},COMBIN14", f"KEYOPT,{9030+axis},2,{axis+1}"]
    count = 0
    for name, ids in body_nodes.items():
        if name.startswith("TR90_NOSE_PAD_"):
            bottom = min(nodes[n][2] for n in ids)
            selected = [n for n in ids if abs(nodes[n][2]-bottom) < 1e-7]
            stiffness = [300., 300., 6000.]
        elif name.startswith("TR90_CURVED_TEMPLE_"):
            selected = [n for n in ids if nodes[n][1] > .135]
            if r3:
                inner = -.068 if name.endswith("_-1") else .068
                selected = [n for n in selected if abs(nodes[n][0] - inner) < 1e-7]
            stiffness = [4000., 200., 1000.]
        else:
            continue
        assert selected
        rows += foundation(nodes, selected, stiffness, 9030, 9100 + count * 3, 1+count)
        count += len(selected)
        if patches is not None:
            patches.append({"body": name, "node_count": len(selected), "stiffness_n_m": stiffness})
    return rows


def post_macro(materials: list[dict[str, Any]], stem: str, step: int | None = None) -> str:
    rows = ["FINISH", "/POST1", f"SET,{step},1" if step else "SET,LAST", "ALLSEL,ALL", f"*CFOPEN,{stem},csv", "*VWRITE",
            "('body_id,mat,peak_eqv_pa,peak_displacement_m,candidate_yield_pa')"]
    for item in materials:
        body, mid = item["body_id"], item["mat"]
        rows += [f"CMSEL,S,RVE{body:03d}", "ETABLE,ERAS", "ETABLE,rvvm,S,EQV,MAX", "ESORT,ETAB,rvvm,0",
                 "*GET,rvstress,SORT,0,MAX", "EUSORT", "NSLE,S", "NSORT,U,SUM", "*GET,rvdisp,SORT,0,MAX", "NUSORT",
                 f"*VWRITE,{body},{mid},rvstress,rvdisp,{item['candidate_yield_pa'] or -1}",
                 "(F4.0,',',F5.0,3(',',E22.14))", "ALLSEL,ALL"]
    rows += ["*CFCLOS", "FINISH"]
    return "\n".join(rows)+"\n"


def main(mesh: Path, product: str, work: Path) -> None:
    work.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(Path(__file__), work / "driver.py")
    metadata = setup(mesh, work, product)
    static = "RESUME,rvmodel,db\n/SOLU\nANTYPE,STATIC\nNLGEOM,OFF\nEQSLV,SPARSE\nACEL,0,0,9.80665\nOUTRES,ALL,ALL\nTIME,1\nSOLVE\n"
    static += post_macro(metadata["materials"], "static-results")
    static += "SAVE,rvstatic,db\n"
    result = execute(work, "static", static)
    write(work / "progress.json", {"phase": "STATIC_COMPLETED", "native": result})
    # Subsequent modal/random/shock steps are added only after the native full model is checked.
    write(work / "static-screen.json", {"status": "NATIVE_STATIC_SCREEN_COMPLETED", "requirements_status": "OPEN_MODEL_SCOPE",
                                        "product": product, "native": result, "bodies": metadata["bodies"]})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mesh", type=Path, required=True)
    parser.add_argument("--product", choices=["pod", "glasses"], required=True)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    main(args.mesh.resolve(), args.product, args.work.resolve())
