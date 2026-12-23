"""Reduced load-path checks and independent CalculiX beam coupons, in SI."""

import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def loads() -> dict[str, float]:
    q = 0.5 * 1.225 * (120 / 3.6) ** 2
    hz = [5, 20, 80, 200, 500]
    density = [0.002, 0.015, 0.015, 0.003, 0.0005]
    variance = sum(
        (hz[i] - hz[i - 1]) * (density[i] + density[i - 1]) / 2 for i in range(1, len(hz))
    )
    return {
        "drag": q * 0.115 * 0.042 * 1.2,
        "lift": q * 0.115 * 0.068 * 0.6,
        "vibration": 3 * math.sqrt(variance) * 0.340 * 9.80665 * 2,
        "drop": 2 * 0.340 * 9.80665 * (1.5 + 0.003) / 0.003,
    }


def prepare(out: Path) -> None:
    out.mkdir(exist_ok=True, parents=True)
    force = loads()
    with (out / "loads.csv").open("w", newline="", encoding="utf8") as handle:
        w = csv.writer(handle)
        w.writerow(["path", "case", "force_x_n", "force_z_n", "root_normal_pa", "tip_lateral_m"])
        for name, width, depth, young in [
            ("key", 0.016, 0.008, 2.5e9),
            ("tether", 0.008, 0.004, 69e9),
        ]:
            length = 0.012
            for case in ("aero", "vibration", "drop"):
                x, z = force["drag"], force["lift"] + force.get(case, 0.0)
                stress = z / (width * depth) + 6 * x * length / (depth * width**2)
                tip = x * length**3 / (3 * young * (depth * width**3 / 12))
                w.writerow([name, case, x, z, stress, tip])
                deck = f"""*HEADING
D5 isolated {name} | {case} equivalent-static coupon | SI
*NODE
1,0,0,0
2,0,0,{length / 2}
3,0,0,{length}
*ELEMENT,TYPE=B32,ELSET=LUG
1,1,2,3
*MATERIAL,NAME=SOLID
*ELASTIC
{young},0.33
*BEAM SECTION,ELSET=LUG,MATERIAL=SOLID,SECTION=RECT
{width},{depth}
1.,0.,0.
*BOUNDARY
1,1,6
*STEP
*STATIC
*CLOAD
3,1,{x}
3,3,{z}
*NODE FILE
U
*EL FILE
S
*END STEP
"""
                (out / f"{name}_{case}.inp").write_text(deck, encoding="ascii")
    with (out / "fit_screen.csv").open("w", newline="", encoding="utf8") as handle:
        w = csv.writer(handle)
        w.writerow(["head_width_mm", "clamp_n", "pad_pa"])
        for width_mm in (134, 145, 156):
            clamp = 3 * 1.65e9 * (0.006 * 0.004**3 / 12) * ((width_mm - 130) / 2000) / 0.12**3
            w.writerow([width_mm, clamp, (0.4 * 0.044 * 9.80665 / 2 + 0.1 * clamp) / 55e-6])
    fit = out / "fit.csv"
    if fit.exists():
        with fit.open(encoding="ascii") as raw:
            data = [[float(field) for field in row] for row in csv.reader(raw)]
        if (
            len(data) != 3
            or any(
                len(row) != 3 or any(not math.isfinite(x) or x <= 0 for x in row) for row in data
            )
            or [row[0] for row in data] != [134, 145, 156]
        ):
            raise ValueError("malformed MAPDL fit results")
        print("MAPDL fit peaks", max(row[1] for row in data), max(row[2] for row in data))


if __name__ == "__main__":
    prepare(ROOT / "outputs")
    print("Equivalent forces (N)", loads())
