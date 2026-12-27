"""Deterministic illumination fixtures shared by the SIL camera and WebGL cockpit."""

from dataclasses import dataclass
from math import cos, exp

import numpy as np

from pod.vision_entropy import Gray


@dataclass(frozen=True)
class NightScene:
    # Car centres relative to the eye, and incident high-beam intensity per lane.
    near: float
    far: float
    beams: tuple[float, float, float]
    bank: float

    @property
    def glare(self) -> float:
        return max(self.beams)

    @property
    def lux(self) -> float:
        # Virtual ambient light sensor. It never enters daylight mode on a passing beam.
        return 14.0 + 77.0 * self.glare

    def expose(self, image: Gray, dense: bool, heavy: bool) -> None:
        """Attenuate an existing texture before the multi-cue health monitor.

        Synthetic contrast loss at the horizon and clipped highlights represent
        particular fault cases, not a calibrated camera or physical visibility model.
        """
        rows, cols = image.shape
        image //= 2
        if heavy:
            image //= 2
            image += 7
        if self.glare > 0.5:
            # A saturated core expands over the horizon as the vehicle approaches.
            y, x = np.ogrid[:rows, :cols]
            radius2 = ((x / cols - 0.71) / 0.57) ** 2 + ((y / rows - 0.45) / 0.39) ** 2
            image[radius2 < self.glare**2] = 255
        if dense and self.bank >= 1.04:
            # A fog bank diffuses the glare across the far field. Preserve the
            # loss of detail even as the saturated edge traverses the image.
            image[: rows * 9 // 16] = min(255, 53 + int(283 * self.glare))


def scene(travel: float, seconds: float, lateral: float, high_beams: bool) -> NightScene:
    """Place cars on the opposite carriageway and fade their beams off axis."""
    near = 54.0 - (seconds * 19 + travel + 18) % 69
    far = 70.0 - (seconds * 24 + travel + 18) % 88

    def strength(center: float, lane: float) -> float:
        distance = center - 2.343
        if not high_beams or distance <= 0:
            return 0.0
        offset = lane - lateral - 0.32
        alignment = exp(-((offset / (0.58 * distance)) ** 2))
        return alignment * min(1.0, (36.0 / distance) ** 2)

    return NightScene(
        near,
        far,
        (strength(near, 8.04), strength(near + 69, 8.04), strength(far, 11.71)),
        1.03 + 0.19 * cos((travel - 7.0) * 0.129),
    )
