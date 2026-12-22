import pytest

from sim.physics.atmosphere import (
    apparent_radiance,
    extinction_from_mor,
    fog_loss_db,
    fog_water_content,
    mie_size_parameter,
    mor_from_extinction,
    radar_power_retention,
    rain_loss_db,
    transmittance,
)
from sim.physics.geometry_ssd import (
    focal_length_px,
    grazing_bound_m,
    horne_hydroplaning_kmh,
    monostatic_doppler_hz,
    radar_resolution_m,
    stereo_sigma_m,
    stopping_distance_m,
)
from sim.physics.glare_optics import defocus_blur, disability_glare, registration_lag_deg
from sim.physics.thermal_battery import ARCHITECTURES, cabin_sweep


def test_stiles_holladay() -> None:
    lux, veil, contrast = disability_glare(40_000, 50, 3.5, 0.5)
    assert lux == pytest.approx(16.00, abs=0.01)
    assert veil == pytest.approx(13.06, abs=0.05)
    assert contrast == pytest.approx(0.037, abs=0.002)


@pytest.mark.parametrize(("pupil", "plane", "angle", "footprint"), [
    (5, 15, 18.92, 16.70), (6, 15, 22.62, 20.00), (6, 450, 0.76, 0.67),
])
def test_defocus(pupil: float, plane: float, angle: float, footprint: float) -> None:
    observed_angle, observed_size = defocus_blur(pupil, plane, 50)
    assert observed_angle == pytest.approx(angle, abs=0.02)
    assert observed_size == pytest.approx(footprint, abs=0.05)


def test_rain_against_p838_table() -> None:
    one_way = rain_loss_db(50, 100, two_way=False)
    assert one_way == pytest.approx(1.878, abs=0.015)
    assert rain_loss_db(50, 100) == pytest.approx(3.756, abs=0.03)
    assert rain_loss_db(50, 100, polarization_tilt_deg=90) < rain_loss_db(50, 100)


def test_fog_and_optical_extinction() -> None:
    ext = extinction_from_mor(10)
    assert mor_from_extinction(ext) == pytest.approx(10)
    assert transmittance(ext, 10) == pytest.approx(0.05)
    assert apparent_radiance(10, 100, 0.05) == pytest.approx(95.5)
    assert mie_size_parameter(2.2e-6, 550e-9) > 20
    water = fog_water_content(10, 2.2)
    assert radar_power_retention(fog_loss_db(77, 293.15, water, 50)) > 0.966
    assert radar_power_retention(fog_loss_db(77, 293.15, water, 80)) > 0.90


def test_stereo_and_radar() -> None:
    assert stereo_sigma_m(50, 0.110, 960, 0.5) == pytest.approx(11.8, abs=0.06)
    assert stereo_sigma_m(100, 0.110, 960, 0.5) == pytest.approx(47.3, abs=0.06)
    assert radar_resolution_m(4e9) == pytest.approx(0.0375, abs=0.00005)
    assert monostatic_doppler_hz(20, 77e9) == pytest.approx(10273.8, abs=0.2)


def test_grazing_ssd_and_hydroplaning() -> None:
    wearable = grazing_bound_m(692, 0.5, 1.2, 8)
    pod = grazing_bound_m(focal_length_px(3840, 60), 0.5, 1.2, 8)
    assert wearable == pytest.approx(7.2, abs=0.3)
    assert pod == pytest.approx(15.8, abs=0.3)
    assert pod > wearable
    assert pod < stopping_distance_m(80, 0.334) == pytest.approx(131, abs=1)
    assert pod < stopping_distance_m(100, 0.243) == pytest.approx(231, abs=1)
    assert horne_hydroplaning_kmh(36) == pytest.approx(100.0, abs=0.05)
    assert registration_lag_deg(150, 120) == pytest.approx(18)


def test_thermal_and_runtime() -> None:
    table = cabin_sweep()
    assert set(table) == set("ABCD")
    assert table["A"][:3] == pytest.approx((13.03, 46.48, 56.48), abs=0.05)
    assert table["A"][1] > 43
    assert table["B"][0] == pytest.approx(122.2, abs=0.2)
    assert table["C"][0] == pytest.approx(69.05, abs=0.1)
    assert table["C"][1:3] == pytest.approx((31.12, 41.12), abs=0.02)
    assert 41.0 < table["C"][2] <= 43.0
    assert table["C"][3] > 43.0
    assert ARCHITECTURES["C"].skin_c(38, 3 / 0.65) == pytest.approx(41.0)
