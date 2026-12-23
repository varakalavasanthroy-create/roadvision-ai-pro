"""Normal-incidence ASA/water coupon. Default analytical reference, optional native FDTD."""

import argparse
import cmath
import csv
from importlib import import_module
from math import log10, pi
from pathlib import Path
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parent
CFG = yaml.safe_load((ROOT / "hfss_radome_params.yaml").read_text("utf8"))


def loss(ghz: float, film: float) -> float:
    if film < 0 or not 77 <= ghz <= 81:
        raise ValueError("outside coupon sweep")
    # Tangential E and H transfer matrix, air on both sides, exp(+jwt).
    matrix = np.eye(2, dtype=complex)
    for material, mm in [(CFG["asa"], CFG["asa"]["thickness_mm"]), (CFG["water"], film)]:
        index = cmath.sqrt(material["epsilon_r"] * (1 - 1j * material["loss_tangent"]))
        phase = 2 * pi * ghz * 1e6 * index * mm / 299792458
        a, b = cmath.cos(phase), 1j * cmath.sin(phase)
        matrix = matrix @ np.array([[a, b / index], [index * b, a]])
    return -20 * log10(abs(2 / complex(matrix.sum())))


def fdtd(folder: Path, film: float | None) -> list[float]:
    # PEC normal to E and PMC normal to H form a TEM guide along z.
    solver = import_module("openEMS").openEMS(NrTS=30000, EndCriteria=1e-6)
    cs = import_module("CSXCAD").ContinuousStructure()
    solver.SetCSX(cs)
    solver.SetGaussExcite(79e9, 4e9)
    solver.SetBoundaryCond(["PEC", "PEC", "PMC", "PMC", "PML_8", "PML_8"])
    mesh = cs.GetGrid()
    mesh.SetDeltaUnit(0.001)
    for axis in ("x", "y"):
        mesh.AddLine(axis, np.linspace(0, 0.4, 11))
    mesh.AddLine("z", np.linspace(-9, 12, 526))
    if film is not None:
        end = 0.0
        for label, mm in [("asa", CFG["asa"]["thickness_mm"]), ("water", film)]:
            if mm == 0:
                continue
            prop = CFG[label]
            sigma = 2 * pi * 79e9 * 8.8541878128e-12 * prop["epsilon_r"] * prop["loss_tangent"]
            mat = cs.AddMaterial(label, epsilon=prop["epsilon_r"], kappa=sigma)
            mat.AddBox([0, 0, end], [0.4, 0.4, end + mm], priority=2)
            end += mm
    # Matched square cross section. Voltage measured across x, propagation along z.
    ports = []
    for idx, z in enumerate(CFG["hfss"]["ports_mm"]):
        port = solver.AddLumpedPort(
            idx + 1, 376.73, [0, 0, z], [0.4, 0.4, z], "x", 1 if idx == 0 else 0, priority=5
        )
        ports.append(port)
    folder.mkdir(exist_ok=True, parents=True)
    solver.Run(str(folder))
    freq = np.array(CFG["frequency_ghz"]) * 1e9
    for port in ports:
        port.CalcPort(str(folder), freq)
    samples = np.abs(ports[1].uf_tot / ports[0].uf_inc)
    if not np.all(np.isfinite(samples)) or np.any(samples <= 0):
        raise ValueError("invalid FDTD trace")
    return [float(x) for x in samples]


def sweep(out: Path, execute: bool = False) -> list[dict[str, Any]]:
    out.mkdir(exist_ok=True, parents=True)
    reference = fdtd(out / "empty", None) if execute else []
    rows = []
    for film in CFG["water"]["films_mm"]:
        samples = fdtd(out / f"wet_{film}", film) if execute else []
        for i, f in enumerate(CFG["frequency_ghz"]):
            rows.append(
                dict(
                    ghz=f,
                    film_mm=film,
                    analytic_db=loss(f, film),
                    fdtd_db=-20 * log10(samples[i] / reference[i]) if execute else "OPEN",
                )
            )
    with (out / "transmission.csv").open("w", newline="", encoding="utf8") as h:
        writer = csv.DictWriter(h, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--openems", action="store_true")
    options = parser.parse_args()
    for entry in sweep(ROOT / "outputs", options.openems):
        if entry["ghz"] == 79:
            print(entry)
