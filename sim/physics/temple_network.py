"""Steady nodal balance with the same geometry as the transient Gate 1V fixture."""

from pathlib import Path

import numpy as np
import yaml


def steady_ears(
    config: Path,
    cabin_c: float,
    solar_w_m2: float,
    *,
    left_fraction: float = 0.5,
    conductive_temple: bool = False,
) -> tuple[float, float]:
    """Rim, L/R temples and L/R ear nodes. Split hot and cold paths symmetrically."""
    if not 0 <= left_fraction <= 1 or not 38 <= cabin_c <= 45 or not 0 <= solar_w_m2 <= 1000:
        raise ValueError("outside thermal sweep")
    cfg = yaml.safe_load(config.read_bytes())
    materials = cfg["materials"]
    rim_k = materials["AZ91D"]["k_w_mk"]
    sleeve_k = rim_k if conductive_temple else materials["TR90"]["k_w_mk"]
    g_rim = rim_k * cfg["brow_area_m2"] / cfg["brow_length_m"]
    g_skin = sleeve_k * cfg["contact_area_m2"] / cfg["sleeve_thickness_m"]
    g_air = cfg["air_conductance_w_k"]
    # Same SIL skin sink and solar absorptance as Gate 1V, one contact per side.
    g_body = 0.06
    matrix = np.diag([g_air, 0.0, 0.0, g_body, g_body])
    heat = max(cfg["power_w"])
    source = np.array(
        [
            g_air * cabin_c + 0.25 * solar_w_m2 * cfg["contact_area_m2"],
            left_fraction * heat,
            (1 - left_fraction) * heat,
            g_body * 36,
            g_body * 36,
        ]
    )
    for a, b, g in ((0, 1, g_rim), (0, 2, g_rim), (1, 3, g_skin), (2, 4, g_skin)):
        matrix[a, a] += g
        matrix[b, b] += g
        matrix[a, b] -= g
        matrix[b, a] -= g
    ears = np.linalg.solve(matrix, source)[3:]
    return float(ears[0]), float(ears[1])


def study_rise_reductions() -> tuple[float, float]:
    """Recompute Matsuhashi Figs.22–24 from published ear temperatures, not design credits."""
    return _rise_reduction(43.6), _rise_reduction(41.6)


def _rise_reduction(ear_c: float) -> float:
    return 100 * (1 - (ear_c - 36.6) / (51.0 - 36.6))
