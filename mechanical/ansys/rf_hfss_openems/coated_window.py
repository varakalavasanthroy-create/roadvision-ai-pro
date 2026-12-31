"""Run 10. Identical water-film controls and conditional drainage states, TEM only."""

import argparse
import csv
import json
from concurrent.futures import ProcessPoolExecutor
from importlib import import_module, metadata
from pathlib import Path
from typing import Any

import numpy as np

from .awr2944_asa_radome_openems import BAND, CFG, TX_DBM, fdtd, qualifies, scattering
from .wet_radome import DESIGN, OUT, TUNED, layer
from .wet_radome_mitigation import droplets

COAT = float(CFG["coating"]["thickness_mm"])
FILMS = (0.0, 0.005, 0.01, 0.025, 0.05, 0.1, 0.2)
MESHES = ((0.0125, 0.005), (0.00625, 0.0025))
CASES = [(0.0, 0.0), (0.0, 0.2)] + [(COAT, h) for h in FILMS]
Geometry = tuple[float, float]
REFINED: Geometry = (1.4625, 0.65)
Job = tuple[Path, float, float, float, float | None, Geometry]


def reference(coat: float, film: float, geometry: Geometry = TUNED) -> Any:
    wall, liner = geometry
    matrix = (
        layer(DESIGN["liner"], liner)
        @ layer(CFG["asa"], wall)
        @ layer(CFG["coating"], coat)
        @ layer(CFG["water"], film)
    )
    waves = matrix.sum(axis=2)
    den = waves.sum(axis=1)
    return 20 * np.log10(np.abs([(waves[:, 0] - waves[:, 1]) / den, 2 / den]))


def solve(job: Job) -> tuple[Any, Any]:
    root, dz, step, coat, h, geometry = job
    wall, liner = geometry
    case = root / f"{dz}_{step}" / f"{coat}_{h}"
    return fdtd(case, h, dz, wall=wall, liner=liner, coat=coat, surface_step=step)


def run(geometry: Geometry = TUNED) -> None:
    root = OUT / "openems_dump" / ("run10" if geometry == TUNED else "run10_refined")
    jobs: list[Job] = []
    for dz, step in MESHES:
        jobs.append((root, dz, step, 0.0, None, geometry))
        jobs.extend((root, dz, step, coat, h, geometry) for coat, h in CASES)
    results: dict[tuple[float, float, float], Any] = {}
    with ProcessPoolExecutor(max_workers=3) as pool:
        for task, probes in zip(jobs, pool.map(solve, jobs), strict=True):
            _, dz, step, c, film, _ = task
            if film is None:
                ref = probes
                continue
            values, _ = scattering(ref, probes)
            results[dz, c, film] = values
            print(
                "Solved",
                dz,
                c,
                film,
                "analytic delta",
                np.max(np.abs(values - reference(c, film, geometry))),
                flush=True,
            )
    publish(results, geometry)


def oblique(
    tilt: float, polarization: str, coat: float, geometry: Geometry = TUNED, film: float = 0.0,
    *, deposit: str = "none",
) -> Any:
    """Air/liner/ASA/coating/film/air plane-wave screen with tangential admittances."""
    # Screening assumptions only. Thickness in mm, real permittivity and tan(delta).
    deposits = {"none": (0.0,1.0,0.0), "dust": (0.1,3.0,0.03), "mud": (0.2,8.0,0.25)}
    if (
        deposit not in deposits or polarization not in ("TE", "TM")
        or not 0 <= tilt < 90
        or not 0 <= coat <= 0.006
        or not 0 <= film <= 0.5
    ):
        raise ValueError("incidence or coating")
    depth, er, loss = deposits[deposit]
    f = np.asarray(BAND)
    s = np.sin(np.deg2rad(tilt))
    cos = np.sqrt(1 - s * s)
    y0 = cos if polarization == "TE" else 1 / cos
    m = np.broadcast_to(np.eye(2, dtype=complex), (len(f), 2, 2))
    for mat, mm in [
        (DESIGN["liner"], geometry[1]),
        (CFG["asa"], geometry[0]),
        (CFG["coating"], coat),
        (CFG["water"], film),
        ({"epsilon_r": er, "loss_tangent": loss}, depth),
    ]:
        if mm == 0:
            continue
        eps = mat["epsilon_r"] * (1 - 1j * mat["loss_tangent"] * 79 / f)
        kz = np.sqrt(eps - s * s)
        y = (kz if polarization == "TE" else eps / kz) / y0
        phase = 2 * np.pi * f * 1e6 * kz * mm / 299792458
        a, b = np.cos(phase), 1j * np.sin(phase)
        m = m @ np.array([[a, b / y], [b * y, a]]).transpose(2, 0, 1)
    waves = m.sum(axis=2)
    den = waves.sum(axis=1)
    return 20 * np.log10(np.abs([(waves[:, 0] - waves[:, 1]) / den, 2 / den]))


def drainage(geometry: Geometry = TUNED) -> dict[str, Any]:
    """Rank feasible slope/contact targets. No water removal inferred from bead motion."""
    records = []
    tol = CFG["coating"]["tolerance_mm"]
    for tilt in (15, 20, 25, 30):
        dry = [
            oblique(tilt, pol, h, geometry)
            for pol in ("TE", "TM")
            for h in (COAT - tol, COAT, COAT + tol)
        ]
        reflection = max(float(np.max(pair[0])) for pair in dry)
        insertion = max(float(np.max(-2 * pair[1])) for pair in dry)
        # Steady laminar sheet at the bottom of a 38 mm coupon with no top-edge inflow.
        # 50 mm/h incident flux normal to the face, viscosity 1 mPa s. No wind.
        flow = (50e-3 / 3600) * 0.038
        sheet = 1000 * (3 * 0.001 * flow / (1000 * 9.80665 * np.cos(np.deg2rad(tilt)))) ** (1 / 3)
        for contact in (110, 130, 150):
            coverage, ratio, _ = droplets(tilt, contact)
            records.append(
                dict(
                    tilt_deg=tilt,
                    contact_deg=contact,
                    projected_fraction=coverage,
                    drive_over_pinning=ratio,
                    estimated_sheet_mm=float(sheet),
                    worst_dry_s11_db=reflection,
                    worst_dry_two_way_db=insertion,
                    feasible=bool(ratio > 1 and reflection <= -10 and insertion <= 1.5),
                )
            )
    eligible = [r for r in records if r["feasible"]]
    if not eligible:
        raise ValueError("no angle meets dry TE/TM and mobility screens")
    return dict(
        scope="ANALYTICAL_PASS",
        selection=max(eligible, key=lambda r: float(r["drive_over_pinning"])),
        cases=records,
    )


def analyze(
    results: dict[tuple[float, float, float], Any],
    geometry: Geometry = TUNED,
) -> tuple[list[dict[str, float]], dict[str, Any]]:
    if set(results) != {(dz, c, h) for dz, _ in MESHES for c, h in CASES}:
        raise ValueError("incomplete surface sweep")
    coarse, fine = (m[0] for m in MESHES)
    rows = []
    mesh_error = analytic_error = 0.0
    for c, h in CASES:
        a, b = results[coarse, c, h], results[fine, c, h]
        for pair in (a, b):
            if (
                pair.shape != (2, len(BAND))
                or not np.isfinite(pair).all()
                or pair.max() > 0
                or np.any(np.sum(10 ** (pair / 10), axis=0) > 1.0001)
            ):
                raise ValueError("invalid or active coupon")
        mesh_error = max(mesh_error, float(np.max(np.abs(a - b))))
        analytic_error = max(analytic_error, float(np.max(np.abs(b - reference(c, h, geometry)))))
        for freq, (r, t) in zip(BAND, b.T, strict=True):
            if not h and not qualifies(r, -2 * t, TX_DBM + t):
                raise ValueError("dry limit exceeded")
            rows.append(
                dict(
                    ghz=freq,
                    coat_mm=c,
                    film_mm=h,
                    s11_db=float(r),
                    s21_db=float(t),
                    two_way_db=float(-2 * t),
                    eirp_dbm=float(TX_DBM + t),
                )
            )
    if mesh_error > 0.25 or analytic_error > 0.1:
        raise ValueError("mesh or analytical mismatch")
    maxima = {str(h): float(np.max(-2 * results[fine, COAT, h][1])) for h in FILMS}
    control = float(np.max(-2 * results[fine, 0.0, 0.2][1]))
    previous = json.loads((OUT / "openems_wet.json").read_text("utf8"))["max_loss_db"]["matched"][
        "0.2"
    ]
    if geometry == TUNED and abs(control - previous) > 0.05:
        raise ValueError("control mismatch")
    dry = results[fine, COAT, 0.0]
    # Use the same frequency for wet and dry. The 2 dB index is a proxy only.
    deltas = {str(h): float(np.max(-2 * (results[fine, COAT, h][1] - dry[1]))) for h in FILMS}
    report = dict(
        status="NATIVE_SOLVER_PASS",
        scope="TEM uniform films. Thickness is prescribed, never a runoff prediction.",
        physical="PHYSICAL_GATE_OPEN",
        wet_qualification="OPEN",
        solver="openEMS",
        wall_mm=geometry[0],
        liner_mm=geometry[1],
        gap_mm=CFG["d_gap_opt_mm"],
        coating=CFG["coating"],
        frequencies_ghz=BAND,
        grids_mm=MESHES,
        max_mesh_change_db=mesh_error,
        max_analytic_error_db=analytic_error,
        uncoated_control_db=control,
        coated_minus_control_db=maxima["0.2"] - control,
        coated_max_two_way_db=maxima,
        worst_extra_loss_over_dry_db=deltas,
        dry_s11_db=float(np.max(dry[0])),
        max_effective_eirp_dbm=float(TX_DBM + np.max(dry[1])),
        drainage_screen=drainage(geometry),
        improvement_vs_run9_db=previous - maxima["0.2"],
    )
    return rows, report


def publish(results: dict[tuple[float, float, float], Any], geometry: Geometry = TUNED) -> None:
    rows, report = analyze(results, geometry)
    prefix = "openems_coated" if geometry == TUNED else "openems_drainage"
    report["version"] = metadata.version("openEMS")
    with (OUT / f"{prefix}.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (OUT / f"{prefix}.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", "utf8", newline="\n"
    )
    plt = import_module("matplotlib.pyplot")
    fig, (left, right) = plt.subplots(1, 2, figsize=(12, 5), layout="constrained")
    fine = MESHES[-1][0]
    for h in reversed(FILMS):
        left.plot(BAND, -2 * results[fine, COAT, h][1], label=f"{h * 1000:g} µm", lw=2)
    left.plot(BAND, -2 * results[fine, 0.0, 0.2][1], "k--", lw=1.2, label="Bare 200 µm")
    left.set(
        xlabel="Frequency (GHz)",
        ylabel="Round-trip loss (dB)",
        title="Imposed water film on coated window",
        xlim=(77, 81),
    )
    left.legend(fontsize=8, ncol=2, loc="center right")
    right.plot(
        [h * 1000 for h in FILMS],
        list(report["worst_extra_loss_over_dry_db"].values()),
        "o-",
        lw=2,
        color="#00726e",
    )
    right.axhline(2, color="#aa4321", ls="--", label="2 dB telemetry reference")
    right.set(
        xlabel="Residual film (µm)",
        ylabel="Worst increase from dry (dB)",
        title="Conditional loss, no runoff credit",
    )
    right.legend(loc="upper left")
    for ax in (left, right):
        ax.grid(alpha=0.2)
    fig.suptitle(
        f"Run 10   ·   openEMS   /   5 µm coating, {geometry[0]:g} mm ASA, {geometry[1]:g} mm liner   ·   normal incidence"
    )
    fig.savefig(OUT / f"{prefix}.png", dpi=175)
    plt.close(fig)
    print(report["coated_max_two_way_db"], report["drainage_screen"]["selection"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refined", action="store_true")
    run(REFINED if parser.parse_args().refined else TUNED)
