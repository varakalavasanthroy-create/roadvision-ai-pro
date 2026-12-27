import json

import numpy as np
import pytest

from hardware.spice.native import OUT, PROBES, crossing, evaluate, ladder


def test_interpolated_falling_threshold() -> None:
    t = np.array([0.0, 1.0, 2.0, 3.0])
    assert crossing(t, np.array([2.0, 2.0, 0.0, 0.0]), 0.5) == 1.75
    with pytest.raises(ValueError):
        crossing(t, np.array([2.0, 0.0, 2.0, 0.0]), 0.5)


def test_native_samples_and_correlation() -> None:
    waves = [np.loadtxt(OUT / (n + ".csv.gz"), delimiter=",", skiprows=1).T for n, _ in PROBES]
    actual = evaluate(waves)
    report = json.loads((OUT / "ngspice_correlation_report.json").read_text())
    assert report["status"] == "NATIVE_SOLVER_PASS"
    assert actual["t_blank_ms"] == pytest.approx(report["native"]["t_blank_ms"])
    assert abs(actual["delta_run7_ms"]) < 0.1 and actual["delta_firmware_ms"] < 0
    assert actual["V_clamp_peak_V"] <= 40 and actual["P_tvs_peak_W"] > 0
    assert actual["trips_c"] == pytest.approx([41.5, 42.3, 43], abs=0.002)
    assert actual["releases_c"] == pytest.approx([41.3, 42.1], abs=0.002)
    for name in report["outputs"]:
        assert (OUT / name).stat().st_size > 0
    waves[2][4, -1] = 3.3
    with pytest.raises(ValueError):
        ladder(waves[2])


def test_waveform_guard_rejects_chatter() -> None:
    a = np.loadtxt(OUT / "tmp112_ladder.csv.gz", delimiter=",", skiprows=1).T
    a[2, 20] = 1
    with pytest.raises(ValueError, match="chatter"):
        ladder(a)
