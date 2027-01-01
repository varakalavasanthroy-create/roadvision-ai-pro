"""RV-22 electrical release holds are independent of footprint and routing checks."""

import json
from pathlib import Path

import pytest

from scripts.hardware.rv22_tvs import FAMILY, RAIL_MAX_V, Rating, screen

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
