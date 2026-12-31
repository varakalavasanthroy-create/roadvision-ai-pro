"""Fit gauges for a measured headform. These are design targets, not vendor tolerances."""

from dataclasses import dataclass
from math import isfinite
from typing import Literal

from pod.bench.companion import HEIGHT, MASKS, PX_PER_DEG, WIDTH


@dataclass(frozen=True)
class Envelope:
    pd_min: float
    pd_max: float
    relief_min: float
    relief_max: float
    max_imbalance_g: float


TARGETS = {"Z100": Envelope(58, 70, 10, 18, 4), "PHASE2": Envelope(56, 72, 10, 20, 3)}


def clearance(
    phase: Literal["Z100", "PHASE2"],
    *,
    pd_mm: float,
    center_pd_mm: float,
    relief_mm: float,
    thickness_mm: float,
    clip_gap_mm: float,
    box_width_mm: float,
    box_height_mm: float,
    pupil_mm: float,
    vertical_error_mm: float,
    left_g: float,
    right_g: float,
) -> float:
    """Eye box is measured at the final vertex, across the full field, in both eyes."""
    limits = TARGETS[phase]
    vertex = relief_mm - thickness_mm
    margin = min(
        (box_width_mm - pupil_mm - abs(pd_mm - center_pd_mm)) / 2,
        (box_height_mm - pupil_mm) / 2 - abs(vertical_error_mm),
    )
    if (
        not all(
            isfinite(v) and v > 0
            for v in (
                pd_mm,
                center_pd_mm,
                relief_mm,
                thickness_mm,
                clip_gap_mm,
                box_width_mm,
                box_height_mm,
                pupil_mm,
                left_g,
                right_g,
            )
        )
        or not isfinite(vertical_error_mm)
        or not limits.pd_min <= pd_mm <= limits.pd_max
        or not limits.relief_min <= vertex <= limits.relief_max
        or clip_gap_mm - thickness_mm < 1
        or not 5 <= pupil_mm <= 6.5
        or margin < 1
        or abs(left_g - right_g) > limits.max_imbalance_g
    ):
        raise ValueError("insufficient Rx clearance or temple balance")
    for mask in MASKS[1:]:
        for i, byte in enumerate(mask):
            if not byte:
                continue
            for bit in range(8):
                y, x = divmod(i * 8 + bit, WIDTH)
                if (
                    byte & (128 >> bit)
                    and (x - WIDTH / 2) ** 2 + (y - HEIGHT / 2) ** 2 <= (5 * PX_PER_DEG) ** 2
                ):
                    raise ValueError("foveal occlusion")
    return margin
