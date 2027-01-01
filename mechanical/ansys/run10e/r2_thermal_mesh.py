"""Build a conformal thermal surrogate after full CAD share-topology failure."""

from collections import defaultdict
from itertools import product
from pathlib import Path

from mechanical.ansys.run10e.common import ROOT, sha, write

AIR = "air_region_0"
BROW = "az91d_brow"
LEFT = "left_mcu_board_envelope"
RIGHT = "microled_525nm_peripheral_module"


def region(x: float, y: float, z: float, pads: bool = False) -> str:
    if pads:
        for center, side in ((-5, "left"), (5, "right")):
            if ((center-2.5 <= x < center+2.5 and 0 <= y < 11 and -10 <= z < -9)
                    or (center-.25 <= x < center+.25 and 0 <= y < .5 and -9 <= z < 0)):
                return f"tr90_nose_pad_{side}"
    if not -72 <= x < 72:
        return AIR
    if 0 <= y < 5 and 0 <= z < 4:
        return BROW
    if -68 <= x < 68 or not 5 <= y < 148 or not 0 <= z < 4:
        return AIR
    if y < 32 and z < 1:
        return BROW
    if 16 <= y < 32 and 1 <= z < 3:
        return LEFT if x < 0 else RIGHT
    return "tr90_curved_temple_left" if x < 0 else "tr90_curved_temple_right"


def main(work: Path, pads: bool = False) -> None:
    work.mkdir(parents=True, exist_ok=False)
    x = sorted({-110, -96, -84, -76, -73, -72.3, -72, -71, -69, -68, -67.7, -67,
                -64, *range(-60, 61, 5), 64, 67, 67.7, 68, 69, 71, 72, 72.3, 73, 76, 84, 96, 110})
    y = sorted({-60, -45, -30, -18, -9, -4, -1, -.3, 0, 1, 3, 5, 8, 12, 16, 20, 24, 28, 32,
                *range(36, 148, 4), 148, 148.3, 149, 151, 155, 162, 173, 188, 210})
    z = [-60, -46, -33, -22, -14, -8, -4, -2, -1, -.3, 0, 1, 2, 3, 4,
         4.3, 5, 6, 8, 12, 18, 27, 40, 60]
    nx, ny, nz = len(x)-1, len(y)-1, len(z)-1
    if pads:
        x = sorted(set(x) | {center+dx for center in (-5, 5) for dx in (-2.5, -.25, .25, 2.5)})
        y = sorted(set(y) | {.5, 11})
        z = sorted(set(z) | {-10, -9.5, -9})
        nx, ny, nz = len(x)-1, len(y)-1, len(z)-1
    tags = {(i, j, k): region(x[i], y[j], z[k], pads) for i, j, k in product(range(nx), range(ny), range(nz))}
    ids = {p: i for i, p in enumerate(sorted(tags, key=tags.__getitem__), 1)}

    def node(i: int, j: int, k: int) -> int:
        return 1+i+(nx+1)*(j+(ny+1)*k)

    last = node(nx, ny, nz)
    lines = ["(2 3)", f"(10 (0 1 {last:x} 0 3))", f"(10 (a 1 {last:x} 1 3)("]
    lines.extend(f"{xc/1000:g} {yc/1000:g} {zc/1000:g}" for zc, yc, xc in product(z, y, x))
    lines.extend(["))", f"(12 (0 1 {len(ids):x} 0))"])
    declarations = []
    for zid, name in enumerate(sorted(set(tags.values())), 1):
        group = [ids[p] for p in ids if tags[p] == name]
        kind, code = ("fluid", 1) if name == AIR else ("solid", 17)
        lines.append(f"(12 ({zid:x} {group[0]:x} {group[-1]:x} {code:x} 4))")
        declarations.append(f"(45 ({zid} {kind} {name})())")
    faces: dict[str, list[str]] = defaultdict(list)
    for (i, j, k), cell in ids.items():
        a, b, c, d, e, f, g, h = (node(i+u, j+v, k+w) for u, v, w in (
            (0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1),
        ))
        here = tags[i, j, k]
        for adjacent, corners in (((i-1,j,k),(a,d,h,e)), ((i+1,j,k),(b,f,g,c)),
                                  ((i,j-1,k),(a,e,f,b)), ((i,j+1,k),(d,c,g,h)),
                                  ((i,j,k-1),(a,b,c,d)), ((i,j,k+1),(e,h,g,f))):
            other = ids.get(adjacent, 0)
            if 0 < other < cell:
                continue
            if other == 0:
                label = f"air_region_outer_{next(n for n,v in enumerate(adjacent) if v < 0 or v >= (nx,ny,nz)[n])}"
            else:
                opposite = tags[adjacent]
                label = f"interior-{here}" if opposite == here else f"{here}-{opposite}"
                if not pads and here == AIR and opposite == BROW and -10 <= x[i] < 10 and z[k] < 0:
                    label = "air_region_0-tr90_nose_pad_proxy"
            faces[label].append(" ".join(f"{v:x}" for v in (*corners, cell, other)))
    total = sum(map(len, faces.values()))
    assert total == 3*len(ids)+nx*ny+nx*nz+ny*nz
    lines.append(f"(13 (0 1 {total:x} 0))")
    offset = 1
    for zid, (label, records) in enumerate(faces.items(), 30):
        interior = label.startswith("interior-")
        code = 2 if interior else 3
        lines.extend([f"(13 ({zid:x} {offset:x} {offset+len(records)-1:x} {code:x} 4)(", *records, "))"])
        declarations.append(f"(45 ({zid} {'interior' if interior else 'wall'} {label})())")
        offset += len(records)
    mesh = work / "glasses-screen.msh"
    mesh.write_text("\n".join(lines+declarations)+"\n", encoding="ascii")
    write(work / "mesh-input.json", {"cells": len(ids), "mesh_sha256": sha(mesh),
                                     "scope": "Orthogonal locally wall-clustered rectilinear surrogate. No native CAD prism extrusion.",
                                     "nose_model": ("Separate TR90 pads and stems from simplified SpaceClaim dimensions"
                                                    if pads else "Center brow exposed underside proxy")})


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--pads", action="store_true")
    args = parser.parse_args()
    main((ROOT / args.work).resolve(), args.pads)
