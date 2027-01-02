"""RV-22 electrical release holds are independent of footprint and routing checks."""

import json
import shutil
from pathlib import Path

import pytest

from scripts.hardware.rv22_lm74800 import cases as lm74800_cases
from scripts.hardware.rv22_ngspice import ROOT, run
from scripts.hardware.rv22_tvs import (
    FAMILY,
    RAIL_MAX_V,
    WAVES,
    Rating,
    feedback_limits,
    lm74800_review,
    opposed_candidates,
    screen,
    stopper_review,
)

POD = Path(__file__).resolve().parents[1] / "hardware/kicad/pod_awr2944_ro4350b"


def test_full_table_has_no_voltage_candidate() -> None:
    assert len(FAMILY) == 18
    assert RAIL_MAX_V == 32
    assert {name for name, part in FAMILY.items() if part.vrm >= RAIL_MAX_V} == {
        "SM15T39CAY",
        "SM15T47CAY",
        "SM15T56CAY",
        "SM15T68CAY",
        "SM15T75CAY",
        "SM15T82CAY",
    }
    assert not any(r.within_voltage_limits() for r in FAMILY.values())


@pytest.mark.parametrize(
    ("mpn", "vrm", "vbr_min", "vbr_max", "long_hot_v", "short_hot_v"),
    [
        ("SM15T27CAY", 23.1, 25.7, 28.4, 41.1, 52.9368),
        ("SM15T30CAY", 25.6, 28.5, 31.5, 45.5255, 58.6895),
        ("SM15T33CAY", 28.2, 31.4, 34.7, 50.1786, 64.782),
        ("SM15T36CAY", 30.8, 34.2, 37.8, 54.8401, 70.6657),
        ("SM15T39CAY", 33.3, 37.1, 41.0, 59.29, 76.67),
    ],
)
def test_rated_current_screen(
    mpn: str, vrm: float, vbr_min: float, vbr_max: float, long_hot_v: float, short_hot_v: float
) -> None:
    result = screen(mpn)
    assert result["vrm_v"] == vrm
    assert result["vbr_25c_v"] == [vbr_min, vbr_max]
    assert result["pulses"]["10_1000_us"]["clamp_125c_v"] == long_hot_v
    assert result["pulses"]["8_20_us"]["clamp_125c_v"] == short_hot_v
    assert not result["pulse_energy_qualified"]


def test_rating_boundaries() -> None:
    # Exercise the inequalities without qualifying a part based on rounding.
    edge = Rating(32, 33, 35, 50, 1, 64.999999, 1, 0)
    assert edge.within_voltage_limits()
    assert not edge._replace(vrm=31.99).within_voltage_limits()
    assert not edge._replace(short_v=65).within_voltage_limits()
    assert not edge._replace(long_v=65).within_voltage_limits()
    assert not edge._replace(short_v=60, alpha_e4=10).within_voltage_limits()


def test_d1_hold_and_evidence_match_reviewed_circuit() -> None:
    items = json.loads((POD / "footprint_manifest.json").read_bytes())["references"]
    d1 = items["D1"]
    assert d1["status"] == "SURGE_HOLD"
    assert items["U8"]["mpn"] == "LM74700QDBVRQ1"
    assert d1["mpn"] == "SM15T39CAY"
    assert d1["surge_screen"] == screen(d1["mpn"])
    assert d1["surge_screen"]["voltage_candidates"] == []
    assert d1["surge_screen"]["vbr_125c_v"] == [40.81, 45.1]
    pulses = d1["surge_screen"]["pulses"]
    assert pulses["10_1000_us"]["hot_buck_screen_margin_v"] == -19.29
    assert pulses["8_20_us"]["hot_absolute_margin_v"] == -11.67
    assert pulses["8_20_us"]["hot_recommended_margin_v"] == -16.67
    for file in ("RV.kicad_sym", POD.name + ".kicad_sch", POD.name + ".kicad_pcb"):
        assert '(property "Value" "SM15T39CAY [SURGE HOLD]"' in (POD / file).read_text(
            encoding="utf-8"
        )


def test_asymmetric_dc_standoff_and_hot_reverse_boundary() -> None:
    review = stopper_review()
    assert feedback_limits()[0] > 32
    assert review["buck_overshoot_budget_v"] == 4.06378
    assert review["opposed_reverse_standoff_margin_v"] == 1.6
    assert review["opposed_pairs_at_minus_24v"] == []
    assert review["opposed_pairs_at_minus_32v"] == []
    assert ("SM15T39AY", "SM15T18AY") in opposed_candidates(15.3)
    assert not opposed_candidates(15.301)
    assert review["status"] == "SURGE_HOLD"
    assert not review["isolation_recovery_and_pin_transients_verified"]
    assert not review["pulse_energy_and_linear_soa_verified"]


@pytest.mark.parametrize(
    ("wave", "positive", "negative", "opposed", "fet"),
    [("10_1000_us", 40.71, -19.29, -5.5255, 8.71), ("8_20_us", 23.33, -36.67, -18.6895, -8.67)],
)
def test_stop_voltage_boundaries(
    wave: str, positive: float, negative: float, opposed: float, fet: float
) -> None:
    pulse = stopper_review()["pulses"][wave]
    assert pulse["positive_limit_margin_v"] == positive
    assert pulse["off_fet_positive_margin_v"] == positive
    assert pulse["symmetric_negative_limit_margin_v"] == negative
    assert pulse["opposed_negative_margin_upper_v"] == opposed
    assert pulse["symmetric_held_32v_differential_margin_v"] == fet
    assert pulse["symmetric_held_32v_fet_margin_v"] == fet


def test_hot_clamp_evidence() -> None:
    report = json.loads((ROOT / "docs/reports/twin_v4/rv22_surge.json").read_bytes())
    assert report["physical_gate"] == "PHYSICAL_GATE_OPEN"
    assert report["status"] == "SURGE_HOLD"
    assert set(report["waves"]) == set(WAVES)
    for key, row in report["waves"].items():
        pulse = stopper_review()["pulses"][key]
        assert row["pos_v"] == pytest.approx(100 - pulse["positive_limit_margin_v"])
        assert row["neg_v"] == -row["pos_v"]
        assert row["opposed_v"] == pulse["opposed_negative_v_before_forward_drop"]
        assert row["held_span_v"] == pytest.approx(32 - row["neg_v"])
        assert row["isolated_dc_v"] == row["isolated_min_v"] == 0
        assert row["dc_v"] == -24 and row["ay_short_a"] == -12
        assert 32 < row["servo_peak_v"] <= feedback_limits()[1] < 40 < row["failed_peak_v"]
    assert report["automotive_fixture_80v_shunt"]["dump_current_a"] == pytest.approx(47, abs=0.03)


def test_hot_clamp_native_if_available() -> None:
    binary = shutil.which("ngspice_con") or shutil.which("ngspice")
    if not binary:
        pytest.skip("ngspice unavailable")
    actual = run(binary)
    expected = json.loads((ROOT / "docs/reports/twin_v4/rv22_surge.json").read_bytes())
    for name, metrics in expected["lm74800"]["cases"].items():
        assert actual["lm74800"]["cases"][name] == pytest.approx(metrics, rel=0.06, abs=0.02)
    for wave in WAVES:
        assert actual["waves"][wave] == pytest.approx(expected["waves"][wave], abs=0.02)
    assert actual["automotive_fixture_80v_shunt"] == pytest.approx(
        expected["automotive_fixture_80v_shunt"], abs=0.01
    )


def test_lm74800_voltage_boundaries() -> None:
    review = lm74800_review()
    assert review["positive_39ay_direct_65v_margin_upper_v"] == {
        "10_1000_us": 5.71,
        "8_20_us": -11.67,
    }
    assert review["negative"]["SM15T30AY"]["reverse_32v_margin_v"] == -6.4
    wide = review["negative"]["SM15T39AY"]
    assert wide["reverse_32v_margin_v"] == 1.3
    assert wide["pulses"]["8_20_us"]["direct_a_abs_margin_upper_v"] == -11.67
    assert wide["pulses"]["8_20_us"]["q2_100v_held_32v_margin_upper_v"] == -8.67
    assert review["q1_100v_full_dump_margin_v"] == -100
    assert review["q1_250v_full_dump_margin_v"] == 50


def test_lm74800_native_evidence_keeps_blockers_visible() -> None:
    report = json.loads((ROOT / "docs/reports/twin_v4/rv22_surge.json").read_bytes())
    result = report["lm74800"]
    assert set(result["cases"]) == set(lm74800_cases())
    assert result["analytic"] == lm74800_review()
    assert result["status"] == report["status"] == "SURGE_HOLD"
    assert report["physical_gate"] == "PHYSICAL_GATE_OPEN"
    assert result["hot_soa_margin"] is None
    assert result["full_pin_and_pulse_rating_verified"] is False
    dump = result["cases"]["unsuppressed_dump"]
    assert dump["vs_positive_margin_v"] < 0
    assert dump["buck_positive_margin_v"] > 0
    assert dump["q1_100v_margin_v"] < 0 < dump["q1_250v_margin_v"]
    assert dump["out_vs_min_v"] < -65
    assert dump["q1_energy_j"] > 0.0
