import os
import subprocess

import pytest

from validation.hil.hil_replay_harness import bridge
from validation.virtual_lab.zephyr_runner import validate


def test_firmware_host_control() -> None:
    path = bridge().with_name("native_cycle_host" + (".exe" if os.name == "nt" else ""))
    trace = subprocess.check_output([str(path)], text=True)
    assert validate(trace) == dict(
        gate_us=5000, modeled_extinction_us=8000, bytes=64, foveal_pixels=0
    )
    for old in ("8000", "415", "423", "430", "LATCH_HELD", "64", "foveal_pixels=0"):
        with pytest.raises(ValueError):
            validate(trace.replace(old, "bad"))
