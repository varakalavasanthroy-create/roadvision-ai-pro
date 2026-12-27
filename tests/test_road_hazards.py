"""Exercise the keyboard course through simulated transport and the C HUD bridge."""

from dataclasses import replace

import pytest

from simulation.virtual_loop.driver_view import manual_telemetry, warning
from simulation.virtual_loop.manual_drive import Controls, ManualDrive, Pedals
from simulation.virtual_loop.road_hazards import KINDS, PERIOD, HazardRoute
from simulation.virtual_loop.run_virtual_glasses_e2e import run, verify_stroke


@pytest.mark.parametrize(
    ("start", "name", "side"),
    [
        (1, "pothole", -1),
        (2, "pedestrian", -1),
        (3, "cattle", 1),
        (4, "bike", -1),
        (5, "breaker", 0),
    ],
)
def test_approach_and_release(start: int, name: str, side: int) -> None:
    car = ManualDrive(start)
    car.inputs = Pedals(True, False, 0, False)
    warned = False
    released = False
    for out in run("wet80", 245, driver=car, udp=True):
        active = warning(car, out)
        if not active:
            released |= warned
            if car.collision:
                assert not out.strokes and out.state == "CRITICAL_FAULT"
                break
            continue
        if name == "pothole" and active["kind"] == "pedestrian":
            # A continuous drive reaches the next encounter after the pothole.
            assert warned and released and car.travel > 21
            break
        assert not released
        assert active["kind"] == name
        obstacle = next(h for h in car.view()["hazards"] if h["kind"] == name)
        assert active["range"] == obstacle["gap"] > 0
        assert active["seconds"] > 0
        if not warned:
            assert active["side"] == side
            assert warning(car, replace(out, state="CRITICAL_FAULT")) is None
            assert warning(car, replace(out, optical_faults=("glare",))) is None
        warned = True
        if name == "breaker":
            assert not out.nits and not out.strokes and not out.chime
            assert active["source"] == "SIL_PREVIEW" and active["preview"]
            for segment in active["preview"]:
                verify_stroke(*segment)
        else:
            assert out.nits and out.strokes
            assert active["source"] == "FIRMWARE" and not active["preview"]
            if name != "pothole":
                assert active["side"] == {1: -1, 2: 1, 3: 0}[out.chime]
    assert warned and released
    assert car.collision == (name in {"bike", "cattle", "pedestrian"})


@pytest.mark.parametrize("action", ["brake", "lane", "rain"])
def test_driver_input_withdraws_alert(action: str) -> None:
    car = ManualDrive({"brake": 2, "lane": 4, "rain": 1}[action])
    car.inputs = Pedals(True, False, 0, False)
    triggered = None
    for out in run("wet80", 300, driver=car):
        alert = warning(car, out)
        if alert and triggered is None:
            triggered = out.tick
            car.inputs = Pedals(
                brake=action == "brake",
                lane=int(action == "lane"),
                heavy_rain=action == "rain",
                paused=False,
            )
        if triggered is not None and out.tick > triggered + 70:
            assert not alert and not out.strokes and not out.chime
    assert triggered is not None and not car.collision


def test_surface_boundaries_repetition_and_suspension() -> None:
    with pytest.raises(ValueError):
        HazardRoute(6)
    route = HazardRoute(1)
    assert tuple(name for _, name in route.plan) == KINDS
    route.sample(9, 1, 8, 0)
    pit = route.surface(0, 40 / 3.6, False)
    assert pit and pit.kind == "pothole"
    assert route.surface(0, 40.01 / 3.6, False) is None
    assert route.surface(0, 8, True) is None
    assert route.surface(3.6, 8, False) is None
    route.sample(9 + PERIOD, 51, 8, 3.6)
    second = route.surface(3.6, 8, False)
    assert second and second.uid != pit.uid and second.x > 3.6
    route.sample(21.86, 2, 8, 0)
    assert route.pitch < 0
    route.sample(21.86, 2, 8, 3.6)
    assert route.pitch == 0
    hump = HazardRoute(5)
    hump.sample(32.86, 2, 8, 3.6)
    assert hump.pitch > 0


def test_pause_and_weather_mailbox() -> None:
    controls = Controls()
    stream = manual_telemetry(controls, 3)
    try:
        for _ in range(3):
            row = next(stream)
            assert row["course"] == 3 and row["paused"] and not row.get("alert")
            assert not row["chime"] and not row["nits"] and row["s"] == 0
    finally:
        stream.close()
    inputs: dict[str, object] = dict(seq=1, throttle=True, brake=False, lane=0, paused=False)
    with pytest.raises(ValueError):
        controls.apply({**inputs, "heavy": 1}, 0)
    controls.apply({**inputs, "heavy": True}, 0)
    assert controls.snapshot(0).heavy_rain
