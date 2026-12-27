"""Night-driving SIL tests use the existing packet, monitor and C HUD bridge."""

from dataclasses import replace

import pytest

from simulation.virtual_loop.driver_view import warning
from simulation.virtual_loop.manual_drive import Controls, ManualDrive, Pedals
from simulation.virtual_loop.night_drive import scene
from simulation.virtual_loop.run_virtual_glasses_e2e import run

STORM = Pedals(
    throttle=True, paused=False, heavy_rain=True, night=True, high_beams=True, dense_fog=True
)


def test_beams_follow_moving_vehicles_without_moving_the_road() -> None:
    start = scene(0, 0, 0, True)
    passing = scene(5, 1, 0, True)
    dipped = scene(0, 0, 0, False)
    assert start.near - passing.near == 24
    assert start.far - passing.far == 29
    assert (start.near, start.far, start.bank) == (dipped.near, dipped.far, dipped.bank)
    assert start.glare > passing.glare > dipped.glare == 0
    assert 0 < dipped.lux < start.lux < 100


def test_night_driving_radar_degradation_and_recovery() -> None:
    car = ManualDrive(3)
    car.inputs = STORM
    faults: set[str] = set()
    radar_id = None
    classified = False
    for out in run("wet80", 210, driver=car, udp=True):
        faults.update(out.optical_faults)
        active = warning(car, out)
        if out.strokes:
            assert 5 <= out.nits <= 15
            assert out.nits == pytest.approx(5 + car.view()["lux"] / 10, abs=0.01)
        if out.state == "VISION_DEGRADED":
            # Limited-vision box alone is not a collision warning.
            if active:
                assert len(out.strokes) in (6, 8)
                if len(out.strokes)==8:
                    assert out.ttc_ms is not None and out.ttc_ms<=2000
            else:
                assert len(out.strokes)==4
            assert all(y > 6 for _, y, _, _ in out.strokes[:4])
            if active:
                radar_id = active["uid"]
                assert active["radar_only"] and active["kind"] == "vehicle"
                assert active["side"] == 1 and out.chime == 2
                assert not active["preview"] and active["range"] == car.gap
            else:
                assert not out.chime
        elif active:
            assert out.state == "NOMINAL_FUSION" and not active["radar_only"]
            assert active["kind"] == "cattle"
            assert active["uid"] == radar_id
            classified = True
        if car.collision:
            assert not active and not out.strokes and not out.chime
            break
    assert car.collision and radar_id and classified
    assert {"glare", "obstruction"} <= faults


@pytest.mark.parametrize("cause", ["darkness", "beams", "fog", "dual_loss"])
def test_darkness_and_fault_isolation(cause: str) -> None:
    car = ManualDrive(2)
    car.inputs = replace(
        STORM,
        high_beams=cause == "beams",
        dense_fog=cause in ("fog", "dual_loss"),
        heavy_rain=False,
    )
    for out in run("wet80", 10, driver=car, radar_off=0 if cause == "dual_loss" else -1):
        if cause == "darkness":
            assert out.state == "NOMINAL_FUSION" and not out.optical_faults
        elif cause == "dual_loss":
            assert out.state == "CRITICAL_FAULT" and not out.nits and not out.strokes
        else:
            assert out.state == "VISION_DEGRADED"
            assert ("glare" if cause == "beams" else "obstruction") in out.optical_faults
        assert not warning(car, out) and not out.chime


@pytest.mark.parametrize("course", [1, 5])
def test_surface_alerts_need_vision(course: int) -> None:
    car = ManualDrive(course)
    car.inputs = replace(STORM, high_beams=False, heavy_rain=False)
    car.travel = 11 if course == 1 else 15
    car.speed = 8
    for out in run("wet80", 10, driver=car):
        assert car.road_cue
        assert out.state == "VISION_DEGRADED" and len(out.strokes) == 4
        assert warning(car, out) is None


def test_weather_keys_and_focus_timeout() -> None:
    controls = Controls()
    data: dict[str, object] = dict(
        seq=1,
        lane=0,
        paused=False,
        throttle=True,
        brake=False,
        heavy=True,
        night=True,
        beams=True,
        dense=True,
    )
    for key in ("heavy", "night", "beams", "dense"):
        with pytest.raises(ValueError):
            controls.apply({**data, key: 1}, 0)
    assert controls.apply(data, 0)
    assert controls.snapshot(0) == STORM
    assert controls.snapshot(2) == replace(STORM, paused=True, throttle=False)
