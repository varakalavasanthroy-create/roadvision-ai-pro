import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

from mechanical.ansys.rf_hfss_openems.harden import corners
from pod.perception.optical_health import OpticalMonitor
from protocol.hazard_packet import HazardPacket, Kind, State, Threat
from validation.bench_stage1_5.inspect_log import read_log
from validation.hil.hil_replay_harness import bridge


def test_entropy_snr_and_expiry() -> None:
    # Image degradation cannot by itself establish radar attenuation.
    monitor = OpticalMonitor()
    chart = np.arange(256, dtype=np.uint8).reshape(16, 16)
    reference = monitor.update(chart).entropy
    optical_entropy = monitor.update(chart // 16).entropy
    assert optical_entropy < 0.6 * reference
    bad = int(optical_entropy < 0.6 * reference)

    def line(now: int, seq: int, vision: int, snr: int, auth: int = 42) -> str:
        wire = HazardPacket(
            seq,
            now,
            State.NOMINAL_FUSION,
            threats=(Threat(Kind.LANE, 98, 800, 300, 1500, 2000),),
            session_id=42,
            observed_us=now,
        ).encode()
        return f"{now} {auth} 3 {vision} 1 1 0 60 38 38 100 {wire.hex()} 20 {snr}\n"

    def replay(frames: str) -> list[list[str]]:
        result = subprocess.run(
            [bridge(), "--snr"], input=frames, capture_output=True, text=True, check=True
        )
        return [r.split() for r in result.stdout.splitlines()]

    dry, blind = replay(line(100000, 1, bad, 20) + line(125000, 2, bad, 18))
    assert dry[0] == "1" and dry[-1] == "0"
    assert blind[-1] == "RADAR_WET_DEGRADED" and blind[0] == "3" and blind[5] == "0"
    # With vision intact a lane glyph remains eligible until >150 ms packet age.
    wet, edge, expired = replay(
        line(100000, 1, 0, 18) + line(250000, 2, 0, 18, 0) + line(250001, 3, 0, 18, 0)
    )
    assert wet[-1] == "RADAR_WET_DEGRADED" and wet[5] == edge[5] == "1"
    assert expired[0] == "3" and expired[5] == "0" and expired[1] == "0"


@pytest.mark.parametrize("r", [2, 4])
def test_dry(r: int) -> None:
    reflection, loss = corners(36, 14, r)
    assert reflection <= -10 and loss <= 1.5


def test_bench(tmp_path: Path) -> None:
    csv = tmp_path / "wet.csv"
    header = Path("validation/bench_stage1_5/wet.csv").read_text()
    csv.write_text(header + "x,uri,spec,150,15,1,200,25,21,18,4\n")
    assert read_log(csv, "wet")[0]["screen"] == "PASS"
    csv.write_text(csv.read_text().replace(",25,", ",26,"))
    assert read_log(csv, "wet")[0]["screen"] == "FAIL"
    csv.write_text(csv.read_text().replace(",26,", ",nan,"))
    with pytest.raises(ValueError):
        read_log(csv, "wet")
    path = tmp_path / "glare.json"
    rows = [
        dict(
            run="x",
            trace="uri",
            criteria_ref="spec",
            angle_deg=a,
            intensity_cd=40000,
            haze_pct=3,
            vlt_pct=85,
            straylight_cd_m2=1,
            straylight_limit_cd_m2=2,
            rainbow_visible=0,
        )
        for a in range(2, 11, 2)
    ]
    path.write_text(json.dumps(rows))
    assert all(r["screen"] == "PASS" for r in read_log(path, "glare"))
    rows[0]["rainbow_visible"] = 1
    path.write_text(json.dumps(rows))
    assert read_log(path, "glare")[0]["screen"] == "FAIL"
    path.write_text(json.dumps(rows[:2]))
    with pytest.raises(ValueError):
        read_log(path, "glare")
