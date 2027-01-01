"""AWR2944 TDM real ADC candidate screen. Never issue sensorStart."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

from ml.training.synthetic import ROOT
from pod.fusion_kalman import warning_policy

DIR = ROOT / "config/radar_profiles"
# ramp us, slope MHz/us, real samples, ksps, Tx, loops, range CFAR dB, Doppler CFAR dB
SETTINGS = {
    "highway_long_range_150m": (24, 11, 512, 30000, 1, 128, 12, 10),
    "monsoon_wet_clutter": (24, 11, 512, 30000, 1, 128, 16, 14),
    "urban_dense_2w": (19, 44, 256, 24000, 3, 128, 12, 10),
}


def template(name: str) -> list[str]:
    ramp, slope, n, rate, tx, loops, cfar, velocity = SETTINGS[name]
    return [
        "sensorStop",
        "flushCfg",
        "dfeDataOutputMode 1",
        f"channelCfg 15 {(1 << tx) - 1} 0",
        "adcCfg 2 0",
        "adcbufCfg -1 1 0 1 1",
        f"profileCfg 0 77.1 6 4 {ramp} 0 0 {slope} 0 {n} {rate} 0 0 30",
        *(f"chirpCfg {i} {i} 0 0 0 0 0 {1 << i}" for i in range(tx)),
        f"frameCfg 0 {tx - 1} {loops} 0 25 1 0",
        "guiMonitor -1 1 0 0 0 0 0",
        f"cfarCfg -1 0 2 8 4 3 0 {cfar} 1",
        f"cfarCfg -1 1 0 4 2 3 1 {velocity} 1",
        f"clutterRemoval -1 {int(name.startswith('monsoon'))}",
    ]


def validate(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    rows = [" ".join(line.partition("%")[0].split()) for line in raw.decode("ascii").splitlines()]
    rows = [r for r in rows if r]
    if path.suffix != ".cfg" or path.stem not in SETTINGS or rows != template(path.stem):
        raise ValueError("unsupported or changed TDM command, parameter, ordering or RF start")
    profile = [float(x) for x in rows[6].split()[1:]]
    _, start, idle, delay, ramp, _, _, slope, _, n, rate, *_ = profile
    _, last, loops, _, period, _, _ = map(
        float, next(r for r in rows if r.startswith("frameCfg ")).split()[1:]
    )
    tx = last + 1
    bandwidth = ramp * slope / 1000
    time_us = n * 1000 / rate
    interval = (idle + ramp) * 1e-6 * tx
    duty = interval * loops * 1000 / period
    c = 299792458
    wavelength = c / ((start + bandwidth) * 1e9)
    vmax = wavelength / (4 * interval)
    # TI AWR294x real-only 15 MHz IF. Reserve 10% transition band plus Doppler.
    usable = 0.90 * min(rate * 500, 15e6)
    range_m = (usable - 2 * vmax / wavelength) * c / (2 * slope * 1e12)
    long_range = tx == 1
    need = warning_policy(80, 0.35)
    if not (
        77 <= start < start + bandwidth <= 81
        and 0 < bandwidth <= 4
        and 0 < rate <= 37500
        and delay + time_us + 1 <= ramp
        and 0 < duty <= 0.50
        and period == 25
        and 0 < loops <= 255
        and 4 * n * 2 * loops * tx <= 2**21
        and range_m >= (150 if long_range else 35)
        and vmax >= (80 / 3.6 if long_range else 40 / 3.6)
        and need.ssd_m + 15 + 0.050 * 80 / 3.6 <= 150
        and math.isclose(need.horizon_s, 7.032, abs_tol=0.001)
    ):
        raise ValueError("ADC, IF, memory, ambiguity or warning budget")
    return dict(
        name=path.stem,
        sha256=hashlib.sha256(raw).hexdigest(),
        hz=1000 / period,
        duty=duty,
        bandwidth_ghz=bandwidth,
        range_if_m=range_m,
        range_bin_m=c / (2 * slope * 1e6 * time_us),
        vmax_mps=vmax,
        velocity_bin_mps=2 * vmax / loops,
        virtual_channels=int(tx * 4),
        wet_veto_db=2.0,
        physical="PHYSICAL_GATE_OPEN",
    )


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile", type=Path)
    p.add_argument("--cli")
    p.add_argument("--reviewed-sha256")
    a = p.parse_args()
    if a.cli and not a.profile:
        p.error("select one independently reviewed profile")
    for file in [a.profile] if a.profile else [DIR / f"{n}.cfg" for n in SETTINGS]:
        result = validate(file)
        print(json.dumps(result))
        if a.cli:
            if result["sha256"] != a.reviewed_sha256:
                p.error("profile review mismatch")
            from pod.bench.platform_io import linux_driver
            from pod.bench.radar import write_commands

            with linux_driver("serial").Serial(
                a.cli, 115200, timeout=0.2, write_timeout=0.5, exclusive=True
            ) as port:
                port.reset_input_buffer()
                write_commands(port, template(file.stem))


if __name__ == "__main__":
    main()
