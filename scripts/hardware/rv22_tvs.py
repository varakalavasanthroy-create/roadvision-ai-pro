"""Pod D1 voltage screen at the two ST table currents. No pulse-energy qualification."""

from __future__ import annotations

from typing import Any, NamedTuple

# ST DS6928 Rev 6, Table 2 and notes 1–4. CAY is the bidirectional variant.
ST = "https://www.st.com/resource/en/datasheet/sm15t39cay.pdf#page=3"
# LM74700-Q1 Rev G §§6.1, 6.3. EN is tied to ANODE in this particular circuit.
TI = "https://www.ti.com/lit/ds/symlink/lm74700-q1.pdf#page=5"
CONTROLLER = "LM74700QDBVRQ1"
RAIL_MAX_V = 32
ABS_V = 65
RECOMMENDED_V = 60
BUCK_SCREEN_V = 40
HOT_C = 125


class Rating(NamedTuple):
    vrm: float
    vbr_min: float
    vbr_max: float
    long_v: float  # 10/1000 µs
    long_a: float
    short_v: float  # 8/20 µs
    short_a: float
    alpha_e4: float  # units of 10^-4 per °C

    def factor(self, tj_c: int) -> float:
        return 1 + self.alpha_e4 * 1e-4 * (tj_c - 25)

    def within_voltage_limits(self) -> bool:
        # Use the unrounded values. The 65 V absolute limit is strictly excluded.
        return self.vrm >= RAIL_MAX_V and all(
            clamp * self.factor(t) < ABS_V
            for clamp in (self.long_v, self.short_v)
            for t in (25, HOT_C)
        )


FAMILY = {
    "SM15T6V8CAY": Rating(5.80, 6.45, 7.14, 10.5, 143, 13.4, 746, 5.7),
    "SM15T7V5CAY": Rating(6.40, 7.13, 7.88, 11.3, 132, 14.5, 690, 6.1),
    "SM15T10CAY": Rating(8.55, 9.5, 10.5, 14.5, 103, 18.6, 538, 7.3),
    "SM15T12CAY": Rating(10.2, 11.4, 12.6, 16.7, 90, 21.7, 461, 7.8),
    "SM15T15CAY": Rating(12.8, 14.3, 15.8, 21.2, 71, 27.2, 368, 8.4),
    "SM15T18CAY": Rating(15.3, 17.1, 18.9, 25.2, 59.5, 32.5, 308, 8.8),
    "SM15T22CAY": Rating(18.8, 20.9, 23.1, 30.6, 49, 39.3, 254, 9.2),
    "SM15T24CAY": Rating(20.5, 22.8, 25.2, 33.2, 45, 42.8, 234, 9.4),
    "SM15T27CAY": Rating(23.1, 25.7, 28.4, 37.5, 40, 48.3, 207, 9.6),
    "SM15T30CAY": Rating(25.6, 28.5, 31.5, 41.5, 36, 53.5, 187, 9.7),
    "SM15T33CAY": Rating(28.2, 31.4, 34.7, 45.7, 33, 59, 169, 9.8),
    "SM15T36CAY": Rating(30.8, 34.2, 37.8, 49.9, 30, 64.3, 156, 9.9),
    "SM15T39CAY": Rating(33.3, 37.1, 41.0, 53.9, 28, 69.7, 143, 10),
    "SM15T47CAY": Rating(40.2, 44.7, 49.4, 64.5, 23.2, 84, 119, 10.1),
    "SM15T56CAY": Rating(48, 53.3, 58.9, 77.4, 20, 100, 100, 10.3),
    "SM15T68CAY": Rating(58.1, 64.6, 71.4, 92, 16.3, 121, 83, 10.4),
    "SM15T75CAY": Rating(64.1, 71.3, 78.8, 103, 14.6, 134, 75, 10.5),
    "SM15T82CAY": Rating(70, 77.8, 86, 113, 13.9, 146, 69, 10.5),
}


def screen(mpn: str) -> dict[str, Any]:
    """Keep a failed design visible even when its package passes geometric DRC."""
    part = FAMILY[mpn]
    scale = part.factor(HOT_C)
    pulses = {}
    for name, volts, amps in (
        ("10_1000_us", part.long_v, part.long_a),
        ("8_20_us", part.short_v, part.short_a),
    ):
        hot = volts * scale
        pulses[name] = {
            "table_ipp_a": amps,
            "clamp_25c_v": volts,
            "clamp_125c_v": round(hot, 5),
            "hot_absolute_margin_v": round(ABS_V - hot, 5),
            "hot_recommended_margin_v": round(RECOMMENDED_V - hot, 5),
            "hot_buck_screen_margin_v": round(BUCK_SCREEN_V - hot, 5),
        }
    return {
        "sources": [ST, TI],
        "controller": CONTROLLER,
        "input_max_v": RAIL_MAX_V,
        "vrm_v": part.vrm,
        "standoff_margin_v": round(part.vrm - RAIL_MAX_V, 5),
        "vbr_25c_v": [part.vbr_min, part.vbr_max],
        "vbr_125c_v": [round(v * scale, 5) for v in (part.vbr_min, part.vbr_max)],
        "alpha_per_c": part.alpha_e4 / 10000,
        "pulses": pulses,
        "family_size": len(FAMILY),
        "voltage_candidates": [n for n, r in FAMILY.items() if r.within_voltage_limits()],
        "pulse_energy_qualified": False,
    }
