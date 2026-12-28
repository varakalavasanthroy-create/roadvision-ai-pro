"""Run native_sim in a configured Linux/WSL shell, or record the separate host control."""

import argparse
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "glasses/firmware_zephyr"
OUTPUT = APP / "outputs/zephyr_native_sim_report.json"


def wet_checks(trace: str) -> dict[str, str]:
    """Reject missing, reordered or unsafe wet transitions in the native transcript."""
    wet = "RADAR_WET_DEGRADED"
    expected = [
        ("BELOW_ONSET", "NONE", 0, 1, 0, 0),
        ("WET_ONSET", wet, 2, 0, 0, 0),
        ("WET_BLIND", wet, 3, 0, 0, 0),
        ("INVALID_SNR", "RADAR_REFERENCE_INVALID", 2, 0, 0, 0),
        ("DRY_RECOVERY", "NONE", 0, 1, 0, 0),
        ("WET_BLE", wet, 2, 0, 1, 0),
        ("WET_LATCH", wet, 3, 0, 1, 1),
    ]
    rows = [line.strip() for line in trace.splitlines() if line.startswith("RV10 ")]
    if rows != [
        f"RV10 {name} flag={flag} state={state} light={light} ble={ble} shutdown={off}"
        for name, flag, state, light, ble, off in expected
    ]:
        raise ValueError("incomplete or unsafe wet telemetry")
    return {name: flag for name, flag, *_ in expected}


def validate(trace: str) -> dict[str, int]:
    wet_checks(trace)
    labels = [
        "NOMINAL_FUSION",
        "DEGRADED_RADAR_ONLY",
        "RADAR_BLOCKED",
        "THERMAL_BLE_FALLBACK",
        "AUDIO_ONLY",
        "HARD_SHUTDOWN",
        "LATCH_HELD",
    ]
    pattern = r"RV9 (\w+) temp_deciC=(\d+) state=(\d) light=(\d) ble=(\d)"
    rows = re.findall(pattern, trace)
    if [r[0] for r in rows] != labels or [tuple(map(int, r[1:])) for r in rows] != [
        (380, 0, 1, 0),
        (380, 1, 1, 0),
        (380, 2, 0, 0),
        (415, 0, 1, 1),
        (423, 0, 0, 1),
        (430, 3, 0, 1),
        (380, 3, 0, 1),
    ]:
        raise ValueError("incomplete or unsafe supervisor transitions")
    m = re.search(r"RV9 FAULT_BLANKED watchdog_us=(\d+) modeled_cutoff_us=(\d+)", trace)
    if (
        not m
        or not 0 < int(m[1]) < int(m[2]) <= 8000
        or "RV9 PASS bytes=64 foveal_pixels=0" not in trace
    ):
        raise ValueError("invalid timeout or packet evidence")
    return dict(gate_us=int(m[1]), modeled_extinction_us=int(m[2]), bytes=64, foveal_pixels=0)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", type=Path, help="record host control when Zephyr is unavailable")
    parser.add_argument(
        "--board",
        choices=["native_sim/native/64", "native_sim", "native_posix"],
        default="native_sim/native/64",
    )
    args = parser.parse_args()
    build = ROOT / "build/run9a/zephyr"
    report: dict[str, Any] = {
        "status": "BLOCKED",
        "board": args.board,
        "physical": "PHYSICAL_GATE_OPEN",
        "protocol": "ICD-07 v2",
    }
    OUTPUT.parent.mkdir(exist_ok=True)
    try:
        if args.host:
            binary = args.host.resolve()
            report["blocker"] = "Host control only. Zephyr native_sim ELF not executed."
        else:
            if not shutil.which("west") or os.name == "nt":
                raise RuntimeError("Run in a configured Linux or WSL Zephyr environment")
            report["west"] = subprocess.check_output(["west", "--version"], text=True).strip()
            subprocess.run(
                ["west", "build", "-b", args.board, "-d", str(build), str(APP)], check=True
            )
            binary = build / "zephyr/zephyr.exe"
            if not binary.read_bytes().startswith(b"\x7fELF"):
                raise ValueError("expected native ELF")
        result = subprocess.run([str(binary)], capture_output=True, text=True, timeout=45)
        report.update(
            binary=str(binary),
            stdout=result.stdout,
            stderr=result.stderr,
            exit_code=result.returncode,
        )
        result.check_returncode()
        report["checks"] = validate(result.stdout)
        report["wet_telemetry"] = wet_checks(result.stdout)
        if args.host:
            report["host_control"] = "SIL_HARNESS_PASS"
        else:
            if "Zephyr" not in result.stdout:
                raise ValueError("missing Zephyr boot banner")
            report["status"] = "NATIVE_SOLVER_PASS"
    finally:
        OUTPUT.write_text(json.dumps(report, indent=2) + "\n", "utf8", newline="\n")
    print(report["status"], report.get("checks"))


if __name__ == "__main__":
    main()
