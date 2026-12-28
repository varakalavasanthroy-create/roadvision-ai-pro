"""Run 9A two-way film anchors and a quasi-static spherical cap screen."""

from math import cos, log10, pi, radians, sin

DRY_DB = 0.408
FILM_DB = 22.779


def loss_db(coverage: float) -> float:
    """Incoherent area mix of two-way powers. Ignore phase and scattering."""
    if not 0 <= coverage <= 1:
        raise ValueError("aperture fraction")
    return -10 * log10((1 - coverage) * 10 ** (-DRY_DB / 10) + coverage * 10 ** (-FILM_DB / 10))


def droplets(
    tilt_deg: float, angle_deg: float, volume_ul: float = 5, hysteresis_deg: float = 10
) -> tuple[float, float, float]:
    """Return projected fraction before shedding, gravity/pinning and loss proxy."""
    if not (
        15 <= tilt_deg <= 30
        and 110 <= angle_deg <= 150
        and 0 < volume_ul <= 100
        and 0 < hysteresis_deg <= 50
    ):
        raise ValueError("outside screening domain")
    theta = radians(angle_deg)
    half = radians(hysteresis_deg / 2)
    # mm^3 = microlitres. Equal initial water volume to 0.2 mm film.
    radius = (3 * volume_ul / (pi * (2 - 3 * cos(theta) + cos(theta) ** 3))) ** (1 / 3)
    coverage = min(1.0, pi * radius**2 * 0.2 / volume_ul)
    width_m = 2 * radius * sin(theta) * 1e-3
    pin = 0.072 * width_m * (cos(theta - half) - cos(theta + half))
    # Face normal points below horizontal. Gravity projects along the face.
    drive = 1000 * volume_ul * 1e-9 * 9.80665 * cos(radians(tilt_deg))
    return coverage, drive / pin, loss_db(coverage)


if __name__ == "__main__":
    print("tilt_deg,angle_deg,fraction,gravity_over_pin,two_way_db")
    print(f"film,NA,1,NA,{FILM_DB}")
    for tilt in (15, 20, 25, 30):
        for angle in (110, 130, 150):
            print(tilt, angle, *droplets(tilt, angle), sep=",")
