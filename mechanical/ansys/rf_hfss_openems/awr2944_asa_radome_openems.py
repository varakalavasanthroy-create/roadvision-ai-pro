"""Normal-incidence ASA/water coupon. Default analytical reference, optional native FDTD."""

import argparse
import cmath
import csv
import json
import sys
from importlib import import_module, metadata
from math import log10, pi
from pathlib import Path
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parent
CFG = yaml.safe_load((ROOT / "hfss_radome_params.yaml").read_text("utf8"))


def transfer(ghz: float, film: float) -> tuple[complex, complex]:
    if film < 0 or not 77 <= ghz <= 81:
        raise ValueError("outside coupon sweep")
    # Tangential E and H transfer matrix, air on both sides, exp(+jwt).
    matrix = np.eye(2, dtype=complex)
    for material, mm in [(CFG["asa"], CFG["asa"]["thickness_mm"]), (CFG["water"], film)]:
        index = cmath.sqrt(material["epsilon_r"] * (1 - 1j * material["loss_tangent"]))
        phase = 2 * pi * ghz * 1e6 * index * mm / 299792458
        a, b = cmath.cos(phase), 1j * cmath.sin(phase)
        matrix = matrix @ np.array([[a, b / index], [index * b, a]])
    den = complex(matrix.sum())
    return complex(matrix[0].sum() - matrix[1].sum()) / den, 2 / den


def loss(ghz: float, film: float) -> float:
    return -20 * log10(abs(transfer(ghz, film)[1]))


def spectrum(t: Any, values: Any) -> Any:
    phase = np.outer(np.array(CFG["frequency_ghz"]) * 1e9, t)
    return np.exp(-2j * np.pi * phase) @ values


def yee(film: float | None, dz: float) -> tuple[Any, Any]:
    """Independent normal-incidence 1-D Yee grid. Constant sigma at 79 GHz, Mur ends."""
    n = round(21 / dz)
    z = (np.arange(n) + 0.5) * dz - 9
    dt = 0.96 * dz * 0.001 / 299792458.0
    er = np.ones(n)
    sigma = np.zeros(n)
    if film is not None:
        end = 0.0
        for name, thickness in [("asa", CFG["asa"]["thickness_mm"]), ("water", film)]:
            mask = (z >= end) & (z < end + thickness)
            prop = CFG[name]
            er[mask] = prop["epsilon_r"]
            sigma[mask] = 2 * pi * 79e9 * er[mask] * prop["loss_tangent"]
            end += thickness
    a = (er - 0.5 * sigma * dt) / (er + 0.5 * sigma * dt)
    b = 0.96 / (er + 0.5 * sigma * dt)
    t = np.arange(0.0, 0.55e-9, dt)
    wave = np.exp(-(((t - 95e-12) / 22e-12) ** 2)) * np.sin(2 * pi * 79e9 * t)
    e = np.zeros(n)
    h = np.zeros(n - 1)
    sensors = np.empty((len(t), 2))
    for i, amplitude in enumerate(wave):
        left, right = e[1], e[-2]
        h += 0.96 * (e[:-1] - e[1:])
        e[1:-1] = a[1:-1] * e[1:-1] + b[1:-1] * (h[:-1] - h[1:])
        e[round(3 / dz)] += amplitude
        e[0] = left + (0.96 - 1) / 1.96 * (e[1] - e[0])
        e[-1] = right + (0.96 - 1) / 1.96 * (e[-2] - e[-1])
        sensors[i] = e[round(5 / dz)], e[round(18 / dz)]
    if np.max(np.abs(sensors[-100:])) > 1e-5:
        raise ValueError("pulse not settled")
    left_f, right_f = spectrum(t, sensors).T
    return left_f, right_f


def fdtd(folder: Path, film: float | None, dz: float = 0.025) -> tuple[Any, Any]:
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
    mesh.AddLine("z", np.linspace(-9, 12, round(21 / dz) + 1))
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
    # Soft electric current sheet and two non-loading line integrals.
    # Empty-guide subtraction removes the incident field at the reflection probe.
    source = cs.AddExcitation("source", exc_type=0, exc_val=[1, 0, 0])
    source.AddBox([0, 0, -6], [0.4, 0.4, -6])
    for name, z in (("input", -4), ("output", 9)):
        cs.AddProbe(name, p_type=0).AddBox([0, 0.2, z], [0.4, 0.2, z])
    folder.mkdir(exist_ok=True, parents=True)
    if solver.Run(str(folder)) not in (0, None):
        raise RuntimeError("openEMS run failed")

    def probe(name: str) -> Any:
        t, v = np.loadtxt(folder / name, comments="%", unpack=True)
        if not np.isfinite(v).all() or np.max(np.abs(v)) <= 0:
            raise ValueError("bad probe")
        return spectrum(t, v)

    return probe("input"), probe("output")


def responses(out: Path, native: bool, dz: float) -> dict[float, Any]:
    def run(film: float | None) -> tuple[Any, Any]:
        return fdtd(out / f"mesh_{dz}" / str(film), film, dz) if native else yee(film, dz)

    x, y = run(None)
    if min(np.abs(x).min(), np.abs(y).min()) < 1e-15:
        raise ValueError("empty reference")
    result = {}
    for film in CFG["water"]["films_mm"]:
        a, b = run(film)
        db = 20 * np.log10(np.abs(np.array([(a - x) / x, b / y])))
        if not np.isfinite(db).all() or db.max() > 0.1:
            raise ValueError("invalid scattering")
        result[film] = db
    return result


def sweep(out: Path, execute: bool = False, *, reference: bool = False) -> list[dict[str, Any]]:
    out.mkdir(exist_ok=True, parents=True)
    rows = []
    delta = 0.0
    data = {}
    if execute or reference:
        coarse = responses(out, execute, 0.025)
        data = responses(out, execute, 0.0125)
        delta = max(float(np.max(np.abs(data[k] - v))) for k, v in coarse.items())
        if delta > 0.25:
            raise ValueError(f"mesh refinement discrepancy {delta} dB")
    for film in CFG["water"]["films_mm"]:
        for i, f in enumerate(CFG["frequency_ghz"]):
            r, t = transfer(f, film)
            row: dict[str, Any] = dict(
                ghz=f,
                film_mm=film,
                analytic_db=loss(f, film),
                analytic_s11_db=20 * log10(abs(r)),
                fdtd_db=-float(data[film][1, i]) if execute else "OPEN",
            )
            if data:
                a, b = map(float, data[film][:, i])
                row.update(
                    s11_db=a,
                    s21_db=b,
                    two_way_db=-2 * b,
                    eirp_dbm=35.23 + b,
                    reflection_ok=a <= -10,
                    dry_loss_ok=(-2 * b <= 1.5 if film == 0 else None),
                )
            rows.append(row)
    prefix = "openems" if execute else "yee_reference"
    target = prefix + "_s_params.csv" if data else "transmission.csv"
    with (out / target).open("w", newline="", encoding="utf8") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    if data:
        plt = import_module("matplotlib.pyplot")
        fig, axes = plt.subplots(1, 2, figsize=(12, 5), layout="constrained")
        for ax, key, limit in zip(axes, ["s11_db", "two_way_db"], [-10, 1.5], strict=True):
            for film in data:
                ax.plot(
                    CFG["frequency_ghz"],
                    [r[key] for r in rows if r["film_mm"] == film],
                    "o-",
                    label=f"{film} mm film",
                )
            ax.axhline(limit, ls="--", color="gray")
            ax.legend()
            ax.set(
                xlabel="Frequency (GHz)", ylabel="S11 (dB)" if limit < 0 else "Two-way loss (dB)"
            )
            ax.grid(alpha=0.2)
        fig.suptitle(
            ("openEMS" if execute else "1-D Yee reference only") + "   /   ASA radome coupon"
        )
        fig.savefig(out / (prefix + "_s_params.png"), dpi=180)
        plt.close(fig)
        norm = [r for r in rows if r["film_mm"] == 0]
        result = dict(
            status="NATIVE_SOLVER_PASS" if execute else "ANALYTICAL_PASS",
            engine="openEMS" if execute else "Independent 1-D Yee",
            version=metadata.version("openEMS") if execute else np.__version__,
            mesh_change_db=delta,
            interpreter=sys.executable,
            files=[target, prefix + "_s_params.png"],
            dry_worst_s11_db=max(r["s11_db"] for r in norm),
            dry_max_two_way_db=max(r["two_way_db"] for r in norm),
            max_two_way_db={
                str(f): max(r["two_way_db"] for r in rows if r["film_mm"] == f) for f in data
            },
            dry_targets_met=all(r["reflection_ok"] and r["dry_loss_ok"] for r in norm),
            avg_cap_dbm=50,
            pre_wall_dbm=35.23,
            max_effective_dbm=max(r["eirp_dbm"] for r in rows),
            physical="PHYSICAL_GATE_OPEN",
        )
        if result["max_effective_dbm"] > 50:
            raise ValueError("EIRP screen")
        (out / (prefix + "_correlation.json")).write_text(
            json.dumps(result, indent=2) + "\n", "utf8", newline="\n"
        )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--openems", action="store_true")
    mode.add_argument("--reference", action="store_true")
    options = parser.parse_args()
    folder = ROOT / "outputs"
    try:
        for entry in sweep(folder, options.openems, reference=options.reference):
            if entry["ghz"] == 79:
                print(entry)
    except ModuleNotFoundError as exc:
        if options.openems:
            (folder / "openems_correlation.json").write_text(
                json.dumps(
                    dict(
                        status="BLOCKED",
                        missing=exc.name,
                        physical="PHYSICAL_GATE_OPEN",
                        outputs=[],
                    ),
                    indent=2,
                )
                + "\n",
                "utf8",
                newline="\n",
            )
        raise
