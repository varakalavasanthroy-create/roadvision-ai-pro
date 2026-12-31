import pytest

from simulation.virtual_loop.run_virtual_glasses_e2e import run, scenes, verify_stroke


@pytest.mark.parametrize("scene", sorted(scenes()))
def test_indian_replay(scene: str) -> None:
    outputs = list(run(scene, 3))
    row = outputs[-1]
    case = scenes()[scene]
    assert row.state == case.get("expected", "NOMINAL_FUSION")
    assert row.advisory == case.get("advisory")
    assert row.relative_yaw is not None or scene == "adjacent"
    assert all(s.wire_bytes in (0, 64) for s in outputs)
    if case.get("cue") == "FCW":
        assert row.chime and row.strokes
    if case.get("cue") == "none":
        assert row.chime == 0
    if row.state == "CRITICAL_FAULT":
        assert not row.strokes and not row.nits


def test_udp_d2_progress_and_thermal_feedback() -> None:
    ticks = list(run("tractor", 10, stall=4, hot=5, udp=True))
    assert not ticks[0].strokes and not ticks[1].strokes
    assert ticks[2].nits == 11 and ticks[2].chime and ticks[2].wire_bytes == 64
    assert ticks[2].bearer == "wifi-udp"
    assert ticks[4].state == "CRITICAL_FAULT" and ticks[4].cutoff_us == 8000
    assert not ticks[4].strokes and not ticks[4].chime
    assert not ticks[5].strokes and ticks[6].bearer == "ble" and ticks[6].nits == 5.5


def test_radar_failure_and_foveal_crossing() -> None:
    rows = list(run("tractor", 5, radar_off=3))
    assert rows[2].strokes and rows[3].state == "RADAR_BLOCKED" and not rows[3].strokes
    with pytest.raises(ValueError):
        verify_stroke(-8, 0, 8, 0)
    with pytest.raises(ValueError):
        verify_stroke(8, 0, 11, 0)


def test_one_stuck_contact_overrides_healthy_peer() -> None:
    rows = list(run("tractor", 405, stuck_left=True))
    assert rows[2].nits == 11 and rows[199].bearer == "wifi-udp"
    assert rows[202].bearer == "ble" and rows[399].state == "NOMINAL_FUSION"
    assert all(
        row.state == "CRITICAL_FAULT" and not row.strokes and not row.nits for row in rows[401:]
    )
