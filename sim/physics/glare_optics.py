"""Disability glare, finite-plane defocus and angular registration."""
from math import atan, degrees, radians, tan

from sim.physics.atmosphere import nonnegative


def disability_glare(cd: float, distance_m: float, angle_deg: float,
                    background_cd_m2: float) -> tuple[float, float, float]:
    nonnegative(cd, distance_m, angle_deg, background_cd_m2)
    if distance_m == 0 or not 1 <= angle_deg <= 30 or background_cd_m2 == 0:
        raise ValueError("outside Stiles-Holladay domain")
    illuminance = cd / distance_m**2
    veiling = 10 * illuminance / angle_deg**2
    return illuminance, veiling, background_cd_m2 / (veiling + background_cd_m2)


def defocus_blur(pupil_mm: float, plane_mm: float, distance_m: float) -> tuple[float, float]:
    nonnegative(pupil_mm, plane_mm, distance_m)
    if plane_mm == 0:
        raise ValueError("plane distance must be positive")
    angle = 2 * atan(pupil_mm / (2 * plane_mm))
    return degrees(angle), 2 * distance_m * tan(angle / 2)


def registration_lag_deg(head_rate_deg_s: float, latency_ms: float) -> float:
    nonnegative(abs(head_rate_deg_s), latency_ms)
    return abs(head_rate_deg_s) * latency_ms / 1000


def offset_m(angle_deg: float, range_m: float) -> float:
    nonnegative(abs(angle_deg), range_m)
    if abs(angle_deg) >= 90:
        raise ValueError("offset projects onto a plane in front of the driver")
    return range_m * tan(radians(angle_deg))
