"""Driver-view SIL. The picture and receiver must refer to the same traffic motion."""

import math

from simulation.virtual_loop.driver_view import ASSETS, FILES, RATE, Traffic, telemetry


def test_driver_motion_consistency() -> None:
    traffic = Traffic()
    speed, gap, closing = traffic.read()
    for _ in range(2 * 13 * RATE):
        previous_s = traffic.travel
        new_speed, new_gap, new_closing = traffic.read()
        assert 8 <= new_gap <= 36
        assert new_speed / 3.6 - new_closing > 0
        assert math.isclose((gap - new_gap) * RATE, (closing + new_closing) / 2, abs_tol=0.001)
        assert math.isclose(
            (traffic.travel - previous_s) * RATE, (speed + new_speed) / 7.2, abs_tol=0.001
        )
        speed, gap, closing = new_speed, new_gap, new_closing


def test_live_driver_warning_and_withdrawal() -> None:
    rows = list(telemetry(170))
    assert all(row["bytes"] in (0, 64) for row in rows)
    assert not rows[0]["strokes"] and not rows[1]["strokes"]
    warning = rows[2]
    assert warning["strokes"] and warning["nits"] == 11 and warning["chime"]
    assert warning["ttc"] and 25 < warning["gap"] < 27
    assert rows[-1]["closing"] < 0 and not rows[-1]["strokes"]
    assert not rows[-1]["nits"] and not rows[-1]["chime"]


def test_local_assets() -> None:
    for name, _ in FILES.values():
        text = (ASSETS / name).read_text(encoding="utf8")
        assert "https://" not in text and "http://" not in text
