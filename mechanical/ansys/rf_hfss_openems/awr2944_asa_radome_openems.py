"""Normal-incidence ASA/water coupon. Default analytical reference, optional native FDTD."""

import argparse
import cmath
import csv
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from importlib import import_module, metadata
from math import log10, pi
from pathlib import Path
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parent
CFG = yaml.safe_load((ROOT / "hfss_radome_params.yaml").read_text("utf8"))


# The fixed -4 mm input probe is the nominal patch reference plane. A TEM
# fixture measures propagation and wall reflections, not antenna loading.
PLANE = float(CFG["fixture"]["patch_reference_z_mm"])
BAND = tuple(i / 20 for i in range(1540, 1621))
WALLS = tuple(i / 20 for i in range(18, 47))
GAPS = tuple(float(g) for g in CFG["fixture"]["gap_sweep_mm"])
TX_DBM = 35.23


def transfer(ghz: float, film: float, wall: float | None = None) -> tuple[complex, complex]:
    if film < 0 or not 77 <= ghz <= 81:
        raise ValueError("outside coupon sweep")
    # Tangential E and H transfer matrix, air on both sides, exp(+jwt).
    if wall is None:
        wall = CFG["asa"]["thickness_mm"]
    matrix = np.eye(2, dtype=complex)
    for material, mm in [(CFG["asa"], wall), (CFG["water"], film)]:
        index = cmath.sqrt(material["epsilon_r"] * (1 - 1j * material["loss_tangent"]))
        phase = 2 * pi * ghz * 1e6 * index * mm / 299792458
        a, b = cmath.cos(phase), 1j * cmath.sin(phase)
        matrix = matrix @ np.array([[a, b / index], [index * b, a]])
    den = complex(matrix.sum())
    return complex(matrix[0].sum() - matrix[1].sum()) / den, 2 / den


def loss(ghz: float, film: float) -> float:
    return -20 * log10(abs(transfer(ghz, film)[1]))


def spectrum(t: Any, values: Any, frequencies: tuple[float, ...] | None = None) -> Any:
    phase = np.outer(np.array(frequencies or CFG["frequency_ghz"]) * 1e9, t)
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


def fdtd(
    folder: Path,
    film: float | None,
    dz: float = 0.025,
    *,
    wall: float | None = None,
    gap: float | None = None,
    screening: bool = False,
    liner: float = 0.0,
    coat: float = 0.0,
    surface_step: float | None = None,
    tolerance_run: bool = False,
) -> tuple[Any, Any]:
    wall = float(CFG["asa"]["thickness_mm"]) if wall is None else wall
    gap = float(CFG["d_gap_opt_mm"]) if gap is None else gap
    # Ensure both interfaces fall on mesh lines for all dry and wet cases.
    step = surface_step or dz
    if any(
        abs(mm / delta - round(mm / delta)) > 1e-8
        for delta, values in [(dz, (wall, gap, liner)), (step, (coat, film or 0))]
        for mm in values
    ):
        raise ValueError("geometry is off grid")
    # PEC normal to E and PMC normal to H form a TEM guide along z.
    solver = import_module("openEMS").openEMS(NrTS=400000 if tolerance_run else 60000, EndCriteria=1e-8 if screening else 1e-10)
    cs = import_module("CSXCAD").ContinuousStructure()
    solver.SetCSX(cs)
    # openEMS 0.0.35 truncates the Gaussian at t = +/-9/(2*pi*fc).
    # End the carrier on a zero crossing to suppress the pulse-edge transient.
    bandwidth = 9 * 79e9 / (16.5 * pi) if tolerance_run else 14e9
    solver.SetGaussExcite(79e9, bandwidth)
    pml = "PML_8" if screening else "PML_16"
    solver.SetBoundaryCond(["PEC", "PEC", "PMC", "PMC", pml, pml])
    mesh = cs.GetGrid()
    mesh.SetDeltaUnit(0.001)
    for axis in ("x", "y"):
        # The TEM sheet is uniform in x and y. Refine along the material normal.
        mesh.AddLine(axis, np.linspace(0, 0.4, 3 if tolerance_run else 5))
    z = np.linspace(-9, 12, round(21 / dz) + 1)
    if surface_step is not None:
        # Use exactly the same local grid for empty, bare and coated coupons.
        front = PLANE + gap + wall + liner
        if coat < 0 or not 0 <= (film or 0) <= 0.2 or coat > 0.01:
            raise ValueError("outside refined region")
        lo, hi = front - 0.025, front + 0.225
        local = np.linspace(lo, hi, round(0.25 / step) + 1)
        z = np.concatenate([z[z < lo - 1e-8], local, z[z > hi + 1e-8]])
    mesh.AddLine("z", z)
    if film is not None:
        end = PLANE + gap
        for label, mm in [("liner", liner), ("asa", wall), ("coating", coat), ("water", film)]:
            if mm == 0:
                continue
            prop = CFG["wet_candidate"]["liner"] if label == "liner" else CFG[label]
            sigma = 2 * pi * 79e9 * 8.8541878128e-12 * prop["epsilon_r"] * prop["loss_tangent"]
            mat = cs.AddMaterial(label, epsilon=prop["epsilon_r"], kappa=sigma)
            mat.AddBox([0, 0, end], [0.4, 0.4, end + mm], priority=2)
            end += mm
    # Soft electric current sheet and two non-loading line integrals.
    # Empty-guide subtraction removes the incident field at the reflection probe.
    source = cs.AddExcitation("source", exc_type=0, exc_val=[1, 0, 0])
    source.AddBox([0, 0, -6], [0.4, 0.4, -6])
    for name, probe_z in (("input", PLANE), ("output", 9)):
        cs.AddProbe(name, p_type=0).AddBox([0, 0.2, probe_z], [0.4, 0.2, probe_z])
    folder.mkdir(exist_ok=True, parents=True)
    # The Windows binding leaves the process in its output directory.
    # Restore the caller before reading probes or launching another solve.
    previous = Path.cwd()
    try:
        if solver.Run(str(folder.resolve()), numThreads=1 if screening or tolerance_run else 2) not in (0, None):
            raise RuntimeError("openEMS run failed")
    finally:
        os.chdir(previous)

    def probe(name: str) -> Any:
        t, v = np.loadtxt(folder / name, comments="%", unpack=True)
        if not np.isfinite(v).all() or np.max(np.abs(v)) <= 0:
            raise ValueError("bad probe")
        return spectrum(t, v, BAND)

    return probe("input"), probe("output")


def scattering(reference: tuple[Any, Any], loaded: tuple[Any, Any]) -> tuple[Any, Any]:
    x, y = reference
    if min(np.abs(x).min(), np.abs(y).min()) < 1e-15:
        raise ValueError("empty reference")
    a, b = loaded
    r = (a - x) / x
    db = 20 * np.log10(np.abs(np.array([r, b / y])))
    if not np.isfinite(db).all() or db.max() > 0.1:
        raise ValueError("invalid scattering")
    return db, r


def qualifies(s11: float, loss_db: float, peak_dbm: float) -> bool:
    return s11 <= -10 and 0 <= loss_db <= 1.5 and peak_dbm <= 50


def select(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Minimize worst dry loss over ±0.05 mm wall variation and all tested gaps."""
    grid = {(r["wall_mm"], r["gap_mm"]): r for r in rows}
    if len(rows) != len(grid) or set(grid) != {(w, g) for w in WALLS for g in GAPS}:
        raise ValueError("incomplete geometry sweep")
    options = []
    for i in range(1, len(WALLS) - 1):
        window = [grid[w, g] for w in WALLS[i - 1 : i + 2] for g in GAPS]
        if all(qualifies(r["s11_max_db"], r["two_way_max_db"], r["eirp_max_dbm"]) for r in window):
            options.append(
                (
                    max(r["two_way_max_db"] for r in window),
                    max(r["s11_max_db"] for r in window),
                    WALLS[i],
                )
            )
    if not options:
        raise ValueError("no robust dry wall")
    worst, reflection, wall = min(options)
    # The empty air path rotates reflection phase. Center the allowed gap to
    # maximize bilateral assembly clearance, without ranking numerical noise.
    return dict(
        t_wall_opt_mm=wall,
        d_gap_opt_mm=GAPS[len(GAPS) // 2],
        window_two_way_db=worst,
        window_s11_db=reflection,
    )


def screen_case(task: tuple[Path, float, float, tuple[Any, Any]]) -> dict[str, float]:
    scratch, w, g, ref = task
    case = scratch / f"{w:.2f}_{g:.2f}"
    db, r = scattering(ref, fdtd(case, 0, 0.05, wall=w, gap=g, screening=True))
    result = dict(
        wall_mm=w,
        gap_mm=g,
        s11_max_db=float(max(db[0])),
        two_way_max_db=float(max(-2 * db[1])),
        eirp_max_dbm=float(TX_DBM + max(db[1])),
        phase_79_deg=float(np.angle(r[len(BAND) // 2], deg=True)),
    )
    (case / "result.json").write_text(json.dumps(result, allow_nan=False), encoding="utf8")
    return result


def tune(out: Path) -> dict[str, Any]:
    scratch = out.resolve() / "openems_dump" / "screen"
    scratch.mkdir(parents=True, exist_ok=True)
    ref = fdtd(scratch / "empty", None, 0.05, wall=1.1, gap=1.9, screening=True)
    # The native library changes cwd. Isolate cases in processes, never threads.
    jobs = [(scratch, w, g, ref) for w in WALLS for g in GAPS]
    rows = []
    with ProcessPoolExecutor(max_workers=min(5, os.cpu_count() or 1)) as pool:
        for row in pool.map(screen_case, jobs):
            rows.append(row)
            if row["gap_mm"] == GAPS[-1]:
                print("Finished native wall", row["wall_mm"], flush=True)
    chosen = select(rows)
    report = dict(
        engine="openEMS",
        version=metadata.version("openEMS"),
        grid_mm=0.05,
        status="NATIVE_SOLVER_PASS",
        scope="Dry TEM parameter ranking only. Individual rejected candidates are retained.",
        frequencies_ghz=BAND,
        geometry=rows,
        selection=chosen,
        physical="PHYSICAL_GATE_OPEN",
    )
    (out / "openems_tuning.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n"
    )
    return chosen


def responses(out: Path, native: bool, dz: float) -> dict[float, Any]:
    def run(film: float | None) -> tuple[Any, Any]:
        if native:
            return fdtd(out / "openems_dump" / f"mesh_{dz}" / str(film), film, dz)
        return yee(film, dz)

    ref = run(None)
    return {film: scattering(ref, run(film))[0] for film in CFG["water"]["films_mm"]}


def sweep(out: Path, execute: bool = False, *, reference: bool = False) -> list[dict[str, Any]]:
    out.mkdir(exist_ok=True, parents=True)
    rows = []
    delta = 0.0
    data = {}
    if execute or reference:
        coarse = responses(out, execute, 0.0125)
        data = responses(out, execute, 0.00625)
        delta = max(float(np.max(np.abs(data[k] - v))) for k, v in coarse.items())
        if delta > 0.25:
            raise ValueError(f"mesh refinement discrepancy {delta} dB")
    for film in CFG["water"]["films_mm"]:
        for i, f in enumerate(BAND if execute else CFG["frequency_ghz"]):
            r, t = transfer(f, film)
            row: dict[str, Any] = dict(
                ghz=f,
                wall_mm=CFG["asa"]["thickness_mm"],
                gap_mm=CFG["d_gap_opt_mm"],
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
                    eirp_dbm=TX_DBM + b,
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
        fig, axes = plt.subplots(1, 3, figsize=(14, 4.9), layout="constrained")
        dry = [r for r in rows if r["film_mm"] == 0]
        for ax, key, limit, title in (
            (axes[0], "s11_db", -10, "Dry reflection  ·  S11 (dB)"),
            (axes[1], "two_way_db", 1.5, "Dry two-way loss (dB)"),
        ):
            ax.plot(
                [r["ghz"] for r in dry],
                [r[key] for r in dry],
                color="#006f79",
                lw=2.4,
                label="Tuned wall",
            )
            baseline = [
                20 * log10(abs(transfer(r["ghz"], 0, 2.0)[0]))
                if key == "s11_db"
                else -40 * log10(abs(transfer(r["ghz"], 0, 2.0)[1]))
                for r in dry
            ]
            ax.plot(
                [r["ghz"] for r in dry], baseline, color="#65778d", lw=1.8, label="2 mm analytical"
            )
            ax.axhline(limit, ls="--", color="#bb4623", label=f"Limit {limit:g} dB")
            ax.set_title(title, loc="left")
        for film in data:
            wet = [r for r in rows if r["film_mm"] == film]
            axes[2].plot(
                [r["ghz"] for r in wet], [r["two_way_db"] for r in wet], lw=2, label=f"{film:g} mm"
            )
        axes[2].set_title("Water film  ·  two-way loss (dB)", loc="left")
        for ax in axes:
            ax.legend(loc="best", framealpha=0.95)
            ax.set(xlabel="Frequency (GHz)", xticks=[77, 78, 79, 80, 81], xlim=(77, 81))
            ax.grid(alpha=0.18)
        engine = "openEMS" if execute else "1-D Yee reference"
        fig.suptitle(
            f"{engine}   /   ASA window {CFG['t_wall_opt_mm']:.2f} mm   ·   TEM, normal incidence   ·   physical verification open",
            fontsize=14,
        )
        fig.savefig(out / (prefix + "_s_params.png"), dpi=180)
        plt.close(fig)
        norm = [r for r in rows if r["film_mm"] == 0]
        result = dict(
            status="NATIVE_SOLVER_PASS" if execute else "ANALYTICAL_PASS",
            engine="openEMS" if execute else "Independent 1-D Yee",
            version=metadata.version("openEMS") if execute else np.__version__,
            mesh_change_db=delta,
            meshes_mm=[0.0125, 0.00625],
            frequency_ghz=[r["ghz"] for r in norm],
            t_wall_opt_mm=CFG["t_wall_opt_mm"],
            d_gap_opt_mm=CFG["d_gap_opt_mm"],
            scope="Normal-incidence TEM coupon. Gap referenced to the input plane. Patch loading and housing validation open.",
            dry_limits=dict(s11_db=-10.0, two_way_db=1.5, eirp_dbm=50.0),
            interpreter=sys.executable,
            files=[target, prefix + "_s_params.png"],
            dry_worst_s11_db=max(r["s11_db"] for r in norm),
            dry_max_two_way_db=max(r["two_way_db"] for r in norm),
            max_two_way_db={
                str(f): max(r["two_way_db"] for r in rows if r["film_mm"] == f) for f in data
            },
            dry_targets_met=all(
                qualifies(r["s11_db"], r["two_way_db"], r["eirp_dbm"]) for r in norm
            ),
            avg_cap_dbm=50,
            pre_wall_dbm=TX_DBM,
            max_effective_dbm=max(r["eirp_dbm"] for r in rows),
            physical="PHYSICAL_GATE_OPEN",
        )
        if result["max_effective_dbm"] > 50 or not result["dry_targets_met"]:
            raise ValueError("dry reflection, insertion loss or EIRP gate failed")
        (out / (prefix + "_correlation.json")).write_text(
            json.dumps(result, indent=2) + "\n", "utf8", newline="\n"
        )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--tune", action="store_true")
    mode.add_argument("--openems", action="store_true")
    mode.add_argument("--reference", action="store_true")
    options = parser.parse_args()
    folder = ROOT / "outputs"
    if options.tune:
        print(tune(folder))
        sys.exit(0)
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
