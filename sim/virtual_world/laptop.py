"""Composite deterministic screens. Unmeasured material, scatter and shock assumptions are SIL only."""

import csv
import math
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from mechanical.ansys.rf_hfss_openems.coated_window import COAT, oblique
from pod.fusion_kalman import warning_policy
from sim.physics.atmosphere import (
    extinction_from_mor,
    mie_size_parameter,
    rain_loss_db,
    transmittance,
)
from virtual_gates.gate1v_optics_heat import cutoff, transient
from virtual_gates.gate2v_pod_radio import surge

ROOT = Path(__file__).resolve().parents[2]
# Reference RCS values in square metres. No class can guarantee an echo.
RCS = {"truck": 40.0, "car": 10.0, "auto": 2.0, "2w": 1.0, "pedestrian": 0.5, "cattle": 1.5}


@dataclass(frozen=True)
class Road:
    target: str = "truck"
    range_m: float = 150.0
    speed_kmh: float = 80.0
    wet: bool = True
    mor: float = 10.0
    rain: float = 0.0
    pupil_mm: float = 5.5
    glare_lux: float = 0.0
    vlt: float = 0.85
    film_mm: float = 0.0
    mud: bool = False
    incidence_deg: float = 0.0
    shock_g: float = 5.0
    tunnel_s: float = 0.0
    cabin_c: float = 38.0
    sun: float = 800.0
    supply: int = 12


@lru_cache
def references() -> dict[float, float]:
    path = ROOT / "mechanical/ansys/rf_hfss_openems/outputs/openems_drainage.csv"
    peaks: dict[float, float] = {}
    with path.open() as f:
        for r in csv.DictReader(f):
            if float(r["coat_mm"]) == 0.005 and 77 <= float(r["ghz"]) <= 81:
                film = float(r["film_mm"])
                peaks[film] = max(peaks.get(film, 0.0), float(r["two_way_db"]))
    if not {0.0, 0.1, 0.2} <= peaks.keys():
        raise ValueError("missing openEMS calibration")
    return peaks


def wall(film: float, angle: float, mud: bool) -> float:
    # Anchor peaks to the normal-incidence native solve. The extra angle, deposit
    # and >200 um film losses are transfer-matrix deltas, not additional FDTD data.
    def peak(a: float, t: float, dirty: bool) -> float:
        return float(
            max(
                -2
                * oblique(a, "TE", COAT, (1.4625, 0.65), t, deposit="mud" if dirty else "none")[1]
            )
        )

    anchor = min(film, 0.2)
    table = references()
    keys = sorted(table)
    measured = float(np.interp(anchor, keys, [table[k] for k in keys]))
    return max(0.0, measured + peak(angle, film, mud) - peak(0.0, anchor, False))


@lru_cache
def heat(cabin: float, sun: float) -> dict[str, Any]:
    return transient(cabin, sun, regulated=True)


def simulate(s: Road) -> dict[str, Any]:
    if (
        s.target not in RCS
        or s.supply not in (12, 24)
        or not (
            10 <= s.mor <= 200
            and 5 <= s.pupil_mm <= 6.5
            and 0.85 <= s.vlt <= 1
            and 0 <= s.film_mm <= 0.5
            and 0 <= s.incidence_deg <= 30
            and 5 <= s.shock_g <= 15
            and 38 <= s.cabin_c <= 45
            and 800 <= s.sun <= 1000
            and 0 <= s.glare_lux <= 100000
            and 0 <= s.rain <= 100
            and 0 <= s.tunnel_s <= 600
            and 8 <= s.range_m <= 150
            and 0 < s.speed_kmh <= 120
        )
    ):
        raise ValueError("scenario outside screening envelope")
    v = s.speed_kmh / 3.6
    optical = transmittance(extinction_from_mor(s.mor), s.range_m) * s.vlt
    # Empirical veiling-light proxy, fixed 5 degree source; no full Mie or retinal solve.
    stray = 10 * s.glare_lux / 25 * (s.pupil_mm / 5) ** 2
    il = wall(s.film_mm, s.incidence_deg, s.mud)
    veto = il - references()[0.0] >= 2
    frames = []
    for i in range(3):
        r = s.range_m - i * v / 40
        # 25 dB clean reference for 10 m² at 100 m; R^-4 range law.
        snr = (
            25
            + 10 * math.log10(RCS[s.target] / 10)
            - 40 * math.log10(r / 100)
            - rain_loss_db(s.rain, r)
            - il
        )
        frames.append(dict(t_ms=25 * i, range_m=r, snr_db=snr, doppler_hz=2 * v * 79e9 / 299792458))
    ok = not veto and all(row["snr_db"] >= 12 for row in frames)
    policy = warning_policy(s.speed_kmh, 0.35 if s.wet else 0.7)
    # 200 Hz finite half-sine shock and damped, delayed brow transfer.
    shock = [s.shock_g * math.sin(math.pi * n / 8) for n in range(9)]
    err = 0.2 + 20 * s.tunnel_s / 1000
    squint = [
        math.degrees(math.asin(math.sin(math.radians(s.incidence_deg)) * 79 / f)) - s.incidence_deg
        for f in (77, 81)
    ]
    return dict(
        scenario=asdict(s),
        mie_size=mie_size_parameter(8e-6, 525e-9),
        optical=optical,
        glare_proxy_cd_m2=stray,
        contrast=optical / (1 + stray / 15),
        beam_squint_deg=squint,
        radar=frames,
        wall_loss_db=il,
        wet_veto=veto,
        lock_ms=50 if ok else None,
        braking=asdict(policy),
        chassis_g=shock,
        brow_g=[0.0] + [q * 0.4 for q in shock[:-1]],
        holdover_ms=err,
        synchronized=err < 1,
        thermal=heat(s.cabin_c, s.sun),
        power=surge(s.supply, 101 if s.supply == 12 else 202, 4.0, 350, 85),
    )


def suite() -> dict[str, Any]:
    cases = [
        Road(),
        Road("auto", 60, 35, False, 200),
        Road("2w", 35, 45, rain=50, film_mm=0.1),
        Road("pedestrian", 34, 65, mor=60, pupil_mm=6.5, glare_lux=50000),
        Road(
            "car",
            60,
            60,
            film_mm=0.5,
            mud=True,
            incidence_deg=30,
            shock_g=15,
            tunnel_s=40,
            cabin_c=45,
            sun=1000,
            supply=24,
        ),
        Road("cattle", 80, 75, film_mm=0.2, shock_g=8, rain=50),
    ]
    return dict(cases=[simulate(s) for s in cases], cutoff=cutoff(), anchors=references())
