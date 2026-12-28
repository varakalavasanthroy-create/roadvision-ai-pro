"""Run 10C. Discrete TE/TM screen and independent native TEM corners."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from itertools import product
from pathlib import Path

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


def run_corner(task: tuple[Path, int, int, int, int]) -> dict[str, float]:
    root, r, a, b, c = task
    wall, liner, gap = (36 + a * r) / 40, (14 + b * r) / 40, (76 + c * r) / 40
    work = root / f"{r}_{a}_{b}_{c}"
    empty, loaded = [
        fdtd(
            work / label,
            film,
            0.025,
            wall=wall,
            liner=liner,
            gap=gap,
            coat=0.005,
            surface_step=0.005,
        )
        for label, film in (("ref", None), ("dry", 0.0))
    ]
    db, _ = scattering(empty, loaded)
    delta = float(np.abs(db - oblique(0, "TE", 0.005, (wall, liner))).max())
    return dict(
        tolerance_mm=r / 40,
        wall_mm=wall,
        liner_mm=liner,
        gap_mm=gap,
        s11_db=float(db[0].max()),
        two_way_db=float(-2 * db[1].min()),
        max_delta_db=delta,
    )


if __name__ == "__main__":
    directory = Path(sys.argv[1]).resolve()
    directory.mkdir(parents=True)
    print("Discrete maximum S11, IL, wall and liner in 25 um units", select(), flush=True)
    for r in (2, 4):
        print("Analytical", r / 40, corners(36, 14, r), flush=True)
    jobs = [(directory, r, a, b, c) for r in (2, 4) for a, b, c in product((-1, 1), repeat=3)]
    with ProcessPoolExecutor(3) as pool:
        for row in pool.map(run_corner, jobs):
            with (directory / "corners.jsonl").open("a") as stream:
                print(json.dumps(row), file=stream)
