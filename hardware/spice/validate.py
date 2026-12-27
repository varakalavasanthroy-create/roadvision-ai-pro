"""Check deck structure and enforce numerical limits whenever ngspice is available."""

import math
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIMITS = {
    "d2_watchdog_blanking": {
        "electrical": (0, 0.002),
        "optical": (0, 0.015),
        "lit": (0.95, 1.01),
        "dark": (-0.01, 0.01),
    },
    "iso7637_power_protection": {
        "maxbus": (32, 40),
        "max5": (4.75, 5.25),
        "min5": (4.75, 5.25),
        "max3": (3.135, 3.465),
        "min3": (3.135, 3.465),
        "reverse5": (-0.01, 0.05),
        "reverse3": (-0.01, 0.05),
        "recover": (4.75, 5.25),
    },
    "tmp112_thermal_cutoff": {
        "cutoff": (0.01999, 0.02002),
        "threshold": (42.999, 43.001),
        "before": (3.2, 3.4),
        "held": (-0.01, 0.01),
    },
}


def check_output(name: str, report: str) -> dict[str, float]:
    metrics = {
        k.lower(): float(v) for k, v in re.findall(r"(?im)^\s*(\w+)\s*=\s*([-+0-9.eE]+)", report)
    }
    for key, (lo, hi) in LIMITS[name].items():
        value = metrics.get(key, math.nan)
        if not lo < value < hi:
            raise ValueError(f"{name} {key} missing or out of bounds ({value})")
    return metrics


def validate(path: Path) -> str:
    data = path.read_text("ascii").lower().replace("\n+", " ")
    lines = [s.strip() for s in data.splitlines()[1:] if s.strip() and not s.startswith("*")]
    if lines[-1] != ".end" or len([s for s in lines if s.startswith(".tran ")]) != 1:
        raise ValueError("invalid transient deck")
    names = set()
    for line in lines:
        fields = line.split()
        if not re.match(r"^(?:[rbcmvsd]\w+\s+|\+ |\.(?:tran |model |meas tran |end$))", line):
            raise ValueError(line)
        if line[0] not in ".+":
            if fields[0] in names or len(fields) < 4 or line.count("(") != line.count(")"):
                raise ValueError(line)
            names.add(fields[0])
    if set(re.findall(r"\.meas tran (\w+)", data)) != LIMITS[path.stem].keys():
        raise ValueError("missing probe")
    exe = shutil.which("ngspice_con") or shutil.which("ngspice")
    if not exe:
        return "STATIC_ONLY"
    result = subprocess.run(
        [exe, "-b", str(path)], capture_output=True, text=True, check=True, timeout=120
    )
    check_output(path.stem, result.stdout)
    return "SIL_HARNESS_PASS"


if __name__ == "__main__":
    for deck in LIMITS:
        print(deck, validate(ROOT / (deck + ".cir")))
