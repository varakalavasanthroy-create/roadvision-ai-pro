"""Mocked optical measurements. Input times are independent station clock readings."""
from collections.abc import Callable
from dataclasses import asdict, dataclass

from validation.eol.unit_traceability_bundle import Signer, StationResult, Unit, finish


@dataclass(frozen=True)
class Reading:
    aligned: bool
    vlt_pct: float
    haze_pct: float
    q_red: float
    q_yellow: float
    q_green: float
    q_blue: float
    night_min_nits: float
    night_max_nits: float
    day_peak_nits: float
    foveal_lit_pixels: int
    trigger_us: int
    dark_us: int
    timing_uncertainty_us: int


def run(unit: Unit, read: Callable[[], Reading], sign: Signer) -> StationResult:
    r = read()
    delta = r.dark_us - r.trigger_us
    checks = {
        "waveguide": r.aligned is True,
        "vlt": 85 <= r.vlt_pct <= 100,
        "haze": 0 <= r.haze_pct <= 3,
        "red": r.q_red >= 0.80,
        "other_q": all(v >= 0.60 for v in (r.q_yellow, r.q_green, r.q_blue)),
        "night": 5 <= r.night_min_nits <= r.night_max_nits <= 15,
        "day": 0 < r.day_peak_nits <= 1500,
        "central_5deg": r.foveal_lit_pixels == 0,
        "blanking": r.trigger_us >= 0 and delta >= 0 and r.timing_uncertainty_us >= 0
        and delta + r.timing_uncertainty_us < 15_000,
    }
    return finish(unit, "EOL-2", __file__, "C-09", "H-04", asdict(r), checks, sign)
