"""Compare like-for-like water films with a dry-constrained inner matching sheet."""

import csv
import json
from concurrent.futures import ProcessPoolExecutor
from importlib import import_module, metadata
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np

from .awr2944_asa_radome_openems import BAND, CFG, ROOT, TX_DBM, fdtd, qualifies, scattering

OUT = ROOT / "outputs"
DESIGN = CFG["wet_candidate"]
FILMS = tuple(map(float, DESIGN["films_mm"]))
GRIDS = (0.0125, 0.00625)
BASE = (float(CFG["t_wall_opt_mm"]), 0.0)
TUNED = (float(DESIGN["wall_mm"]), float(DESIGN["liner_mm"]))
FREQ = np.asarray(BAND)


def layer(material: dict[str, float], mm: float) -> Any:
    # Use the native solver's fixed conductivity at 79 GHz on both grids.
    n = np.sqrt(material["epsilon_r"] * (1 - 1j * material["loss_tangent"] * 79 / FREQ))
    phase = 2 * np.pi * FREQ * 1e6 * n * mm / 299792458
    a, b = np.cos(phase), 1j * np.sin(phase)
    return np.array([[a, b / n], [b * n, a]]).transpose(2, 0, 1)


def analytic(wall: float, liner: float, film: float) -> Any:
    matrix = layer(DESIGN["liner"], liner) @ layer(CFG["asa"], wall) @ layer(CFG["water"], film)
    waves = matrix.sum(axis=2)
    den = waves.sum(axis=1)
    return 20 * np.log10(np.abs([(waves[:, 0] - waves[:, 1]) / den, 2 / den]))


def screen() -> dict[str, Any]:
    """Minimax wet loss on the dry-qualified grid with independent thickness errors."""
    step = DESIGN["tolerance_each_mm"]
    grid = {}
    # Include boundaries for all tolerance corners, including an ASA-only control.
    for i, j in product(range(17, 48), range(22)):
        w, b = i * step, j * step
        if w + b > DESIGN["max_stack_mm"] + 1e-9:
            continue
        dry = analytic(w, b, 0)
        if all(qualifies(float(r), float(-2 * t), float(TX_DBM + t)) for r, t in dry.T):
            grid[i, j] = float(max(-2 * analytic(w, b, 0.2)[1]))
    eligible = []
    for i, j in grid:
        if i < 18 or j == 1:
            continue
        values = [
            grid.get((i + dw, j + db)) for dw, db in product((-1, 0, 1), (-1, 0, 1) if j else (0,))
        ]
        if None in values:
            continue
        eligible.append((max(v for v in values if v is not None), i, j))
    worst, a, b = min(eligible)
    bare, c, _ = min(v for v in eligible if not v[2])
    return dict(
        eligible=len(eligible),
        wall_mm=round(a * step, 3),
        liner_mm=round(b * step, 3),
        worst_corner_db=worst,
        bare_best_wall_mm=round(c * step, 3),
        bare_worst_corner_db=bare,
    )


def solve(job: tuple[Path, float, str, float, float, float | None]) -> tuple[Any, Any]:
    root, dz, name, wall, liner, film = job
    path = root / str(dz) / name / str(film)
    return fdtd(path, film, dz, wall=wall, liner=liner)


def run(out: Path = OUT) -> None:
    selected = screen()
    if (selected["wall_mm"], selected["liner_mm"]) != TUNED:
        raise ValueError(f"Check geometry selection {selected}")
    jobs: list[tuple[Path, float, str, float, float, float | None]] = []
    root = out / "openems_dump" / "wet"
    for dz in GRIDS:
        jobs.append((root, dz, "empty", *BASE, None))
        for name, (wall, liner) in [("control", BASE), ("matched", TUNED)]:
            jobs.extend((root, dz, name, wall, liner, f) for f in FILMS)
    rows: list[dict[str, Any]] = []
    responses: dict[tuple[float, str, float], Any] = {}
    with ProcessPoolExecutor(max_workers=3) as pool:
        for job, probe in zip(jobs, pool.map(solve, jobs), strict=True):
            _, dz, model, w, b, h = job
            if h is None:
                reference = probe
                continue
            db, _ = scattering(reference, probe)
            responses[dz, model, h] = db
            print("Solved", dz, model, h, flush=True)
            if dz == GRIDS[-1]:
                for f, (r, t) in zip(BAND, db.T, strict=True):
                    rows.append(
                        dict(
                            model=model,
                            wall_mm=w,
                            liner_mm=b,
                            film_mm=h,
                            ghz=f,
                            s11_db=float(r),
                            s21_db=float(t),
                            two_way_db=float(-2 * t),
                            eirp_dbm=float(TX_DBM + t),
                        )
                    )
    change = max(
        float(np.max(np.abs(v - responses[GRIDS[0], name, film])))
        for (dz, name, film), v in responses.items()
        if dz == GRIDS[-1]
    )
    error = max(
        float(np.max(np.abs(responses[GRIDS[-1], name, film] - analytic(*pair, film))))
        for name, pair in [("control", BASE), ("matched", TUNED)]
        for film in FILMS
    )
    print("Mesh and analytical deltas", change, error, flush=True)
    if change > 0.25 or error > 0.1:
        raise ValueError("Inconsistent RF solution")
    metrics = summarize(rows)
    report = dict(
        status="NATIVE_SOLVER_PASS",
        version=metadata.version("openEMS"),
        scope="Normal incidence. Uniform contiguous layers. Perfect contact. No runoff credited.",
        physical="PHYSICAL_GATE_OPEN",
        gap_mm=CFG["d_gap_opt_mm"],
        grids_mm=GRIDS,
        max_mesh_difference_db=change,
        max_analytic_difference_db=error,
        selection=selected,
        **metrics,
    )
    plot(rows, out)
    with (out / "openems_wet.csv").open("w", newline="", encoding="utf8") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (out / "openems_wet.json").write_text(
        json.dumps(report, allow_nan=False, indent=2) + "\n", "utf8", newline="\n"
    )
    print(report)


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    expected = {(name, film, f) for name in ("control", "matched") for film in FILMS for f in BAND}
    maxima: dict[str, dict[str, float]] = {"control": {}, "matched": {}}
    dry: dict[str, dict[str, float]] = {}
    pairs = {}
    for row in rows:
        name = row["model"]
        h, f = float(row["film_mm"]), float(row["ghz"])
        key = (name, h, f)
        if key not in expected:
            raise ValueError("Unknown or duplicate sample")
        expected.remove(key)
        if (float(row["wall_mm"]), float(row["liner_mm"])) != (
            BASE if name == "control" else TUNED
        ):
            raise ValueError("Mismatched window")
        r, t, loss, power = (float(row[k]) for k in ("s11_db", "s21_db", "two_way_db", "eirp_dbm"))
        if (
            not np.all(np.isfinite([r, t, loss, power]))
            or r >= 0
            or t >= 0
            or abs(loss + 2 * t) > 1e-8
            or abs(power - TX_DBM - t) > 1e-8
        ):
            raise ValueError("Invalid RF values")
        if not h:
            if not qualifies(r, loss, power):
                raise ValueError("Dry gate failed")
            summary = dry.setdefault(name, {})
            for metric, value in (("s11_db", r), ("two_way_db", loss), ("eirp_dbm", power)):
                summary[metric] = max(value, summary.get(metric, value))
        maxima[name][str(h)] = max(loss, maxima[name].get(str(h), 0))
        pairs[key] = loss
    if expected:
        raise ValueError("Incomplete band")
    saving = min(pairs["control", 0.2, f] - pairs["matched", 0.2, f] for f in BAND)
    if saving <= 0:
        raise ValueError("Loss did not improve across band")
    return dict(
        dry_max=dry,
        max_loss_db=maxima,
        min_improvement_db=saving,
        reduction_of_max_db=maxima["control"]["0.2"] - maxima["matched"]["0.2"],
    )


def plot(rows: list[dict[str, Any]], out: Path) -> None:
    plt = import_module("matplotlib.pyplot")
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.8), layout="constrained")
    for model, color, label in [
        ("control", "#556980", "Original ASA"),
        ("matched", "#007769", "ASA + inner sheet"),
    ]:
        for ax, film, title in zip(
            axes[:2], [0.2, 0], ["0.20 mm water film", "Dry window"], strict=True
        ):
            data = [r for r in rows if r["model"] == model and r["film_mm"] == film]
            ax.plot(BAND, [r["two_way_db"] for r in data], label=label, color=color, lw=2.5)
            ax.set(title=title, xlabel="Frequency (GHz)", xlim=(77, 81))
        worst = [
            max(r["two_way_db"] for r in rows if r["film_mm"] == h and r["model"] == model)
            for h in FILMS
        ]
        axes[2].plot(FILMS, worst, marker="o", color=color, label=label)
    axes[2].set(title="Worst loss across band", xlabel="Water thickness (mm)")
    axes[1].axhline(1.5, color="#b5412c", ls="--", label="Dry limit")
    axes[1].set_ylim(bottom=0)
    for ax in axes:
        ax.set_ylabel("Two-way loss (dB)")
        ax.grid(alpha=0.22)
        ax.legend(frameon=False)
    fig.suptitle(
        "openEMS   /   Matched-window study   ·   Normal incidence, uniform films, provisional materials",
        fontsize=14,
    )
    fig.savefig(out / "openems_wet.png", dpi=175)
    plt.close(fig)


if __name__ == "__main__":
    run()
