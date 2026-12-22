"""Lumped steady-state temple model and usable battery energy budget."""
from dataclasses import dataclass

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
