"""Native CHT screening of explicit TR90 nose pads on slender insulating supports.

Geometry units are mm; Fluent receives metres. Skin surfaces are adiabatic,
including their air-side shadows: there is no imposed skin temperature or body
heat sink. The floating frame has air on both sides, unlike the old floor mesh.
"""

from __future__ import annotations

import argparse
import json
import shutil
import traceback
from collections import defaultdict
from importlib import import_module
from itertools import product
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING or __package__:
    from . import run9b_fluent_native as native
else:
    native = import_module("run9b_fluent_native")

ROOT = Path(__file__).resolve().parent
EXE = Path(r"C:\Program Files\ANSYS Inc\v261\fluent\ntbin\win64\fluent.exe")
AIR, BROW, PCB = "air", "az91d_brow", "heat_source_pcb_0p65w"
LEFT, RIGHT = "tr90_temple_left", "tr90_temple_right"
NOSE_L, NOSE_R = "tr90_nose_left", "tr90_nose_right"
BASE_X: list[float] = [-100, -85, -70, -65, -50, -25, -7.5, -5.25, -4.75, -2.5,
          0, 2.5, 4.75, 5.25, 7.5, 25, 50, 65, 70, 85, 100]
BASE_Y: list[float] = [-60, -30, -14, 0, .5, 3.5, 5.5, 6, 7, 11, 27, 52, 77, 102, 127, 152, 187, 220]
BASE_Z: list[float] = [-24, -16, -10, -9, -6, -3, 0, 3, 6, 9, 14, 24, 40, 60]


def axes(refine: bool = False, expanded: bool = False) -> tuple[list[float], list[float], list[float]]:
    def split(values: list[float]) -> list[float]:
        return sorted([*values, *[(a + b) / 2 for a, b in zip(values, values[1:], strict=False)]])
    xx, yy, zz = list(BASE_X), list(BASE_Y), list(BASE_Z)
    if expanded:
        xx = [-150, *xx, 150]
        yy = [-120, *yy, 320]
        zz = [-60, *zz, 120]
    if refine:
        xx, yy, zz = split(xx), split(yy), split(zz)
    return xx, yy, zz


def region(x: float, y: float, z: float) -> str:
    if -70 <= x < 70 and 0 <= y < 7 and 0 <= z < 9:
        return PCB if -50 <= x < 50 and z >= 3 else BROW
    if 7 <= y < 127 and 0 <= z < 9:
        if -70 <= x < -65:
            return LEFT
        if 65 <= x < 70:
            return RIGHT
    for center, name in ((-5.0, NOSE_L), (5.0, NOSE_R)):
        if center - 2.5 <= x < center + 2.5 and 0 <= y < 11 and -10 <= z < -9:
            return name
        if center - 0.25 <= x < center + 0.25 and 0 <= y < .5 and -9 <= z < 0:
            return name
    return AIR


def mesh(path: Path, *, refine: bool = False, expanded: bool = False) -> dict[str, Any]:
    xx, yy, zz = axes(refine, expanded)
    nx, ny, nz = len(xx) - 1, len(yy) - 1, len(zz) - 1

    def material(p: tuple[int, int, int]) -> str:
        i, j, k = p
        return region((xx[i] + xx[i + 1]) / 2, (yy[j] + yy[j + 1]) / 2,
                      (zz[k] + zz[k + 1]) / 2)

    def node(i: int, j: int, k: int) -> int:
        return 1 + i + (nx + 1) * (j + (ny + 1) * k)

    cells = sorted(product(range(nx), range(ny), range(nz)), key=material)
    ids = {p: n for n, p in enumerate(cells, 1)}
    last = node(nx, ny, nz)
    lines = ["(2 3)", f"(10 (0 1 {last:x} 0 3))", f"(10 (a 1 {last:x} 1 3)("]
    lines.extend(f"{x / 1000:.10g} {y / 1000:.10g} {z / 1000:.10g}"
                 for z, y, x in product(zz, yy, xx))
    lines += ["))", f"(12 (0 1 {len(ids):x} 0))"]
    zones, volumes = [], {}
    for zid, name in enumerate(sorted({material(p) for p in ids}), 1):
        group = [n for p, n in ids.items() if material(p) == name]
        kind, code = ("fluid", 1) if name == AIR else ("solid", 17)
        lines.append(f"(12 ({zid:x} {min(group):x} {max(group):x} {code:x} 4))")
        zones.append(f"(45 ({zid} {kind} {name})())")
        volumes[name] = sum((xx[i + 1] - xx[i]) * (yy[j + 1] - yy[j]) * (zz[k + 1] - zz[k])
                            for i, j, k in ids if material((i, j, k)) == name) * 1e-9
    faces: dict[str, list[str]] = defaultdict(list)
    for (i, j, k), here in ids.items():
        a, b, c, d, e, f, g, h = [node(i + u, j + v, k + w) for u, v, w in (
            (0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
            (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))]
        name = material((i, j, k))
        for q, vertices in (((i - 1, j, k), (a, d, h, e)), ((i + 1, j, k), (b, f, g, c)),
                            ((i, j - 1, k), (a, e, f, b)), ((i, j + 1, k), (d, c, g, h)),
                            ((i, j, k - 1), (a, b, c, d)), ((i, j, k + 1), (e, h, g, f))):
            other = ids.get(q, 0)
            if 0 < other < here:
                continue
            label = "farfield_symmetry"
            if other:
                adjacent = material(q)
                if adjacent == name:
                    label = "interior-" + name
                else:
                    label = f"coupled-{name}-{adjacent}"
                    pair = {name, adjacent}
                    # An internal skin wall has an insulated air-side shadow too.
                    if AIR in pair and q[2] != k:
                        level = zz[max(k, q[2])]
                        solid = (pair - {AIR}).pop()
                        if solid in (NOSE_L, NOSE_R) and level == -10:
                            label = "skin_contact_" + solid
                        elif solid in (LEFT, RIGHT) and level == 0 and yy[j] >= 77:
                            label = "skin_contact_" + solid
            elif q[1] < 0:
                label = "ambient_air_38c"
            elif q[1] == ny:
                label = "outlet"
            faces[label].append(" ".join(f"{v:x}" for v in (*vertices, here, other)))
    total = sum(map(len, faces.values()))
    if total != 3 * len(ids) + nx * ny + nx * nz + ny * nz:
        raise ValueError("Mesh topology is not a complete conformal hexahedral lattice")
    lines.append(f"(13 (0 1 {total:x} 0))")
    offset = 1
    for zid, (label, records) in enumerate(faces.items(), 20):
        kind, code = {"outlet": ("pressure-outlet", 5), "ambient_air_38c": ("velocity-inlet", 10),
                      "farfield_symmetry": ("symmetry", 7)}.get(
                          label, ("interior", 2) if label.startswith("interior-") else ("wall", 3))
        lines += [f"(13 ({zid:x} {offset:x} {offset + len(records) - 1:x} {code:x} 4)(", *records, "))"]
        zones.append(f"(45 ({zid} {kind} {label})())")
        offset += len(records)
    path.write_text("\n".join(lines + zones) + "\n", encoding="ascii")
    return {"cells": len(ids), "volumes_m3": volumes, "faces": total, "refined": refine,
            "expanded_domain": expanded,
            "skin_zones_in_mesh": [n for n in faces if n.startswith("skin_contact_")],
            "domain_mm": [[min(v), max(v)] for v in (xx, yy, zz)], "sha256": native.digest(path)}


def run(work: Path, velocity: float, refine: bool, powers: list[float], expanded: bool = False) -> None:
    work.mkdir(parents=True, exist_ok=False)
    for path in (Path(__file__), ROOT / "run9b_fluent_native.py", ROOT / "thermal_boundary_conditions.yaml"):
        shutil.copyfile(path, work / path.name)
    metadata = mesh(work / "revision2.msh", refine=refine, expanded=expanded)
    native.write_json(work / "mesh.json", metadata)
    fluent = import_module("ansys.fluent.core")
    session = fluent.launch_fluent(product_version="26.1.0", fluent_path=str(EXE), precision="double",
                                   dimension=3, processor_count=2, ui_mode="no_gui", cwd=str(work),
                                   start_timeout=90)
    try:
        session.transcript.start(file_name=str(work / "console.log"), write_to_stdout=False)
        native.configure(session, work, work / "revision2.msh", velocity_ms=velocity)
        wall = session.settings.setup.boundary_conditions.wall
        for name in wall.get_object_names():
            if name.startswith("skin_contact_"):
                wall[name].thermal.thermal_condition.set_state("Heat Flux")
                wall[name].thermal.heat_flux.value.set_state(0)
        native.write_json(work / "boundary-conditions.json", wall.get_state())
        native.stable_numerics(session)
        session.settings.solution.controls.under_relaxation["temperature"].set_state(1)
        # A residual alone can stop long before the high-k solid energy balance closes.
        session.settings.solution.monitor.residual.equations["energy"].absolute_criteria.set_state(1e-12)
        session.settings.solution.monitor.residual.options.print.set_state(False)
        native.write_json(work / "numerics.json", {
            "methods": session.settings.solution.methods.get_state(),
            "under_relaxation": session.settings.solution.controls.under_relaxation.get_state(),
            "residual_stopping": session.settings.solution.monitor.residual.get_state(),
        })
        # The same strict stopping criteria apply to every power and mesh.
        session.settings.solution.initialization.hybrid_initialize()
        results = []
        for power in powers:
            session.scheme.eval(f"(rpsetvar 'rv/source {power / 4.2e-6:.15g})")
            data = session.monitors.get_monitor_set_data("residual")
            start = int(data[0][-1]) if len(data[0]) else 0
            last_skin = None
            for block in range(30):
                session.settings.solution.run_calculation.iterate(iter_count=1000)
                row = native.export_case(session, work, power, start_iteration=start,
                                         write_native_case=False, expected_skin_count=8,
                                         expected_coupled_pairs=None)
                row["inlet_velocity_ms"] = velocity
                row["skin_drift_since_previous_block_c"] = (
                    row["T_skin_raw_max_c"] - last_skin if last_skin is not None else None)
                native.write_json(work / "progress.json", {"power": power, "block": block, "result": row})
                print(json.dumps({"power": power, "block": block, "converged": row["converged"],
                                  "T_skin_max_c": row["T_skin_max_c"],
                                  "residuals": row["last_residuals"]}), flush=True)
                if (row["converged"] and row["energy_imbalance_fraction"] < .001
                        and last_skin is not None and abs(row["T_skin_raw_max_c"] - last_skin) < .01):
                    break
                last_skin = row["T_skin_raw_max_c"]
            # Export all native data even when a design/solver check fails.
            session.settings.file.write_case_data(file_name=str(work / f"result-38C_{round(power * 10000)}.cas.h5"))
            native.write_json(work / f"case-38C_{round(power * 10000)}.json", row)
            results.append(row)
            native.export_skin_faces(session, work, converged=row["converged"])
            for filename in ("skin-faces.json", "skin-contact-facets.png"):
                (work / f"{round(power * 10000)}-{filename}").write_bytes((work / filename).read_bytes())
        native.write_json(work / "run.json", {"status": "COMPLETE", "mesh": metadata,
                                               "inlet_velocity_ms": velocity, "cases": results})
    except Exception:
        (work / "failure.txt").write_text(traceback.format_exc(), encoding="utf8")
        raise
    finally:
        session.exit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--velocity", type=float, default=.05)
    parser.add_argument("--refine", action="store_true")
    parser.add_argument("--expanded-domain", action="store_true")
    parser.add_argument("--powers", type=float, nargs="+", default=[.65, .5625, .5])
    args = parser.parse_args()
    run(args.work.resolve(), args.velocity, args.refine, args.powers, args.expanded_domain)
