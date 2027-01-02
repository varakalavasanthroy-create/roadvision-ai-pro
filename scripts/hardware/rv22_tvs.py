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


# ADI LTC4364 Rev B pp. 2–3, 12 and 18. Only the #W ordering table is automotive.
ADI = "https://www.analog.com/media/en/technical-documentation/data-sheets/ltc4364-1-4364-2.pdf"
FET = "https://www.st.com/resource/en/datasheet/std105n10f7ag.pdf#page=3"
BLOCKER = "https://www.st.com/resource/en/datasheet/stth802sfy.pdf#page=2"
REVERSE_V = 24  # Magnitude of the existing iso7637_power_protection.cir reversal
STOPPER_POS_V = 100
STOPPER_NEG_V = 40  # Magnitude. Never use the positive absolute max for reversal.
FET_VDS_V = 100
WAVES = ("10_1000_us", "8_20_us")


def hot_pair(part: Rating) -> tuple[float, float]:
    return part.long_v * part.factor(HOT_C), part.short_v * part.factor(HOT_C)


def opposed_candidates(reverse_v: float) -> list[tuple[str, str]]:
    """Necessary voltage tests only. Each conducting mate actually adds VF >= 0."""
    # AY and CAY share Table 2 avalanche data. Use AY devices in series opposition.
    return [
        (p.replace("CAY", "AY"), n.replace("CAY", "AY"))
        for p, pos in FAMILY.items()
        for n, neg in FAMILY.items()
        if pos.vrm >= RAIL_MAX_V
        and neg.vrm >= reverse_v
        and max(hot_pair(pos)) < min(STOPPER_POS_V, FET_VDS_V)
        and max(hot_pair(neg)) < STOPPER_NEG_V
        and max(hot_pair(neg)) + RAIL_MAX_V < FET_VDS_V
    ]


def feedback_limits() -> tuple[float, float]:
    """Proposed OUT-to-FB 27k / FB-to-GND 1k, ±0.1% total, ±1 µA FB bias."""
    lo, hi = 0.999, 1.001
    return (
        1.22 * (1 + 27 * lo / hi) - 27e3 * lo * 1e-6,
        1.28 * (1 + 27 * hi / lo) + 27e3 * hi * 1e-6,
    )


def stopper_review() -> dict[str, Any]:
    """Evaluate direct exposure and a passive pair before any isolation credit.

    A negative pulse can place the charged OUT above VCC by OUT + |VIN|.
    Use that full span for the off-state reverse FET screen too, without
    relying on a series body diode drop. Positive stress assumes OUT = 0.
    """
    pos = FAMILY["SM15T39CAY"]
    neg = min((d for d in FAMILY.values() if d.vrm >= REVERSE_V), key=lambda d: d.vrm)
    pulses = {}
    for name, high, low in zip(WAVES, hot_pair(pos), hot_pair(neg), strict=True):
        pulses[name] = {
            "positive_limit_margin_v": round(STOPPER_POS_V - high, 5),
            "off_fet_positive_margin_v": round(FET_VDS_V - high, 5),
            "symmetric_negative_limit_margin_v": round(STOPPER_NEG_V - high, 5),
            "symmetric_held_32v_differential_margin_v": round(100 - RAIL_MAX_V - high, 5),
            "symmetric_held_32v_fet_margin_v": round(FET_VDS_V - RAIL_MAX_V - high, 5),
            "opposed_negative_v_before_forward_drop": round(-low, 5),
            "opposed_negative_margin_upper_v": round(STOPPER_NEG_V - low, 5),
            "opposed_held_32v_fet_margin_upper_v": round(FET_VDS_V - RAIL_MAX_V - low, 5),
        }
    lo, hi = feedback_limits()
    return {
        "status": "SURGE_HOLD",
        "sources": [ADI, FET, BLOCKER, ST],
        "review_only": ["LTC4364HMS-2#WPBF", "STD105N10F7AG", "STTH802SFY"],
        "symmetric": "SM15T39CAY",
        "opposed": ["SM15T39AY", "SM15T30AY"],
        "opposed_reverse_standoff_margin_v": round(neg.vrm - REVERSE_V, 5),
        "opposed_pairs_at_minus_24v": opposed_candidates(REVERSE_V),
        "opposed_pairs_at_minus_32v": opposed_candidates(RAIL_MAX_V),
        "pulses": pulses,
        "static_feedback_limits_v": [round(lo, 5), round(hi, 5)],
        "buck_overshoot_budget_v": round(BUCK_SCREEN_V - hi, 5),
        "isolation_recovery_and_pin_transients_verified": False,
        "pulse_energy_and_linear_soa_verified": False,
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
        "stopper_review": stopper_review(),
    }


# TI SNOSD95C §§7.1, 7.3, 10.3 and EVM SLVUBU3A §2.9 describe different
# load cases. Use 65 V as the project positive design ceiling, below 70 V
# absolute maximum. VS has its own -1 V absolute limit.
LM7480 = "https://www.ti.com/lit/ds/symlink/lm7480-q1.pdf"
LM7480_EVM = "https://www.ti.com/lit/ug/slvubu3a/slvubu3a.pdf"
FET_250 = "https://www.st.com/resource/en/datasheet/std18nf25.pdf"
VS_ZENER = "https://www.vishay.com/docs/86573/bzg03b-m-serie.pdf"
SM8S = "https://www.vishay.com/docs/88387/sm8s.pdf"
LM7480_POS_V = 65.0
LM7480_A_MIN_V = -65.0
LM7480_VS_MIN_V = -1.0
LOAD_DUMP_V = 200.0
Q1_CANDIDATE_VDS_V = 250.0
# BZG03B62-M, Table 1: 63.24 V max at 10 mA, temperature coefficient
# max +0.13%/K. This is a sensitivity at fixed current, not a hot macro-model.
VS_KNEE_125_V = 63.24 * (1 + 0.0013 * (HOT_C - 25))


def lm74800_review() -> dict[str, Any]:
    """Screen standalone TVS endpoints before additional forward drop or ringing."""
    pos = FAMILY["SM15T39CAY"]
    pairs = {}
    for key, part in (("SM15T30AY", FAMILY["SM15T30CAY"]), ("SM15T39AY", pos)):
        pulses = {}
        for wave, clamp in zip(WAVES, hot_pair(part), strict=True):
            pulses[wave] = {
                "clamp_v_before_mate_drop": round(-clamp, 5),
                "direct_a_abs_margin_upper_v": round(clamp + LM7480_A_MIN_V, 5) * -1,
                "q2_100v_held_32v_margin_upper_v": round(FET_VDS_V - RAIL_MAX_V - clamp, 5),
            }
        pairs[key] = {
            "reverse_24v_margin_v": round(part.vrm - 24, 5),
            "reverse_32v_margin_v": round(part.vrm - 32, 5),
            "pulses": pulses,
        }
    return {
        "controller": "LM74800QDRRRQ1",
        "q1_voltage_candidate": "STD18NF25",
        "q2_candidate": "STD105N10F7AG",
        "vs_reference_zener": "BZG03B62-M",
        "sources": [LM7480, LM7480_EVM, ST, FET, FET_250, VS_ZENER, SM8S],
        "positive_39ay_standoff_margin_v": round(pos.vrm - RAIL_MAX_V, 5),
        "positive_39ay_direct_65v_margin_upper_v": {
            wave: round(LM7480_POS_V - clamp, 5)
            for wave, clamp in zip(WAVES, hot_pair(pos), strict=True)
        },
        "negative": pairs,
        "vs_fixed_test_current_hot_sensitivity_v": round(VS_KNEE_125_V, 5),
        "q1_100v_full_dump_margin_v": FET_VDS_V - LOAD_DUMP_V,
        "q1_250v_full_dump_margin_v": Q1_CANDIDATE_VDS_V - LOAD_DUMP_V,
    }
