import pytest

from economics.bom_unit_economics import (
    COSTS,
    FX_INR_PER_USD,
    OFFERS,
    PRESCRIPTION_SCENARIO_GST,
    STANDARD_GST,
    VOLUMES,
    fx_sensitivity,
    yield_sensitivity,
)


def test_cost_matrix_and_10k_tax_scenarios() -> None:
    assert COSTS.keys() == OFFERS.keys()
    for costs in COSTS.values():
        assert tuple(costs) == VOLUMES
        assert all(a.usd > b.usd for a, b in zip(list(costs.values())[:-1],
                                                list(costs.values())[1:], strict=True))
    pro = COSTS["V3 Pro"]
    assert tuple(pro[n].usd for n in (1000, 10000, 100000)) == (834.4, 390.1, 279.5)
    assert pro[10000].inr() == pytest.approx(390.1 * FX_INR_PER_USD)
    assert pro[10000].inr(gst=STANDARD_GST) == pytest.approx(42_529.99, abs=5)
    assert pro[10000].inr(gst=PRESCRIPTION_SCENARIO_GST) < pro[10000].inr(gst=STANDARD_GST)


def test_pro_margins_and_break_even() -> None:
    cost, offer = COSTS["V3 Pro"][10000], OFFERS["V3 Pro"]
    assert offer.net_from_retail() == pytest.approx(533.1, abs=0.05)
    assert offer.gross_margin(cost) == pytest.approx(0.268, abs=0.0005)
    assert offer.break_even(cost) == 9788
    assert offer.break_even(cost, attach=1) == pytest.approx(6980, abs=6)
    assert offer.break_even(cost, attach=0.5) < offer.break_even(cost)
    with pytest.raises(ValueError, match="no finite break-even"):
        offer.break_even(COSTS["V3 Pro"][1000])


def test_fx_and_waveguide_yield_sensitivity() -> None:
    cost = COSTS["V3 Pro"][10000]
    assert fx_sensitivity(cost, 0.1) == pytest.approx(418.1)
    assert fx_sensitivity(cost, -0.1) == pytest.approx(362.1)
    assert yield_sensitivity(cost, 0.25) - cost.usd == pytest.approx(24)
