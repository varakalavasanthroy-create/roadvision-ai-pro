"""Ideal pinhole, FMCW and braking relations with explicit units."""
from dataclasses import dataclass
from math import radians, sqrt, tan

from sim.physics.atmosphere import nonnegative

C_M_S = 299_792_458.0
G_M_S2 = 9.80665


def stereo_sigma_m(range_m: float, baseline_m: float, focal_px: float,
                   disparity_sigma_px: float) -> float:
    nonnegative(range_m, baseline_m, focal_px, disparity_sigma_px)
    if baseline_m * focal_px == 0:
        raise ValueError("stereo baseline and focal length must be positive")
    return range_m**2 * disparity_sigma_px / (baseline_m * focal_px)


def radar_resolution_m(bandwidth_hz: float) -> float:
    nonnegative(bandwidth_hz)
    if not bandwidth_hz:
        raise ValueError("positive bandwidth required")
    return C_M_S / (2 * bandwidth_hz)


def monostatic_doppler_hz(closing_m_s: float, carrier_hz: float) -> float:
    nonnegative(abs(closing_m_s), carrier_hz)
    return 2 * closing_m_s * carrier_hz / C_M_S


def focal_length_px(width_px: float, horizontal_fov_deg: float) -> float:
    nonnegative(width_px, horizontal_fov_deg)
    if not 0 < horizontal_fov_deg < 180:
        raise ValueError("horizontal FOV outside pinhole range")
    return width_px / (2 * tan(radians(horizontal_fov_deg) / 2))


def grazing_bound_m(focal_px: float, length_m: float, height_m: float, pixels: float) -> float:
    """Ground-projected longitudinal extent f*H*L/(Z*(Z+L))."""
    nonnegative(focal_px, length_m, height_m, pixels)
    if pixels == 0:
        raise ValueError("positive image sampling required")
    return 2 * focal_px * height_m * length_m / (
        pixels * (sqrt(length_m**2 + 4 * focal_px * height_m * length_m / pixels) + length_m)
    ) if length_m else 0.0


def stopping_distance_m(speed_kmh: float, friction: float, reaction_s: float = 2.5,
                        grade: float = 0) -> float:
    """Reaction plus braking distance. Positive grade is uphill."""
    nonnegative(speed_kmh, friction, reaction_s, abs(grade))
    if friction + grade <= 0:
        raise ValueError("net braking friction must be positive")
    speed = speed_kmh / 3.6
    return speed * reaction_s + speed**2 / (2 * G_M_S2 * (friction + grade))


def horne_hydroplaning_kmh(pressure_psi: float) -> float:
    """Horne rotating pneumatic tire relation, an aviation screening model."""
    nonnegative(pressure_psi)
    return 9 * sqrt(pressure_psi) * 1.852


def hydroplaning_reference_kmh(pressure_psi: float) -> float:
    """NASA TN D-2056 eq. 5, https://ntrs.nasa.gov/citations/19640000612.

    Statute mph converted to km/h. Do not treat this lift screen as a safe speed.
    """
    nonnegative(pressure_psi)
    if pressure_psi == 0:
        raise ValueError("positive tyre pressure required")
    return 10.35 * sqrt(pressure_psi) * 1.609344


def wet_lead_s(speed_kmh: float, wet: bool, pressure_psi: float | None) -> float:
    """NASA TN D-2056 eq. 5 in statute mph. Only the extra warning lead is project policy."""
    nonnegative(speed_kmh)
    if pressure_psi is None:
        # Missing TPMS is not evidence for a high lift threshold.
        return 1.0 if wet and speed_kmh else 0.0
    critical = hydroplaning_reference_kmh(pressure_psi)
    return 0.8 if wet and speed_kmh > 0.8 * critical else 0.0


@dataclass(frozen=True)
class WarningEnvelope:
    speed_kmh: float
    friction: float
    grade: float
    ssd_m: float
    horizon_m: float

    @property
    def shortfall_m(self) -> float:
        return max(0.0, self.ssd_m - self.horizon_m)


def warning_envelope(speed_kmh: float, friction: float, grade: float = 0) -> WarningEnvelope:
    """Stationary obstacle. Grade is a signed slope fraction, positive uphill."""
    if friction <= 0:
        raise ValueError("positive tire friction required")
    ssd = stopping_distance_m(speed_kmh, friction, reaction_s=2.5 + 0.12, grade=grade)
    return WarningEnvelope(speed_kmh, friction, grade, ssd, speed_kmh / 3.6 * 4)


def warning_sweep() -> tuple[WarningEnvelope, ...]:
    return tuple(warning_envelope(speed, mu, grade)
                 for mu in (0.70, 0.35) for grade in (-0.05, 0, 0.05)
                 for speed in (40, 60, 80, 100))
