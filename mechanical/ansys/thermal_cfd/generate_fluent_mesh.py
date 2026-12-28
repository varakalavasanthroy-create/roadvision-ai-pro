"""Structured U-frame CHT surrogate. Dimensions below in mm, export in m."""

import argparse
import hashlib
import json
from collections import defaultdict
from itertools import product
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from .prepost import ROOT, prepare
else:
    from prepost import ROOT, prepare

AIR, BROW, LEFT, RIGHT, PCB = (
    "air",
    "az91d_brow",
    "tr90_temple_left",
    "tr90_temple_right",
    "heat_source_pcb_0p65w",
)
X = list(range(-85, 86, 5))
Y = [-14, -7, 0, 3.5, 7, *range(12, 148, 5)]
Z = [0, 3, 6, 9, 12, 18, 24]
NX, NY, NZ = len(X) - 1, len(Y) - 1, len(Z) - 1
Point = tuple[int, int, int]


def region(i: int, j: int, k: int) -> str:
    x, y, z = X[i], Y[j], Z[k]
    if z >= 9 or not -70 <= x < 70 or not 0 <= y < 127:
        return AIR
    if y < 7:
        return PCB if -50 <= x < 50 and z >= 3 else BROW
    if x < -65:
        return LEFT
    return RIGHT if x >= 65 else AIR


def node(i: int, j: int, k: int) -> int:
    return 1 + i + (NX + 1) * (j + (NY + 1) * k)


def write_mesh(path: Path) -> None:
    points = list(product(range(NX), range(NY), range(NZ)))
    cells = sorted(points, key=lambda p: region(*p))
    ids = {p: n for n, p in enumerate(cells, 1)}
    last = node(NX, NY, NZ)
    lines = ["(2 3)", f"(10 (0 1 {last:x} 0 3))", f"(10 (a 1 {last:x} 1 3)("]
    lines.extend(f"{x / 1000:g} {y / 1000:g} {z / 1000:g}" for z, y, x in product(Z, Y, X))
    lines.extend(["))", f"(12 (0 1 {len(ids):x} 0))"])
    zones = []
    for zid, name in enumerate(sorted([AIR, BROW, LEFT, RIGHT, PCB]), 1):
        group = [n for p, n in ids.items() if region(*p) == name]
        kind, code = ("fluid", 1) if name == AIR else ("solid", 17)
        lines.append(f"(12 ({zid:x} {min(group):x} {max(group):x} {code:x} 4))")
        zones.append(f"(45 ({zid} {kind} {name})())")
    faces: dict[str, list[str]] = defaultdict(list)
    for (i, j, k), here in ids.items():
        a, b, c, d, e, f, g, h = [
            node(i + u, j + v, k + w)
            for u, v, w in (
                (0, 0, 0),
                (1, 0, 0),
                (1, 1, 0),
                (0, 1, 0),
                (0, 0, 1),
                (1, 0, 1),
                (1, 1, 1),
                (0, 1, 1),
            )
        ]
        name = region(i, j, k)
        # Orient each quad into c0 and emit shared faces once.
        for q, vertices in (
            ((i - 1, j, k), (a, d, h, e)),
            ((i + 1, j, k), (b, f, g, c)),
            ((i, j - 1, k), (a, e, f, b)),
            ((i, j + 1, k), (d, c, g, h)),
            ((i, j, k - 1), (a, b, c, d)),
            ((i, j, k + 1), (e, h, g, f)),
        ):
            other = ids.get(q, 0)
            if 0 < other < here:
                continue
            label = "insulated"
            if other:
                adjacent = region(*q)
                label = "interior-" + name if adjacent == name else f"coupled-{name}-{adjacent}"
            elif q[1] < 0:
                label = "ambient_air_38c"
            elif q[1] == NY:
                label = "outlet"
            elif q[2] < 0:
                if name == BROW and -10 <= X[i] < 10:
                    label = "skin_contact_nose"
                elif name in (LEFT, RIGHT) and Y[j] >= 77:
                    label = "skin_contact_temple"
                elif name == AIR:
                    label = "floor"
                else:
                    label = "frame_base"
            faces[label].append(" ".join(f"{v:x}" for v in (*vertices, here, other)))
    total = sum(map(len, faces.values()))
    assert total == 3 * len(ids) + NX * NY + NX * NZ + NY * NZ
    lines.append(f"(13 (0 1 {total:x} 0))")
    offset = 1
    for zid, (label, records) in enumerate(faces.items(), 20):
        kind, code = {
            "outlet": ("pressure-outlet", 5),
            "ambient_air_38c": ("velocity-inlet", 10),
        }.get(label, ("interior", 2) if label.startswith("interior") else ("wall", 3))
        lines.extend(
            [f"(13 ({zid:x} {offset:x} {offset + len(records) - 1:x} {code:x} 4)(", *records, "))"]
        )
        zones.append(f"(45 ({zid} {kind} {label})())")
        offset += len(records)
    path.write_text("\n".join(lines + zones) + "\n", "ascii")


def generate(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    write_mesh(out / "glasses_cht.msh")
    copyfile(ROOT / "thermal_profiles.c", out / "thermal_profiles.c")
    prepare(out, assembly=True)


def check() -> dict[str, object]:
    """Rebuild twice in fresh folders, without invoking Fluent or consuming existing reports."""
    with TemporaryDirectory() as scratch:
        copies = []
        for name in ("first", "second"):
            dest = Path(scratch) / name
            generate(dest)
            copies.append(
                {
                    p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                    for p in sorted(dest.iterdir())
                }
            )
        required = {
            "glasses_cht.msh",
            "thermal_profiles.c",
            "thermal.csv",
            "38C_5000.jou",
            "38C_5625.jou",
            "38C_6500.jou",
        }
        if copies[0] != copies[1] or not required <= copies[0].keys():
            raise ValueError("inconsistent or incomplete mesh bundle")
        for tag in (5000, 5625, 6500):
            journal = (dest / f"38C_{tag}.jou").read_text("ascii")
            if "@" in journal or "/file/read-case glasses_cht.msh" not in journal:
                raise ValueError("incorrect assembly journal")
        return dict(
            check="DETERMINISTIC_INPUTS",
            fluent="BLOCKED_MISSING_INPUT",
            physical="PHYSICAL_GATE_OPEN",
            cells=NX * NY * NZ,
            sha256_lf=copies[0],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("destination", type=Path, nargs="?")
    args = parser.parse_args()
    if args.check:
        print(json.dumps(check(), indent=2))
    else:
        generate(args.destination)
