"""Independent low-order circuit screen for hosts without a SPICE engine."""

import math
from pathlib import Path

import numpy as np

from hardware.spice.validate import ROOT, check_output


def number(value: str) -> float:
    units = {"u": 1e-6, "m": 1e-3, "n": 1e-9, "k": 1e3}
    return float(value[:-1]) * units[value[-1]] if value[-1] in units else float(value)


def extract(path: Path, name: str) -> list[float]:
    text = path.read_text("ascii").replace("\n+", " ")
    line = next(line for line in text.splitlines() if line.startswith(name + " "))
    fields = line.split("PWL(")[1].rstrip(")").split()
    return list(map(number, fields))


def screen() -> dict[str, dict[str, float]]:
    # Linearized TVS, reverse diode and first-order regulator stages.
    # PWL stimulus is read from the actual deck. No breakdown-energy claim.
    wave = extract(ROOT / "iso7637_power_protection.cir", "Vbat")
    time = np.linspace(0, 1, 200001)
    stimulus = np.interp(time, wave[::2], wave[1::2])
    bus = np.maximum(0.0, stimulus - 0.32) * 200 / 202
    bus = np.where(bus < 35, bus, 35 + (bus - 35) * 0.05 / 2.05)
    # Approximate discharge path at the reverse-polarity transition.
    for j in range(1, len(bus)):
        bus[j] = max(bus[j], bus[j - 1] * math.exp(-5e-6 / 0.002))
    five = np.clip(bus - 0.25, 0.0, 5.0) * 20 / 20.05
    three = np.clip(five - 0.2, 0.0, 3.3) * 33 / 33.1
    on = (time >= 0.001) & (time <= 0.89)
    iso = {
        "maxbus": float(bus.max()),
        "max5": float(five.max()),
        "min5": float(five[on].min()),
        "max3": float(three.max()),
        "min3": float(three[on].min()),
        "reverse5": float(five[190000]),
        "reverse3": float(three[190000]),
        "recover": float(five[199000]),
    }
    # Independent timer and optical tail at 1 us resolution.
    t = np.arange(0.0, 0.016, 1e-6)
    timer = 3.3 * np.exp(-t / 0.005)
    trip = t[np.argmax(timer < 1.214)]
    gate = 3.3 * np.exp(-np.maximum(0, t - trip) / (470 * 47e-9))
    off = t[np.argmax(gate < 1.0)]
    flux = np.exp(-np.maximum(0, t - off) / 0.00033)
    d2 = {
        "electrical": float(off - trip),
        "optical": float(t[np.argmax(flux <= 0.01)]),
        "lit": float(flux[0]),
        "dark": float(flux[-1]),
    }
    wave = extract(ROOT / "tmp112_thermal_cutoff.cir", "Vleft")
    clock = np.linspace(0, 0.045, 45001)
    temp = np.interp(clock, wave[::2], wave[1::2])
    supply = 3.3 * (np.maximum.accumulate(temp) < 43)
    idx = int(np.argmax(supply == 0))
    thermal = {
        "cutoff": float(clock[idx]),
        "threshold": float(temp[idx]),
        "before": float(supply[19000]),
        "held": float(supply[43000]),
    }
    results = {
        "iso7637_power_protection": iso,
        "d2_watchdog_blanking": d2,
        "tmp112_thermal_cutoff": thermal,
    }
    for name, values in results.items():
        check_output(name, "\n".join(f"{k} = {v}" for k, v in values.items()))
    return results


if __name__ == "__main__":
    print("Reduced-order SIL only", screen())
