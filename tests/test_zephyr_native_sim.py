import json
import os
import subprocess

import pytest

from validation.hil.hil_replay_harness import bridge
from validation.virtual_lab.zephyr_runner import OUTPUT, validate, wet_checks


def test_firmware_host_control() -> None:
    path = bridge().with_name("native_cycle_host" + (".exe" if os.name == "nt" else ""))
    trace = subprocess.check_output([str(path)], text=True)
    assert validate(trace) == dict(
        gate_us=5000, modeled_extinction_us=8000, bytes=64, foveal_pixels=0
    )
    for old in ("8000", "415", "423", "430", "LATCH_HELD", "64", "foveal_pixels=0"):
        with pytest.raises(ValueError):
            validate(trace.replace(old, "bad"))


def test_native_wet_reference_and_priorities() -> None:
    report = json.loads(OUTPUT.read_text("utf8"))
    assert report["status"] == "NATIVE_SOLVER_PASS" and report["physical"] == "PHYSICAL_GATE_OPEN"
    trace = report["stdout"]
    assert "Zephyr OS build 4.5.1" in trace
    assert validate(trace) == report["checks"]
    assert wet_checks(trace) == report["wet_telemetry"]
    for token in (
        "WET_ONSET",
        "BELOW_ONSET",
        "WET_BLIND",
        "DRY_RECOVERY",
        "WET_BLE",
        "WET_LATCH",
        "RADAR_REFERENCE_INVALID",
        "RADAR_WET_DEGRADED",
    ):
        with pytest.raises(ValueError):
            validate(trace.replace(token, "bad"))
