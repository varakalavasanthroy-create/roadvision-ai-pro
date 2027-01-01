"""Manual driver-view dynamics, key release, and motion-to-C-warning tests."""

import pytest

from simulation.virtual_loop.manual_drive import LANE_M, MAX_SPEED, Controls, ManualDrive, Pedals
from simulation.virtual_loop.run_virtual_glasses_e2e import run


def test_brake_priority_late_input_and_focus_timeout() -> None:
    controls = Controls()
    inputs: dict[str, object] = dict(seq=2, throttle=True, brake=True, lane=1, paused=False)
    assert controls.apply(inputs, 0)
    assert controls.snapshot(0.1) == Pedals(False, True, 1, False)
    assert not controls.apply({**inputs, "seq": 1, "brake": False}, 0.2)
    assert controls.snapshot(0.3).brake
    assert controls.snapshot(1) == Pedals(lane=1)
    for invalid in ({"lane": 2}, {"throttle": 1}, {"brake": "on"}, {"speed": 70}, {"seq": -1}):
        with pytest.raises(ValueError):
            controls.apply({**inputs, **invalid}, 2)


def test_pause_coast_and_complete_stop() -> None:
    car = ManualDrive()
    for _ in range(100):
        car.read()
    assert car.travel == car.speed == car.time == 0
    car.inputs = Pedals(True, False, 0, False)
    for _ in range(120):
        car.read()
    assert 0 < car.speed < MAX_SPEED
    before = car.speed
    car.inputs = Pedals(paused=False)
    car.read()
    assert 0 < car.speed < before
    car.inputs = Pedals(brake=True, paused=False)
    for _ in range(150):
        car.read()
    assert car.speed == 0
    car.inputs = Pedals(lane=1, paused=False)
    car.read()
    assert car.lateral == 0
    car.inputs = Pedals()
    location = car.view()
    car.read()
    assert car.view() == location


@pytest.mark.parametrize("action", ["brake", "change_lane", "impact"])
def test_manual_radar_loop(action: str) -> None:
    car = ManualDrive()
    car.inputs = Pedals(True, False, 0, False)
    previous = 0.0
    warning = False
    for frame in run("wet80", 345, udp=True, driver=car):
        assert 0 <= car.lateral <= LANE_M
        assert abs(car.lateral - previous) < 0.07
        previous = car.lateral
        # The adaptive reserve advances first warning. Retain the original
        # driver's action at tick 200 so braking and lane traces stay paired.
        if frame.tick < 172:
            assert not frame.strokes
        if frame.tick == 172:
            assert frame.strokes and car.target == (0, 0) and car.closing > 0
        if frame.tick == 200:
            assert frame.nits == 11 and frame.strokes and frame.chime
            assert car.target == (0, 0) and frame.ttc_ms and car.closing > 0
            warning = True
            if action == "brake":
                car.inputs = Pedals(brake=True, paused=False)
            elif action == "change_lane":
                car.inputs = Pedals(lane=1, paused=False)
        if frame.tick > 200 and car.target == (1, 0):
            assert not frame.strokes and frame.chime == 0
        if car.collision:
            assert action == "impact"
            assert frame.state == "CRITICAL_FAULT" and not frame.strokes and not frame.nits
            break
    assert warning
    if action == "impact":
        assert car.collision
    else:
        assert not car.collision
        assert not frame.nits and not frame.chime and not frame.strokes
        if action == "brake":
            assert car.speed < 8 and car.target == (0, 0)
        else:
            assert car.target == (1, 0) and car.lateral == pytest.approx(LANE_M, abs=0.005)


def test_return_lane_and_side_contact() -> None:
    car = ManualDrive()
    car.speed = 12
    car.inputs = Pedals(lane=1, paused=False)
    for _ in range(120):
        car.read()
    assert car.lateral == pytest.approx(LANE_M, abs=0.005)
    car.inputs = Pedals(lane=0, paused=False)
    for _ in range(120):
        car.read()
    assert car.lateral == pytest.approx(0, abs=0.005)
    assert not car.view()["crashed"]
    nearby = next(v for v in car.vehicles if v.lane == 1 and v.number == 0)
    nearby.gap = -4
    nearby.speed = car.speed
    car.inputs = Pedals(lane=1, paused=False)
    for _ in range(120):
        car.read()
    assert car.collision and car.lateral < LANE_M
