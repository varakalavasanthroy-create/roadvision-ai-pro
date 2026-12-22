"""Architecture C preventive thermal envelope and reference battery calculations."""
from dataclasses import dataclass, field
from math import exp

from sim.physics.atmosphere import nonnegative

R_TH_SKIN_K_W = 4.8


@dataclass(frozen=True)
class Architecture:
    power_w: float
    battery_wh: float
    usable_fraction: float = 0.88
    external_battery_load_w: float = 0

    def runtime_min(self) -> float:
        nonnegative(self.power_w, self.battery_wh, self.usable_fraction,
                    self.external_battery_load_w)
        combined_load = self.power_w + self.external_battery_load_w
        if combined_load == 0 or self.usable_fraction > 1:
            raise ValueError("invalid power or utilization")
        return 60 * self.battery_wh * self.usable_fraction / combined_load

    def skin_c(self, cabin_c: float, resistance_k_w: float = R_TH_SKIN_K_W) -> float:
        nonnegative(abs(cabin_c), resistance_k_w, self.power_w)
        return cabin_c + self.power_w * resistance_k_w


# B shares its battery with the puck. The C pod draws vehicle power.
ARCHITECTURES = {
    "A": Architecture(3.85, 0.95),
    "B": Architecture(0.92, 18.5, 0.85, 6.8),
    "C": Architecture(0.65, 0.85),
    "D": Architecture(0.18, 0.45),
}


def cabin_sweep() -> dict[str, tuple[float, float, float, float]]:
    return {
        name: (arch.runtime_min(), arch.skin_c(28), arch.skin_c(38), arch.skin_c(45))
        for name, arch in ARCHITECTURES.items()
    }


# Provisional effective rise per total wearable watt and time constant in seconds.
# These are sensitivity inputs, not component ratings or measured thermal paths.
NODES = {
    "brow": (4.0, 100.0),
    "left_temple": (4.6, 110.0),
    "right_temple": (4.8, 110.0),
    "projector": (12.0, 45.0),
    "battery": (5.0, 180.0),
    "skin": (R_TH_SKIN_K_W, 120.0),
}


@dataclass(frozen=True)
class ThermalSample:
    elapsed_s: float
    power_w: float
    nodes_c: dict[str, float]
    uncertainty_c: float

    @property
    def contact_band_c(self) -> tuple[float, float]:
        hottest = max(self.nodes_c[k] for k in ("brow", "left_temple", "right_temple", "skin"))
        return hottest - self.uncertainty_c, hottest + self.uncertainty_c


def preventive_power_w(cabin_c: float, *, request_w: float = 0.65,
                       uncertainty_c: float = 0.2, reserve_c: float = 0.1) -> float:
    """Limit at entry, before contact heats up. Outside the active envelope stay passive."""
    nonnegative(abs(cabin_c), request_w, uncertainty_c, reserve_c)
    headroom = 41.0 - cabin_c - uncertainty_c - reserve_c
    cap_w = min(request_w, headroom / R_TH_SKIN_K_W)
    return cap_w if cabin_c <= 38 and cap_w >= 0.50 else 0.0


def thermal_transient(cabin_c: float, elapsed_s: float, *, initial_c: float | None = None,
                      uncertainty_c: float = 0.2, passive: bool = False) -> ThermalSample:
    """Exact first-order step response for fixed ambient and fixed capped input."""
    start = cabin_c if initial_c is None else initial_c
    nonnegative(abs(start), elapsed_s, abs(cabin_c), uncertainty_c)
    power = preventive_power_w(cabin_c, uncertainty_c=uncertainty_c)
    if passive or start + uncertainty_c >= 41:
        power = 0.0
    nodes = {}
    for name, (resistance, tau_s) in NODES.items():
        steady = cabin_c + resistance * power
        nodes[name] = steady + (start - steady) * exp(-elapsed_s / tau_s)
    return ThermalSample(elapsed_s, power, nodes, uncertainty_c)


@dataclass
class SolarSoak:
    """A storage rating alone cannot clear a latched restart inhibit."""
    peak_c: float
    verified_limit_c: float | None = None
    inhibited: bool = field(init=False, default=True)

    def __post_init__(self) -> None:
        nonnegative(self.peak_c)
        if self.peak_c < 60:
            raise ValueError("expected parked soak of at least 60 C")
        if self.verified_limit_c is not None:
            nonnegative(self.verified_limit_c)

    @property
    def within_storage_rating(self) -> bool:
        return self.verified_limit_c is not None and self.peak_c <= self.verified_limit_c

    def recover(self, cabin_c: float, contact_upper_c: float, *, pack_and_unit_ok: bool,
                deliberate_reset: bool) -> bool:
        self.inhibited = True
        nonnegative(abs(cabin_c), abs(contact_upper_c))
        if (self.within_storage_rating and pack_and_unit_ok and deliberate_reset
                and cabin_c <= 38 and contact_upper_c <= 39):
            self.inhibited = False
        return not self.inhibited
