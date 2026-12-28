"""Discrete design screen for Run 10 coupons, not a supplier tolerance commitment."""

from functools import cache
from itertools import product
from typing import Any

import numpy as np

from .coated_window import COAT, REFINED, oblique, reference

# A cell is 12.5 µm. Test the dry band at boresight and at the selected tilt
# with both polarizations, including the coating thickness limits.
STEP = 0.0125
WALLS = range(110, 125)
LINERS = range(48, 57)


@cache
def dry_limits(i: int, j: int) -> tuple[float, float]:
    geometry = (STEP * i, STEP * j)
    dry = [
        oblique(theta, pol, coat, geometry)
        for theta, pol, coat in product((0, 15), ("TE", "TM"), (0.004, COAT, 0.006))
    ]
    return max(float(db[0].max()) for db in dry), max(float((-2 * db[1]).max()) for db in dry)


def corners(i: int, j: int, radius: int) -> tuple[float, float]:
    probes = [dry_limits(i + a, j + b) for a, b in product((-radius, 0, radius), repeat=2)]
    return max(p[0] for p in probes), max(p[1] for p in probes)


def select() -> dict[str, Any]:
    choices = []
    for i, j in product(WALLS, LINERS):
        r, loss = corners(i, j, 2)
        if r <= -10 and loss <= 1.5:
            wet = float(np.max(-2 * reference(COAT, 0.2, (STEP * i, STEP * j))[1]))
            choices.append((wet, i, j, r, loss))
    if not choices:
        raise ValueError("no dry-qualified coupon")
    nominal, i, j, r, loss = min(choices)
    if (round(i * STEP, 4), round(j * STEP, 4)) != REFINED:
        raise ValueError("re-run the native trial for the new minimum")
    wide_r, wide_loss = corners(i, j, 4)
    return dict(
        screened=len(WALLS) * len(LINERS),
        eligible=len(choices),
        wall_mm=REFINED[0],
        liner_mm=REFINED[1],
        nominal_wet_db=nominal,
        dry_s11_max_db=r,
        dry_loss_max_db=loss,
        tolerance_mm=2 * STEP,
        wide_tolerance_mm=4 * STEP,
        wide_s11_db=wide_r,
        wide_loss_db=wide_loss,
        wet_15deg_db={
            pol: float((-2 * oblique(15, pol, COAT, REFINED, 0.2)[1]).max()) for pol in ("TE", "TM")
        },
        wide_qualified=wide_r <= -10 and wide_loss <= 1.5,
    )


if __name__ == "__main__":
    print(select())
