"""Reproduce feasibility-study cost tiers and make assumptions explicit."""
from dataclasses import dataclass
from decimal import Decimal
from math import ceil, isfinite

VOLUMES = (1, 10, 100, 1_000, 10_000, 100_000)
FX_INR_PER_USD = 92.39
STANDARD_GST = 0.18
PRESCRIPTION_SCENARIO_GST = 0.05


@dataclass(frozen=True)
class Cost:
    direct_usd: float
    tooling_cert_usd: float
    duty_logistics_warranty_usd: float
    reported_rounding_usd: float = 0

    @property
    def usd(self) -> float:
        return float(sum(Decimal(str(x)) for x in (
            self.direct_usd, self.tooling_cert_usd, self.duty_logistics_warranty_usd,
            self.reported_rounding_usd,
        )))

    def inr(self, fx: float = FX_INR_PER_USD, gst: float = 0.0) -> float:
        if not isfinite(fx) or fx <= 0 or not 0 <= gst < 1:
            raise ValueError("invalid FX or GST")
        return self.usd * fx * (1 + gst)


@dataclass(frozen=True)
class Offer:
    msrp_usd: float
    annual_opex_usd: float
    channel_fee: float = 0.10

    def net_from_retail(self, gst: float = STANDARD_GST) -> float:
        if not 0 <= gst < 1 or not 0 <= self.channel_fee < 1:
            raise ValueError("invalid tax or channel fee")
        return self.msrp_usd / (1 + gst) * (1 - self.channel_fee)

    def gross_margin(self, cost: Cost, gst: float = STANDARD_GST) -> float:
        net = self.net_from_retail(gst)
        return (net - cost.usd) / net

    def break_even(self, cost: Cost, *, attach: float = 0, saas_usd: float = 72,
                   saas_margin: float = 0.80, gst: float = STANDARD_GST) -> int:
        if not 0 <= attach <= 1 or not 0 <= saas_margin <= 1 or not isfinite(saas_usd) or saas_usd < 0:
            raise ValueError("invalid SaaS assumptions")
        contribution = self.net_from_retail(gst) - cost.usd + attach * saas_usd * saas_margin
        if contribution <= 0:
            raise ValueError("no finite break-even at this cost tier")
        return ceil(self.annual_opex_usd / contribution)


OFFERS = {
    "V1 Basic": Offer(149, 450_000),
    "V2 Lite": Offer(399, 850_000),
    "V3 Pro": Offer(699, 1_400_000),
    "V4 Research": Offer(4_999, 1_200_000),
}
# Order matches VOLUMES. The V3 10k reconciliation preserves the reported COGS
# total despite the $0.10 difference from summing displayed rounded line items.
_COMPONENTS = {
    "V1 Basic": (
        (272, 1800, 29.1), (165.2, 1100, 18.6), (100.2, 337.5, 11.9),
        (66.5, 63, 8.1), (47.1, 6.3, 5.9), (35, 0.6, 4.4),
    ),
    "V2 Lite": (
        (833.6, 3500, 103.7), (531.4, 2400, 69.3), (341.8, 940, 46.4),
        (236, 185, 33), (172.3, 18.5, 24.5), (131.7, 1.8, 18.9),
    ),
    "V3 Pro": (
        (1441.6, 5500, 174), (923.5, 3200, 116.9), (602.3, 1860, 79.5),
        (422, 355, 57.4), (311.6, 35.5, 43.1, -0.1), (242.2, 3.5, 33.8),
    ),
    "V4 Research": (
        (9111, 8000, 1420.7), (5995.5, 4200, 959.2), (3261, 1280, 524.4),
        (2380, 245, 390.2), (1805.2, 24.5, 298.7), (1441.6, 2.5, 239.8),
    ),
}

COSTS = {
    variant: dict(zip(VOLUMES, (Cost(*values) for values in rows), strict=True))
    for variant, rows in _COMPONENTS.items()
}


def fx_sensitivity(cost: Cost, relative_fx: float, *, imported_usd: float = 280) -> float:
    """USD-equivalent INR cost at baseline conversion, with the domestic share fixed."""
    if not isfinite(relative_fx) or relative_fx <= -1 or not 0 <= imported_usd <= cost.usd:
        raise ValueError("invalid currency sensitivity")
    return cost.usd + imported_usd * relative_fx


def yield_sensitivity(cost: Cost, relative_yield_loss: float,
                      *, waveguide_usd: float = 72) -> float:
    if not 0 <= relative_yield_loss < 1 or not 0 <= waveguide_usd <= cost.direct_usd:
        raise ValueError("invalid yield sensitivity")
    return cost.usd + waveguide_usd * (1 / (1 - relative_yield_loss) - 1)


def main() -> None:
    print("variant,volume,cogs_usd,cogs_inr,landed_18pct_inr,landed_5pct_scenario_inr")
    for variant, costs in COSTS.items():
        for volume, cost in costs.items():
            print(f"{variant},{volume},{cost.usd:.2f},{cost.inr():.2f},"
                  f"{cost.inr(gst=STANDARD_GST):.2f},{cost.inr(gst=PRESCRIPTION_SCENARIO_GST):.2f}")


if __name__ == "__main__":
    main()
