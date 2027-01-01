"""Optical radiative transfer and near-horizontal 77 GHz propagation."""
from math import cos, exp, isfinite, log, pi, pow


def nonnegative(*values: float) -> None:
    if any(not isfinite(v) or v < 0 for v in values):
        raise ValueError("expected finite nonnegative quantities")


def transmittance(extinction_per_m: float, distance_m: float) -> float:
    nonnegative(extinction_per_m, distance_m)
    return exp(-extinction_per_m * distance_m)


def apparent_radiance(scene: float, path_radiance: float, transmission: float) -> float:
    nonnegative(scene, path_radiance, transmission)
    if transmission > 1:
        raise ValueError("transmission above unity")
    return scene * transmission + path_radiance * (1 - transmission)


def extinction_from_mor(mor_m: float, contrast_threshold: float = 0.05) -> float:
    if not isfinite(mor_m) or mor_m <= 0 or not 0 < contrast_threshold < 1:
        raise ValueError("invalid meteorological optical range or contrast threshold")
    return -log(contrast_threshold) / mor_m


def mor_from_extinction(extinction_per_m: float) -> float:
    nonnegative(extinction_per_m)
    return -log(0.05) / extinction_per_m if extinction_per_m else float("inf")


def mie_size_parameter(radius_m: float, wavelength_m: float) -> float:
    nonnegative(radius_m, wavelength_m)
    if not wavelength_m:
        raise ValueError("wavelength must be positive")
    return 2 * pi * radius_m / wavelength_m


def rain_loss_db(rain_mm_h: float, distance_m: float, *, two_way: bool = True,
                 polarization_tilt_deg: float = 0) -> float:
    """ITU-R P.838-3 table coefficients at 77 GHz and zero elevation."""
    nonnegative(rain_mm_h, distance_m)
    if not isfinite(polarization_tilt_deg):
        raise ValueError("invalid polarization tilt")
    weight = (1 + cos(polarization_tilt_deg * pi / 90)) / 2
    k = weight * 1.1320 + (1 - weight) * 1.1276
    alpha = (weight * 1.1320 * 0.7177 + (1 - weight) * 1.1276 * 0.7073) / k
    return k * pow(rain_mm_h, alpha) * distance_m / 1000 * (2 if two_way else 1)


def radar_rain_budget_db(rain_mm_h: float, target_m: float, *, film_two_way_db: float,
                         polarization_tilt_deg: float = 0) -> float:
    """77 GHz reference for the 77–81 GHz profile. Add measured two-pass film loss once.

    At 50 mm/h and 100 m, the report's 2.25 dB implies 11.25 dB/km.
    The SRS uses P.838-3 at zero elevation and 200 m round trip. Horizontal
    (k=1.1320, alpha=0.7177) yields about 3.76 dB. Vertical (1.1276, 0.7073)
    does not explain 2.25 dB either. Use the SRS reference at 77 GHz.
    Do not extrapolate this single coefficient pair across the band.
    """
    nonnegative(film_two_way_db)
    path = rain_loss_db(rain_mm_h, target_m, polarization_tilt_deg=polarization_tilt_deg)
    return path + film_two_way_db


def fog_loss_db(freq_ghz: float, temperature_k: float, water_g_m3: float,
                distance_m: float, *, two_way: bool = True) -> float:
    """ITU-R P.840 double-Debye model for small droplets."""
    nonnegative(freq_ghz, water_g_m3, distance_m)
    if not 1 <= freq_ghz <= 200 or not 233.15 <= temperature_k <= 313.15:
        raise ValueError("outside configured fog model domain")
    theta = 300 / temperature_k
    ep0 = 77.66 + 103.3 * (theta - 1)
    ep1, ep2 = 0.0671 * ep0, 3.52
    fp = 20.20 - 146 * (theta - 1) + 316 * (theta - 1)**2
    fs = 39.8 * fp
    p, s = freq_ghz / fp, freq_ghz / fs
    real = (ep0 - ep1) / (1 + p*p) + (ep1 - ep2) / (1 + s*s) + ep2
    imag = p * (ep0 - ep1) / (1 + p*p) + s * (ep1 - ep2) / (1 + s*s)
    eta = (2 + real) / imag
    coefficient = 0.819 * freq_ghz / (imag * (1 + eta * eta))
    return coefficient * water_g_m3 * distance_m / 1000 * (2 if two_way else 1)


def fog_water_content(mor_m: float, droplet_radius_um: float) -> float:
    """Monodisperse estimate using optical extinction efficiency Q=2."""
    nonnegative(droplet_radius_um)
    if droplet_radius_um == 0:
        raise ValueError("positive droplet radius required")
    return (2 / 3) * extinction_from_mor(mor_m) * droplet_radius_um


def radar_power_retention(loss_db: float) -> float:
    nonnegative(loss_db)
    return pow(10, -loss_db / 10)


def rayleigh_phase(angle_rad: float) -> float:
    """Normalized differential scattering phase function per steradian."""
    return 3 * (1 + cos(angle_rad)**2) / (16 * pi)


def radiation_fog(
    mor_m: float, mode: str, distance_m: float, temperature_k: float = 293.15
) -> tuple[float, float]:
    """Visible transmission and two-way 77 GHz loss for the SAME visible MOR.

    Small and medium diameter bins in micrometres per Duthon. MD equal projected
    area fractions are a sensitivity case, not measured droplet concentrations.
    """
    if not 10 <= mor_m <= 1000 or mode not in ("small", "medium"):
        raise ValueError("unknown radiation fog or MOR")
    diameters = (1.0,) if mode == "small" else (1.0, 8.0)
    water = sum(fog_water_content(mor_m, d / 2) for d in diameters) / len(diameters)
    return (
        transmittance(extinction_from_mor(mor_m), distance_m),
        fog_loss_db(77, temperature_k, water, distance_m),
    )
