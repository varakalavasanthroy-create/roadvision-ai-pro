"""Run 10C. Discrete TE/TM screen and independent native TEM corners."""

import json
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np

from .awr2944_asa_radome_openems import fdtd, scattering
from .coated_window import oblique


@cache
def limit(i: int, j: int) -> tuple[float, float]:
    pairs = [
        oblique(angle, pol, coat, (i / 40, j / 40))
        for angle, pol, coat in product((0, 15), ("TE", "TM"), (0.004, 0.006))
    ]
    return max(float(x[0].max()) for x in pairs), max(float(-2 * x[1].min()) for x in pairs)


def corners(i: int, j: int, r: int) -> tuple[float, float]:
    probes = [limit(i + a, j + b) for a, b in product((-r, 0, r), repeat=2)]
    return max(x[0] for x in probes), max(x[1] for x in probes)


def select() -> tuple[float, float, int, int]:
    return min(
        (*corners(i, j, 4), i, j)
        for i, j in product(range(36, 71), range(6, 46))
        if i + j + 8 <= 91 and corners(i, j, 4)[1] <= 1.5
    )


MAX_STEPS = 400000
DESIGNS = {"dry": (36, 14), "wet50": (60, 27), "wet100": (36, 17)}


def terminal(log: str) -> tuple[int, float]:
    """Require an explicit native energy stop, never infer it from probe length."""
    rows = re.findall(r"Timestep:\s*(\d+).*?Energy:.*?\(-\s*([\d.]+)dB\)", log)
    finished = re.findall(r"Time for (\d+) iterations", log)
    if not rows or len(finished) != 1 or "before the end-criteria" in log:
        raise ValueError("missing or capped native result")
    step, level = rows[-1]
    db = -float(level)
    if step != finished[0] or not 0 < int(step) < MAX_STEPS or not np.isfinite(db) or db > -100:
        raise ValueError("energy stop not verified")
    return int(step), db


def native(
    work: Path, film: float | None, dz: float, wall: float, liner: float, gap: float
) -> tuple[Any, int, float]:
    work.mkdir(parents=True)
    log = work / "solver.log"
    # Run in a dedicated worker. C++ writes to the process file descriptors.
    with log.open("w") as stream:
        stdout, stderr = os.dup(1), os.dup(2)
        try:
            os.dup2(stream.fileno(), 1)
            os.dup2(stream.fileno(), 2)
            data = fdtd(
                work,
                film,
                dz,
                wall=wall,
                liner=liner,
                gap=gap,
                coat=0.005,
                surface_step=dz / 5,
                tolerance_run=True,
            )
        finally:
            for saved, fd in ((stdout, 1), (stderr, 2)):
                os.dup2(saved, fd)
                os.close(saved)
    step, energy = terminal(log.read_text())
    return data, step, energy


def run_corner(task: tuple[Path, str, int, int, int, int, float]) -> dict[str, Any]:
    root, name, r, a, b, c, dz = task
    i, j = DESIGNS[name]
    wall, liner, gap = (i + a * r) / 40, (j + b * r) / 40, (76 + c * r) / 40
    work = root / f"{name}_{r}_{a}_{b}_{c}_{dz}"
    record: dict[str, Any] = dict(
        design=name, tolerance_mm=r / 40, wall_mm=wall, liner_mm=liner, gap_mm=gap, bulk_mm=dz
    )
    ref, steps, energy = native(work / "ref", None, dz, wall, liner, gap)
    record["ref"] = {"steps": steps, "energy_db": energy}
    for label, film in (("dry", 0.0), ("wet", 0.2)):
        data, steps, energy = native(work / label, film, dz, wall, liner, gap)
        db, _ = scattering(ref, data)
        np.save(work / f"{label}.npy", db)
        delta = float(np.abs(db - oblique(0, "TE", 0.005, (wall, liner), film)).max())
        record[label] = dict(
            steps=steps,
            energy_db=energy,
            s11_db=float(db[0].max()),
            two_way_db=float(-2 * db[1].min()),
            max_delta_db=delta,
        )
    return record


TRIALS = (("dry", 2), ("dry", 4), ("wet50", 2), ("wet100", 4))
GRIDS = (0.025, 0.0125)


def select_wet(r: int) -> tuple[float, int, int]:
    """Minimize worst normal-incidence film loss among dry-feasible designs."""
    choices = []
    for i, j in product(range(36, 81), range(5, 52)):
        if i + j + 2 * r > 91:
            continue
        reflection, loss = corners(i, j, r)
        if reflection <= -10 and loss <= 1.5:
            wet = max(
                float(-2 * oblique(0, "TE", 0.005, ((i + a) / 40, (j + b) / 40), 0.2)[1].min())
                for a, b in product((-r, 0, r), repeat=2)
            )
            choices.append((wet, i, j))
    return min(choices)


def offsets(name: str) -> list[tuple[int, int, int]]:
    points = [(a, b, c) for a, b, c in product((-1, 1), repeat=3)]
    # The worst wet point of the three-level matrix grid may be on an edge.
    if name != "wet50":
        points.append((0, -1, 0))
    return points


def summarize(directory: Path) -> list[dict[str, Any]]:
    """Reject incomplete sweeps. Compare complex-wave amplitudes in dB at every frequency."""
    records = [json.loads(line) for line in (directory / "corners.jsonl").read_text().splitlines()]
    index = {
        (
            row["design"],
            row["tolerance_mm"],
            row["wall_mm"],
            row["liner_mm"],
            row["gap_mm"],
            row["bulk_mm"],
        ): row
        for row in records
    }
    if len(index) != len(records) or len(records) != sum(len(offsets(n)) for n, _ in TRIALS) * len(
        GRIDS
    ):
        raise ValueError("incomplete or duplicate sweep")
    result = []
    for name, r in TRIALS:
        i, j = DESIGNS[name]
        for a, b, c in offsets(name):
            key = (name, r / 40, (i + a * r) / 40, (j + b * r) / 40, (76 + c * r) / 40)
            dirs = [directory / f"{name}_{r}_{a}_{b}_{c}_{dz}" for dz in GRIDS]
            for dz, folder in zip(GRIDS, dirs, strict=True):
                row = index[(*key, dz)]
                for label in ("ref", "dry", "wet"):
                    step, db = terminal((folder / label / "solver.log").read_text())
                    if (step, db) != (row[label]["steps"], row[label]["energy_db"]):
                        raise ValueError("log and result disagree")
            fine = index[(*key, GRIDS[-1])]
            fine["coarse"] = {
                label: index[(*key, GRIDS[0])][label] for label in ("ref", "dry", "wet")
            }
            for label, film in [("dry", 0.0), ("wet", 0.2)]:
                coarse, refined = [
                    np.load(folder / f"{label}.npy", allow_pickle=False) for folder in dirs
                ]
                if any(m.shape != (2, 81) or not np.isfinite(m).all() for m in (coarse, refined)):
                    raise ValueError("invalid spectra")
                matrix = oblique(0, "TE", 0.005, (key[2], key[3]), film)
                error = float(np.abs(matrix - refined).max())
                difference = float(np.abs(coarse - refined).max())
                stats = fine[label]
                if not np.allclose(
                    [refined[0].max(), -2 * refined[1].min(), error],
                    [stats["s11_db"], stats["two_way_db"], stats["max_delta_db"]],
                ):
                    raise ValueError("spectra and result disagree")
                if max(difference, error) > 0.25:
                    raise ValueError("mesh or matrix disagreement")
                stats["mesh_delta_db"] = difference
            result.append(fine)
    return result


if __name__ == "__main__":
    directory = Path(sys.argv[1]).resolve()
    directory.mkdir(parents=True)
    if select()[2:] != DESIGNS["dry"] or any(
        select_wet(r)[1:] != DESIGNS[n] for n, r in TRIALS if n != "dry"
    ):
        raise ValueError("review candidate selection")
    jobs = [
        (directory, name, r, a, b, c, dz)
        for dz in GRIDS
        for name, r in TRIALS
        for a, b, c in offsets(name)
    ]
    with ProcessPoolExecutor(4) as pool:
        for row in pool.map(run_corner, jobs):
            with (directory / "corners.jsonl").open("a") as stream:
                print(json.dumps(row), file=stream)
    (directory / "fine.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in summarize(directory))
    )
