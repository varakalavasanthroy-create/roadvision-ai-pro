"""Forward models only. No enhancement or reconstruction in the detection path."""

from dataclasses import dataclass
from functools import cache
from importlib import import_module
from math import isfinite, pi, sin
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from mechanical.ansys.rf_hfss_openems.coated_window import COAT, oblique
from pod.fusion_kalman import warning_policy
from sim.physics.atmosphere import (
    extinction_from_mor,
    mie_size_parameter,
    rain_loss_db,
    transmittance,
)
from sim.physics.glare_optics import defocus_blur, disability_glare
from virtual_gates import BADGE
from virtual_gates.gate1v_optics_heat import transient
from virtual_gates.gate2v_pod_radio import surge


@cache
def mie_cross_section() -> float:
    """Monodisperse 10 µm radius water spheres at 550 nm, nonabsorbing, m=1.333."""
    special = import_module("scipy.special")
    x = mie_size_parameter(10e-6, 550e-9)
    m = 1.333
    n = np.arange(1, int(x + 4 * x ** (1 / 3) + 3) + 1)
    j, y = special.spherical_jn, special.spherical_yn
    u = x * j(n, x)
    du = j(n, x) + x * j(n, x, True)
    v = m * x * j(n, m * x)
    dv = j(n, m * x) + m * x * j(n, m * x, True)
    w = u + 1j * x * y(n, x)
    dw = du + 1j * (y(n, x) + x * y(n, x, True))
    a = (m * v * du - u * dv) / (m * v * dw - w * dv)
    b = (v * du - m * u * dv) / (v * dw - m * w * dv)
    return float(2 * pi * (10e-6 / x) ** 2 * np.sum((2 * n + 1) * (a + b).real))


@dataclass(frozen=True)
class Weather:
    mor_m: float
    film_mm: float
    pupil_mm: float
    shock_g: float
    cabin_c: float
    solar: float
    tunnel: bool

    def __post_init__(self) -> None:
        for v, lo, hi in [
            (self.mor_m, 10, 200),
            (self.film_mm, 0.1, 0.5),
            (self.pupil_mm, 5, 6.5),
            (self.shock_g, 5, 15),
            (self.cabin_c, 38, 45),
            (self.solar, 800, 1000),
        ]:
            if not lo <= v <= hi:
                raise ValueError("outside modeled weather envelope")


def simulate(w: Weather) -> dict[str, Any]:
    density = extinction_from_mor(w.mor_m) / mie_cross_section()
    path = 80.0
    lux, veil, contrast = disability_glare(200000, 2, 6, 10)
    wet, dry = (warning_policy(80, mu) for mu in (0.35, 0.70))
    shock = [w.shock_g * sin(pi * i / 4) for i in range(5)]  # 20 ms, 200 Hz
    wet_loss = max(
        float(np.max(-2 * oblique(15, p, COAT, film=w.film_mm, deposit="mud")[1]))
        for p in ("TE", "TM")
    )
    return dict(
        droplets_m3=density,
        transmission=transmittance(density * mie_cross_section(), path),
        film_mm=w.film_mm,
        wet_mud_db=wet_loss,
        radar_total_db=wet_loss + rain_loss_db(50, path),
        lux=lux,
        veil_cd_m2=veil,
        contrast_ratio=contrast,
        blur_deg=defocus_blur(w.pupil_mm, 2000, path)[0],
        dry_m=dry.ssd_m,
        wet_m=wet.ssd_m,
        wet_s=wet.horizon_s,
        shock_g=shock,
        gnss_speed_mps=None if w.tunnel else 80 / 3.6,
        temple_upper_c=transient(w.cabin_c, w.solar, regulated=True)["upper_c"],
        clamp_v=surge(24, 174, 4, 350, 125)["clamp_v"],
    )


def regression() -> dict[str, Any]:
    rows = [
        simulate(
            Weather(
                200 - 190 * i / 4,
                0.1 * (i + 1),
                5 + 1.5 * i / 4,
                5 + 10 * i / 4,
                38 + 7 * i / 4,
                800 + 50 * i,
                i % 2 == 1,
            )
        )
        for i in range(5)
    ]
    ok = all(
        r["dry_m"] < r["wet_m"]
        and abs(r["wet_m"] - 130.16) < 0.02
        and abs(r["wet_s"] - 7.032) < 0.002
        and 0 < r["transmission"] < 1
        and r["radar_total_db"] > r["wet_mud_db"] > 0
        and r["lux"] == 50000
        and isfinite(r["temple_upper_c"])
        and r["clamp_v"] < 60
        and max(r["shock_g"]) == 5 + 10 * i / 4
        and (r["gnss_speed_mps"] is None) == (i % 2 == 1)
        for i, r in enumerate(rows)
    )
    return dict(
        passed=ok
        and rows[0]["transmission"] > rows[-1]["transmission"]
        and rows[0]["blur_deg"] < rows[-1]["blur_deg"],
        badge=BADGE,
        cases=rows,
    )


def weather_replay(raw: bytes, effect: str, seed: int) -> bytes:
    """Synthetic training only. Fixed scene-depth proxy and seeded rain streaks, no geometry changes."""
    view = Image.frombytes("RGB", (256, 256), raw)
    rng = np.random.default_rng(seed)
    if effect == "glare":
        _, _, ratio = disability_glare(200000, 2, 6, 10)
        yy, xx = np.ogrid[:256, :256]
        spread = 100 * defocus_blur(5 + 1.5 * rng.random(), 2000, 20)[0]
        mask = (1 - ratio) * np.exp(
            -((xx - rng.integers(45, 210)) ** 2 + (yy - 104) ** 2) / (2 * spread**2)
        )
        return Image.composite(
            Image.new("RGB", view.size, "white"), view, Image.fromarray(np.uint8(mask * 255))
        ).tobytes()
    if effect != "fog":
        raise ValueError("unsupported replay")
    beta = extinction_from_mor(float(rng.uniform(60, 200)))
    view = Image.blend(Image.new("RGB", view.size, (210, 216, 219)), view, transmittance(beta, 8))
    overlay = view.copy()
    draw = ImageDraw.Draw(overlay)
    for x, y in rng.integers(0, 256, (180, 2)).tolist():
        draw.line((x, y, x - 3, y + 10), fill=(224, 232, 235))
    return Image.blend(view, overlay.filter(ImageFilter.GaussianBlur(0.45)), 0.30).tobytes()
