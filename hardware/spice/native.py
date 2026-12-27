"""Run all decks in batch mode. Waveforms are solver evidence, never hardware data."""

import json
import re
import shutil
import subprocess
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hardware.spice.transient_reference import screen
from hardware.spice.validate import LIMITS, ROOT, check_output

OUT = ROOT / "outputs"
PROBES = [
    ("d2_blanking", "v(beat) v(wd) v(enable) i(vledsense)"),
    ("iso7637_clamp", "v(bat) v(bus) i(vtvs) v(v5) v(v3)"),
    ("tmp112_ladder", "v(hot) v(dim) v(sound) v(power) v(brightness) v(ble) v(audio_w)"),
]
Array = NDArray[np.float64]


def edges(x: Array, level: float, rising: bool = True) -> NDArray[np.signedinteger[Any]]:
    return np.flatnonzero(np.diff((x >= level).astype(int)) == (1 if rising else -1)) + 1


def crossing(t: Array, x: Array, level: float) -> float:
    i = edges(x, level, False)
    if len(i) != 1:
        raise ValueError("missing or repeated falling crossing")
    k = int(i[0])
    return float(t[k - 1] + (level - x[k - 1]) * (t[k] - t[k - 1]) / (x[k] - x[k - 1]))


def ladder(a: Array) -> dict[str, Any]:
    _, hot, dim, sound, power, brightness, ble, audio = a
    trips = []
    releases = []
    for signal, limit in [(dim, 41.5), (sound, 42.3)]:
        up = hot[edges(signal, 0.5)]
        down = hot[edges(signal, 0.5, False)]
        # Right-hand probe exercises the hysteresis before the left-hand ramp.
        if (
            len(up) != len(down)
            or len(up) != (3 if limit == 41.5 else 2)
            or not np.allclose(up, limit, atol=0.002)
            or not np.allclose(down, limit - 0.2, atol=0.002)
        ):
            raise ValueError(f"thermal chatter or threshold drift {limit} {up} {down}")
        trips.append(float(up[-1]))
        releases.append(float(down[-1]))
    shutdown = edges(power, 1.65, False)
    if (
        len(shutdown) != 1
        or np.any(power[shutdown[0] :] > 1.65)
        or abs(hot[shutdown[0]] - 43) > 0.002
    ):
        raise ValueError("shutdown did not latch")
    trips.append(float(hot[shutdown[0]]))
    active = power > 1.65
    if not (
        np.allclose(ble, (dim > 0.5) & active)
        and np.allclose(brightness, active * (sound < 0.5) * np.where(dim > 0.5, 0.5, 1.0))
        and np.allclose(audio, 0.18 * active * (sound > 0.5))
        and 0 < audio.max() < 0.2
    ):
        raise ValueError("unsafe thermal output")
    return dict(
        trips_c=trips,
        releases_c=releases,
        latched=True,
        extra_transitions=0,
        peak_audio_W=float(audio.max()),
    )


def evaluate(waves: list[Array]) -> dict[str, Any]:
    t, beat, wd, en, current = waves[0]
    nominal = float(np.median(current[(t > 0.004) & (t < 0.0049)]))
    fault = crossing(t, beat, 1.65)
    blank = 1000 * (crossing(t, current, nominal * 0.01) - fault)
    delay = 1000 * (crossing(t, -en, -1.65) - crossing(t, wd, 1.65))
    if not (nominal > 0 and 0 < blank < 15 and 0 < delay < 2):
        raise ValueError("D2 timing")
    t, bat, bus, tvs, v5, v3 = waves[1]
    peak = float(bus.max())
    watts = float((tvs * bus).max())
    if not (
        32 < peak <= 40
        and watts > 0
        and abs(bat.min() + 138) < 1e-4
        and abs(bat.max() - 174) < 1e-4
    ):
        raise ValueError("power envelope or missing pulses")
    return dict(
        t_blank_ms=blank,
        nominal_A=nominal,
        electrical_ms=delay,
        delta_run7_ms=blank - 6.548,
        delta_firmware_ms=blank - 8,
        V_clamp_peak_V=peak,
        P_tvs_peak_W=watts,
        **ladder(waves[2]),
    )


def plot(name: str, data: Array, groups: list[tuple[str, dict[str, Array]]]) -> None:
    plt = import_module("matplotlib.pyplot")
    fig, axs = plt.subplots(len(groups), 1, figsize=(12, 7), sharex=True, layout="constrained")
    for ax, (unit, lines) in zip(axs, groups, strict=True):
        for label, y in lines.items():
            ax.plot(data[0] * 1000, y, label=label, linewidth=1.6)
        ax.grid(alpha=0.22)
        ax.set_ylabel(unit)
        ax.legend(loc="upper right", ncols=3)
    axs[-1].set_xlabel("Simulation time (ms)")
    fig.suptitle("RoadVision   /   " + name.replace("_", " ") + "    ·    ngspice model")
    fig.savefig(OUT / (name + ".png"), dpi=200)
    plt.close(fig)


def main() -> None:
    exe = shutil.which("ngspice_con") or shutil.which("ngspice")
    if not exe:
        raise RuntimeError("ngspice CLI missing")
    version = re.search(r"ngspice-\S+", subprocess.check_output([exe, "-v"], text=True))
    if not version:
        raise ValueError("unknown ngspice version")
    OUT.mkdir(exist_ok=True)
    waves = []
    metrics = {}
    for deck, (name, probes) in zip(LIMITS, PROBES, strict=True):
        with TemporaryDirectory() as tmp:
            text = (ROOT / (deck + ".cir")).read_text("ascii")
            control = f".control\nset wr_singlescale\nset numdgt=15\nrun\nwrdata wave.dat {probes}\n.endc\n.end"
            path = Path(tmp) / "sample.cir"
            path.write_text(text.replace(".end", control), "ascii")
            run = subprocess.run(
                [exe, "-b", path.name], cwd=tmp, capture_output=True, text=True, timeout=120
            )
            lines = (run.stdout + run.stderr).splitlines()
            log = "\n".join(line.rstrip() for line in lines).rstrip() + "\n"
            (OUT / (name + ".log")).write_text(log, "utf8", newline="\n")
            run.check_returncode()
            metrics[deck] = check_output(deck, run.stdout)
            a = np.loadtxt(Path(tmp) / "wave.dat").T
            if not np.isfinite(a).all() or np.any(np.diff(a[0]) <= 0):
                raise ValueError("invalid waveform")
            waves.append(a)
            np.savetxt(
                OUT / (name + ".csv.gz"),
                a.T,
                delimiter=",",
                header="s," + probes.replace(" ", ","),
                comments="",
                fmt="%.12g",
            )
    native = evaluate(waves)
    d, p, h = waves
    plot(
        PROBES[0][0],
        d,
        [
            ("V", {"Progress": d[1], "Watchdog": d[2], "Disable": d[3]}),
            ("mA", {"MicroLED model": d[4] * 1000}),
        ],
    )
    plot(
        PROBES[1][0],
        p,
        [
            ("V", {"Battery": p[1], "Buck input": p[2]}),
            ("W", {"TVS dissipation": p[2] * p[3]}),
            ("V", {"5 V": p[4], "3.3 V": p[5]}),
        ],
    )
    plot(
        PROBES[2][0],
        h,
        [
            ("°C", {"Hotter sensor": h[1]}),
            ("Fraction", {"Display": h[5], "BLE only": h[6], "Power": h[4] / 3.3}),
            ("W", {"Audio": h[7]}),
        ],
    )
    result = dict(
        status="NATIVE_SOLVER_PASS",
        version=version.group(),
        binary=exe,
        scope="Modeled LED tail, sources, TVS and audio load. PHYSICAL_GATE_OPEN",
        native=native,
        analytical=screen(),
        measures=metrics,
        outputs=[name + suffix for name, _ in PROBES for suffix in [".csv.gz", ".png", ".log"]],
    )
    (OUT / "ngspice_correlation_report.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", "utf8", newline="\n"
    )
    print(native)


if __name__ == "__main__":
    main()
