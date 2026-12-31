from dataclasses import replace

import pytest

from sim.rl_fusion_v3 import CueTracker
from sim.virtual_world.laptop import Road, references, simulate, wall


def test_em_and_envelope() -> None:
    s = Road()
    r = simulate(s)
    assert r["lock_ms"] == 50 and r["braking"]["ssd_m"] == pytest.approx(130.16, abs=0.01)
    assert r["braking"]["horizon_s"] == pytest.approx(7.032, abs=0.01)
    assert r["radar"][2]["range_m"] == pytest.approx(148.89, abs=0.01)
    assert wall(0.2, 0, False) == pytest.approx(references()[0.2])
    wet = simulate(replace(s, film_mm=0.2, rain=50))
    assert wet["wet_veto"] and wet["lock_ms"] is None
    assert wet["radar"][0]["snr_db"] < r["radar"][0]["snr_db"]
    assert simulate(replace(s, wet=False))["braking"]["ssd_m"] < 130


def test_pupil_shock_gnss_and_thermal_bounds() -> None:
    night = simulate(
        Road(mor=80, glare_lux=50000, pupil_mm=6.5, tunnel_s=40, shock_g=15, cabin_c=45, sun=1000)
    )
    clear = simulate(Road(mor=80, pupil_mm=5))
    assert clear["contrast"] > night["contrast"]
    assert clear["synchronized"] and not night["synchronized"]
    assert max(night["chassis_g"]) == 15 and max(night["brow_g"]) == 6
    assert night["thermal"]["final_w"] == 0
    with pytest.raises(ValueError):
        simulate(Road(vlt=0.84))


def test_cue_boundaries() -> None:
    c = CueTracker()
    assert c.observe(2.0, (6.0,), 1, 4) == (1, True, 0.25)
    assert c.observe(2.0, (6.01,), 0, 4) == (2, False, 0.0)
    assert c.observe(3.0, (), 1, 1) == (3, False, 1.0)
    assert c.observe(3.0, (), 2, 4)[0] == 3
    assert c.observe(None, (3.0,), 0, 4) == (0, False, 0.0)
    with pytest.raises(ValueError):
        c.observe(3.0, (), 2, 1)
