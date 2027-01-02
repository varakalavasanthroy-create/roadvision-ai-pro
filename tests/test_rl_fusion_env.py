"""Exercise the shield over all action proposals without torch or model files."""

import math
from dataclasses import replace
from pathlib import Path

import pytest

from sim.rl_fusion_v3 import (
    ACTIONS,
    WET_SSD,
    Observation,
    ShieldedPolicy,
    advisory_action,
    episode,
    shield,
    transition,
)

BASE = Observation(4.0, 21.0, 0.95, 0.92, 51000.0, 80 / 3.6, 38.0, False, 0.1)


@pytest.mark.parametrize("action", [-1, *range(len(ACTIONS)), 99])
def test_cannot_suppress_lock_or_enable_light_after_cutoff(action: int) -> None:
    for temp in (38.0, 41.5, 42.3, 43.0):
        o = replace(BASE, tmp112_temp_c=temp)
        req = shield(o, action, fcw_locked=True)
        assert req.fcw
        assert req.foveal_pixels == 0
        if temp < 42.3:
            assert not req.throttle and req.confidence_offset == 0 and req.duty == 1
            assert req.brightness_nits == (12 if temp < 41.5 else 6)
        else:
            assert req.brightness_nits == req.duty == 0
        if temp >= 43:
            assert req.cutoff_ms is not None and req.cutoff_ms <= 8
        other = shield(o, action, fcw_locked=False)
        assert not other.fcw
        assert other.confidence_offset >= 0
        assert not other.brightness_nits or 5 <= other.brightness_nits <= 15


def test_policy_bench_fallback_and_hard_latch(tmp_path: Path) -> None:
    policy = ShieldedPolicy(tmp_path)
    assert policy.decide(BASE, fcw_locked=False).source == "STATIC"
    assert policy.decide(BASE, fcw_locked=True, critical_fault=True).brightness_nits == 0
    assert policy.decide(replace(BASE, tmp112_temp_c=43), fcw_locked=True).brightness_nits == 0
    assert policy.decide(BASE, fcw_locked=True).brightness_nits == 0


def test_invalid_observation_and_no_untrusted_model(tmp_path: Path) -> None:
    (tmp_path / "benchmark.json").write_text("{}", encoding="utf-8")
    policy = ShieldedPolicy(tmp_path)
    assert policy.decide(BASE, fcw_locked=False).source == "STATIC"
    for bad in (
        replace(BASE, vision_conf=math.nan),
        replace(BASE, radar_ttc_s=math.inf),
        replace(BASE, camera_quality=1.1),
        replace(BASE, speed_mps=-1),
    ):
        req = policy.decide(bad, fcw_locked=True)
        assert req.fcw and req.brightness_nits == 0 and req.throttle
    for veto in (
        replace(BASE, wet_radome_flag=True),
        replace(BASE, imu_shock_g=8),
        replace(BASE, camera_quality=0.59),
    ):
        assert policy.decide(veto, fcw_locked=False).throttle


def test_policy_episode_and_glare_penalty() -> None:
    assert WET_SSD == pytest.approx(130.16, abs=0.02)
    frames = episode(10)
    assert frames == episode(10)
    assert not any(f.lock for f in frames[:2])
    s = replace(frames[0], obs=BASE, closing=False, nuisance=True, advisory=False)
    static = shield(BASE, 0, fcw_locked=False)
    throttle = shield(BASE, 3, fcw_locked=False)
    assert transition(s, static)[0] < transition(s, throttle)[0]
    assert transition(s, static)[1] > transition(s, throttle)[1]
    assert transition(s, static)[2] and not transition(s, throttle)[2]


def test_offsets_are_context_limited_before_the_hard_shield() -> None:
    clear = replace(BASE, veml7700_lux=50000.0, camera_quality=0.6)
    for a in range(len(ACTIONS)):
        assert advisory_action(clear, a, fcw_locked=False) == 0
        assert advisory_action(BASE, a, fcw_locked=True) == 0
        assert advisory_action(BASE, a, fcw_locked=False) == a
        assert advisory_action(replace(clear, camera_quality=0.59), a, fcw_locked=False) == a


def test_asymmetric_advisory_cost_and_unconfirmed_glare() -> None:
    obs = replace(BASE, veml7700_lux=200)
    quiet = replace(
        episode(1)[0], obs=obs, closing=False, lock=False, nuisance=False, advisory=False
    )
    show = shield(obs, 0, fcw_locked=False)
    hide = shield(obs, 3, fcw_locked=False)
    ordinary = transition(quiet, show)[0] - transition(replace(quiet, nuisance=True), show)[0]
    missed = transition(quiet, hide)[0] - transition(replace(quiet, advisory=True), hide)[0]
    glare = (
        transition(quiet, show)[0] - transition(replace(quiet, obs=BASE, nuisance=True), show)[0]
    )
    assert missed == pytest.approx(5 * ordinary)
    assert glare == pytest.approx(4 * ordinary)
