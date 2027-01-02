"""Run the isolated RV-22 hot-voltage envelopes. No credit for survival or release."""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from scripts.hardware.rv22_lm74800 import evaluate as evaluate_lm74800
from scripts.hardware.rv22_tvs import (
    BUCK_SCREEN_V,
    FAMILY,
    HOT_C,
    RAIL_MAX_V,
    WAVES,
    feedback_limits,
    hot_pair,
    stopper_review,
)

ROOT = Path(__file__).resolve().parents[2]
SPICE = ROOT / "hardware/spice"
DECK = SPICE / "rv22/hot_clamp.cir"
LAB = ROOT / "build/rv22_ngspice"


def corners(index: int) -> str:
    """De-embed the source resistor at the respective ST peak currents."""
    rise, half = ((10, 1000), (8, 20))[index]
    terms = [f".param tr={rise}u th={half}u vfbmax={feedback_limits()[1]}"]
    for letter, mpn in (("p", "SM15T39CAY"), ("n", "SM15T30CAY")):
        d = FAMILY[mpn]
        knee = d.vbr_max * d.factor(HOT_C)
        clamp = hot_pair(d)[index]
        amps = (d.long_a, d.short_a)[index]
        # Interpolate the two published endpoints, avoiding rounded RD error at IPP.
        terms.append(
            f".param z{letter}={knee} r{letter}={(clamp - knee) / amps} {letter}k={clamp + 2 * amps}"
        )
    return "\n".join(terms) + "\n"


def batch(binary: str, work: Path, deck: str) -> dict[str, float]:
    path = work / "test.cir"
    path.write_text(deck, encoding="ascii")
    log = work / "batch.log"
    subprocess.run(
        [binary, "-n", "-b", "-o", log.name, path.name],
        cwd=work,
        timeout=60,
        check=True,
        capture_output=True,
    )
    out = log.read_text(errors="replace").lower()
    names = re.findall(r"(?im)^\.meas tran (\w+)", deck)
    values = {}
    for name in names:
        match = re.search(rf"(?m)^{name}\s*=\s*([-+.0-9e]+)", out)
        if not match or not math.isfinite(float(match[1])):
            raise ValueError(f"Missing or invalid {name} in {log}")
        values[name] = round(float(match[1]), 6)
    if not values or "simulation(s) aborted" in out or "fatal error" in out:
        raise ValueError(f"Incomplete ngspice run in {log}")
    return values


def load_dump_deck() -> str:
    """Minimum source current to absorb for an 80 V ceiling, independent of TVS model."""
    original = (SPICE / "iso7637_power_protection.cir").read_text(encoding="utf-8")
    fixture = original[original.index("Vbat bat") : original.index("Dreverse")]
    if "Rsource bat raw 2" not in fixture:
        raise ValueError("Recheck the load-dump generator and source resistance")
    return (
        "RV-22 existing automotive input waveform, ideal 80 V shunt bound\n"
        + fixture
        + """Blimit raw 0 I={max(0,(v(raw)-80)/1m)}
Bcurrent sense 0 V={max(0,v(bat,raw)/2)}
.tran 10u 1
.meas tran peak_source_v max v(bat)
.meas tran reverse_source_v min v(bat)
.meas tran dump_current_a max v(sense) from=430m to=641m
.meas tran dump_charge_c integ v(sense) from=430m to=641m
.end
"""
    )


def run(binary: str) -> dict[str, Any]:
    version = subprocess.check_output([binary, "-v"], text=True, timeout=15)
    ident = re.search(r"ngspice-\d+(?:\.\d+)*", version, re.I)
    if not ident:
        raise ValueError("Cannot identify ngspice")
    LAB.mkdir(parents=True, exist_ok=True)
    waves = {}
    with TemporaryDirectory(dir=LAB) as tmp:
        work = Path(tmp)
        for i, wave in enumerate(WAVES):
            (work / "corners.inc").write_text(corners(i), encoding="ascii")
            data = batch(binary, work, DECK.read_text(encoding="ascii"))
            high = hot_pair(FAMILY["SM15T39CAY"])[i]
            low = hot_pair(FAMILY["SM15T30CAY"])[i]
            for key, bound in (
                ("pos_v", high),
                ("neg_v", -high),
                ("opposed_v", -low),
                ("held_span_v", RAIL_MAX_V + high),
                ("dc_v", -24),
            ):
                if not math.isclose(data[key], bound, abs_tol=0.001):
                    raise ValueError(f"{wave} {key} outside fixture tolerance")
            if not (
                data["isolated_min_v"] >= -0.001
                and data["isolated_dc_v"] >= -0.001
                and RAIL_MAX_V < data["servo_peak_v"] < BUCK_SCREEN_V < data["failed_peak_v"]
            ):
                raise ValueError(f"{wave} isolation or buck comparison failed")
            waves[wave] = data
        dump = batch(binary, work, load_dump_deck())
        lm74800 = evaluate_lm74800(binary, work, batch)
    return {
        "solver": ident[0],
        "model": "125 C voltage screen only. Ideal reverse isolation and instantaneous FB limit.",
        "status": stopper_review()["status"],
        "physical_gate": "PHYSICAL_GATE_OPEN",
        "waves": waves,
        "lm74800": lm74800,
        "automotive_fixture_80v_shunt": dump,
    }


if __name__ == "__main__":
    exe = shutil.which("ngspice_con") or shutil.which("ngspice")
    if not exe:
        raise SystemExit("ngspice required")
    result = json.dumps(run(exe), indent=2, sort_keys=True) + "\n"
    (LAB / "rv22_surge.json").write_bytes(result.encode("utf-8"))
    print(result, end="")
