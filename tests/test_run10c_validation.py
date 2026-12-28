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
    obscured = monitor.update(chart // 16, reference_entropy=reference)
    assert "optical_entropy" in obscured.reasons
    bad = int(obscured.degraded)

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


def test_entropy_threshold_and_invalid_reference() -> None:
    # Uniform 8-bin pattern has three bits of entropy, exactly 60% of five.
    image = np.tile(np.arange(8, dtype=np.uint8) * 30, (16, 2))
    assert not OpticalMonitor().update(image, reference_entropy=5).degraded
    assert OpticalMonitor().update(image, reference_entropy=5.01).degraded
    assert OpticalMonitor().update(image, reference_entropy=float("nan")).degraded


def test_native_stop_requires_terminal_evidence() -> None:
    from mechanical.ansys.rf_hfss_openems.harden import terminal

    log = "Timestep: 18000 || Energy: ~2e-25 (-105.40dB)\nTime for 18000 iterations"
    assert terminal(log) == (18000, -105.4)
    for bad in (
        "",
        log.replace("105.40", "99.90"),
        log.replace("18000", "400000"),
        log.replace("for 18000", "for 24000"),
        log + " before the end-criteria",
    ):
        with pytest.raises(ValueError):
            terminal(bad)


def test_glare_cannot_pool_devices(tmp_path: Path) -> None:
    path = tmp_path / "glare.csv"
    path.write_text(
        Path("validation/bench_stage1_5/glare.csv").read_text()
        + "".join(f"{angle},trace,ref,40000,{angle},1,90,1,3,0\n" for angle in range(2, 11, 2))
    )
    with pytest.raises(ValueError, match="incomplete"):
        read_log(path, "glare")


def test_hailo_approval_binds_inputs(tmp_path: Path) -> None:
    # Run the optional harness in isolation without installing the model stack.
    import runpy
    from hashlib import sha256

    approved = runpy.run_path("tools/run10c/hailo8l.py")["approved"]
    recipe = tmp_path / "recipe.yaml"
    image = tmp_path / "frame.png"
    recipe.write_bytes(b"fixture")
    image.write_bytes(b"one")
    digest = "1" * 64
    record = dict(
        sha256=digest,
        rights_record="test-only",
        calibration_source="CARLA-synthetic",
        dataset_lineage=["CARLA-synthetic"],
        recipe_sha256=sha256(b"fixture").hexdigest(),
        calibration_sha256={"frame.png": sha256(b"one").hexdigest()},
    )
    assert approved(record, digest, recipe, [image])
    for field in record:
        assert not approved(
            {k: v for k, v in record.items() if k != field}, digest, recipe, [image]
        )
    assert not approved(dict(record, dataset_lineage=["unknown"]), digest, recipe, [image])
    image.write_bytes(b"two")
    assert not approved(record, digest, recipe, [image])


def test_converged_native_record() -> None:
    from mechanical.ansys.rf_hfss_openems.harden import DESIGNS, MAX_STEPS, TRIALS, offsets

    rows = [
        json.loads(line) for line in Path("docs/RADOME_CONVERGED.jsonl").read_text().splitlines()
    ]
    expected = {
        (
            name,
            r / 40,
            (DESIGNS[name][0] + r * a) / 40,
            (DESIGNS[name][1] + r * b) / 40,
            (76 + r * c) / 40,
        )
        for name, r in TRIALS
        for a, b, c in offsets(name)
    }
    actual = {
        (d["design"], d["tolerance_mm"], d["wall_mm"], d["liner_mm"], d["gap_mm"]) for d in rows
    }
    assert actual == expected and len(rows) == len(expected) == 35
    for row in rows:
        for grid in (row, row["coarse"]):
            for label in ("ref", "dry", "wet"):
                assert grid[label]["energy_db"] <= -100
                assert 0 < grid[label]["steps"] < MAX_STEPS
        assert row["dry"]["s11_db"] <= -10 and 0 <= row["dry"]["two_way_db"] <= 1.5
        for label in ("dry", "wet"):
            assert 0 <= row[label]["mesh_delta_db"] <= 0.25
            assert 0 <= row[label]["max_delta_db"] <= 0.25
    for name, tol in (("wet50", 0.05), ("wet100", 0.1)):

        def worst(which: str, tolerance: float) -> float:
            return max(
                float(row["wet"]["two_way_db"])
                for row in rows
                if row["design"] == which and row["tolerance_mm"] == tolerance
            )

        assert worst("dry", tol) > worst(name, tol) > 20
