"""SIL only. Retinal scan is a Gen-2 sensitivity case. No light source control."""

from dataclasses import dataclass
from importlib import import_module
from math import isfinite

import numpy as np
from numpy.typing import NDArray


def validate_lens(vlt: float, medium: str, tint: str) -> None:
    if tint != "neutral" or medium not in ("clear_waveguide", "polarizer_free_lc"):
        raise ValueError("night path requires neutral polarizer-free optics")
    if not 0.75 <= vlt <= 1:
        raise ValueError("night VLT floor")
    if vlt < 0.85:
        raise ValueError("Architecture C transmission budget")


def psf_radius_mm(pupil_mm: float, panel_mm: float, focus_mm: float) -> float:
    if not all(isfinite(x) and x > 0 for x in (pupil_mm, panel_mm, focus_mm)):
        raise ValueError("invalid pupil or focal plane")
    return pupil_mm / 2 * abs(1 - panel_mm / focus_mm)


def transmission_map(
    intensity: NDArray[np.float64], *, expansion: int = 21, sigma_px: float = 2.0
) -> NDArray[np.float64]:
    """Hu-inspired offline sensitivity. Alpha and Gaussian width are panel dependent."""
    if (
        intensity.ndim != 2
        or not intensity.size
        or not np.isfinite(intensity).all()
        or intensity.min() < 0
        or intensity.max() > 1
        or type(expansion) is not int
        or not 0 <= expansion <= min(intensity.shape)
        or not 0 < sigma_px <= min(intensity.shape)
    ):
        raise ValueError("invalid normalized source or spread")
    y, x = np.ogrid[-expansion : expansion + 1, -expansion : expansion + 1]
    ndimage = import_module("scipy.ndimage")
    expanded = ndimage.maximum_filter(
        intensity.astype(float), footprint=x * x + y * y <= expansion**2, mode="constant"
    )
    spread = ndimage.gaussian_filter(expanded, sigma_px, mode="constant")
    # Uniform field x has transmitted intensity x(1 - 0.15 x), a monotone parabola.
    return np.asarray(1 - 0.15 * np.clip(spread, 0, 1), dtype=np.float64)


@dataclass(frozen=True)
class Pupil:
    """LFI observation. Volatile diameter and quality only."""

    timestamp_us: int
    diameter_mm: float
    confidence: float

    def acr(self, now_us: int, reference_cd_m2: float, ambient_cd_m2: float, tau: float) -> float:
        """Rutz Eq.17 at fixed coupled flux, referenced to a 3.8 mm entrance pupil."""
        if (
            type(self.timestamp_us) is not int
            or type(now_us) is not int
            or self.timestamp_us < 0
            or not 0 <= now_us - self.timestamp_us < 40000
            or not 0.90 <= self.confidence <= 1
            or not 2.5 <= self.diameter_mm <= 6.5
            or not 0.85 <= tau <= 1
            or not all(isfinite(v) and v > 0 for v in (reference_cd_m2, ambient_cd_m2))
        ):
            raise ValueError("unknown retinal contrast")
        return reference_cd_m2 * (3.8 / self.diameter_mm) ** 2 / (tau * ambient_cd_m2)
