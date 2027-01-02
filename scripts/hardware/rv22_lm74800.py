"""Evaluate LM74800-Q1 voltage and energy envelopes with native ngspice."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from scripts.hardware.rv22_tvs import (
    BUCK_SCREEN_V,
    FAMILY,
    HOT_C,
    LM7480_A_MIN_V,
    LM7480_POS_V,
    LM7480_VS_MIN_V,
    Q1_CANDIDATE_VDS_V,
    VS_KNEE_125_V,
    WAVES,
    hot_pair,
    lm74800_review,
)

DECK = Path(__file__).resolve().parents[2] / "hardware/spice/rv22/lm74800_cutoff.cir"


def _tvs(mpn: str, wave: int) -> tuple[float, float, float]:
    rating = FAMILY[mpn]
    knee = rating.vbr_max * rating.factor(HOT_C)
    peak = hot_pair(rating)[wave]
    current = (rating.long_a, rating.short_a)[wave]
    return knee, (peak - knee) / current, peak + 2 * current


def cases() -> dict[str, str]:
    """Generate independent source fixtures so every transient starts settled."""
    result = {}
    for i, name in enumerate(WAVES):
        rise, half = ((10, 1000), (8, 20))[i]
        pos = _tvs("SM15T39CAY", i)
        neg_24 = _tvs("SM15T30CAY", i)
        neg_32 = _tvs("SM15T39CAY", i)
        for label, ts, sign in (
            ("positive", pos, 1),
            ("negative_24v", neg_24, -1),
            ("negative_32v", neg_32, -1),
        ):
            knee, _, peak = ts
            source = (
                f"PWL(0 32 1m 32 1001u {sign * knee}"
                f" {1001 + rise}u {sign * peak} {1001 + half}u {sign * (peak + knee) / 2}"
                f" {1001 + 2 * half}u 32)"
            )
            result[f"{label}_{name}"] = _include(
                source,
                2,
                pos,
                neg_24 if label.endswith("24v") else neg_32,
                rise * 1e-6 / 40,
                (1101 + 2 * half) * 1e-6,
                (1001 + 2 * half) * 1e-6,
            )
    pos_open = (1000.0, 1.0, 1000.0)  # No credit from a positive shunt below 200 V.
    neg = _tvs("SM15T39CAY", 0)
    for name, peak in (("unsuppressed_dump", 200), ("suppressed_dump", 65)):
        result[name] = _include(
            f"PWL(0 32 1m 32 6m {peak} 356m {peak} 361m 32)",
            2,
            pos_open,
            neg,
            20e-6,
            0.365,
            0.356,
        )
    result["pulse_1"] = _include(
        "PWL(0 32 1m 32 1001u -600 2m -300 3m 32)",
        50,
        pos_open,
        neg,
        0.1e-6,
        0.004,
        0.003,
    )
    for sign, names in ((-1, (24, 32)), (1, (9, 32))):
        for v in names:
            name = f"reverse_{v}v" if sign < 0 else f"continuous_{v}v"
            result[name] = _include(
                f"PWL(0 32 1m 32 1.1m {sign * v} 31m {sign * v})",
                2 if sign < 0 else 0.01,
                pos_open,
                neg,
                2e-6,
                0.031,
                0.03,
            )
    return result


def _include(
    source: str,
    rs: float,
    pos: tuple[float, float, float],
    neg: tuple[float, float, float],
    step: float,
    end: float,
    fault_end: float,
) -> str:
    return (
        f"Vsource source 0 {source}\n"
        f".param rs={rs} rbase={0.01 if rs == 50 else rs} zp={pos[0]} rp={pos[1]} zn={neg[0]} rn={neg[1]}\n"
        f".param step={step} endtime={end} faultend={fault_end}\n"
        f".param zk={VS_KNEE_125_V} lag=4u ovthreshold=1.28\n"
    )


def evaluate(
    binary: str,
    work: Path,
    batch: Callable[[str, Path, str], dict[str, float]],
) -> dict[str, Any]:
    deck = DECK.read_text(encoding="ascii")
    metrics = {}
    for name, include in cases().items():
        (work / "case.inc").write_text(include, encoding="ascii")
        data = batch(binary, work, deck)
        metrics[name] = {
            **data,
            "vs_positive_margin_v": round(LM7480_POS_V - data["vs_max_v"], 6),
            "vs_negative_abs_margin_v": round(data["vs_min_v"] - LM7480_VS_MIN_V, 6),
            "a_negative_abs_margin_v": round(data["a_min_v"] - LM7480_A_MIN_V, 6),
            "buck_positive_margin_v": round(BUCK_SCREEN_V - data["buck_max_v"], 6),
            "q1_100v_margin_v": round(100 - data["q1_vds_max_v"], 6),
            "q1_250v_margin_v": round(Q1_CANDIDATE_VDS_V - data["q1_vds_max_v"], 6),
            "q2_100v_margin_v": round(100 - data["q2_vds_max_v"], 6),
        }
    dump = metrics["unsuppressed_dump"]
    wide_short = metrics["negative_32v_8_20_us"]
    checks = {
        "buck_positive_limit_in_fixtures": all(
            d["buck_positive_margin_v"] > 0 for d in metrics.values()
        ),
        "vs_positive_design_limit": min(d["vs_positive_margin_v"] for d in metrics.values()) > 0,
        "out_vs_negative_absolute_limit": min(d["out_vs_min_v"] for d in metrics.values()) > -65,
        "wide_reverse_a_absolute_limit": wide_short["a_negative_abs_margin_v"] > 0,
        "wide_reverse_q2_100v_limit": wide_short["q2_100v_margin_v"] > 0,
        "full_dump_q1_100v_limit": dump["q1_100v_margin_v"] > 0,
        "full_dump_q1_250v_limit": dump["q1_250v_margin_v"] > 0,
    }
    return {
        "modeled_checks": checks,
        "model": "125 C behavioral envelope with illustrative gate delay and TVS slopes",
        "analytic": lm74800_review(),
        "cases": metrics,
        "hot_soa_margin": None,
        "full_pin_and_pulse_rating_verified": False,
        "status": "SURGE_HOLD",
    }
