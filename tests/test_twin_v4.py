import math
import os
import shutil
from pathlib import Path

import numpy as np
import pytest

from pod.bench.edge import YOLO, Tensor, detect
from pod.bench.streams import Fix, Landmark, Navigation
from pod.fusion_kalman import warning_policy
from pod.incident_context import incident_context, validate_context
from pod.time_sync import imu_rtc_interval_us
from sim.physics.geometry_ssd import hydroplaning_reference_kmh, wet_lead_s
from validation.hil.hil_replay_harness import bridge
from validation.twin_v4 import PLANT, alignment, plant, stream, stroke_radius, targets
from virtual_gates.gate1v_optics_heat import disk_leak, retinal_acr, visual_permitted
from virtual_gates.gate3v_human_factors import glance_screen


def test_reference_speed_and_wet_margin() -> None:
    limit = hydroplaning_reference_kmh(32)
    assert limit == pytest.approx(94.22, abs=0.02)
    assert not wet_lead_s(0.8 * limit, True, 32)
    assert not wet_lead_s(95, False, 32)
    assert wet_lead_s(80, True, 32) == wet_lead_s(95, True, 32) == 0.8
    assert wet_lead_s(95, True, None) == 1
    wet = warning_policy(95, 0.35, rain_or_film=True, pressure_psi=32)
    assert wet.advisory and wet.ssd_m > 150
    assert wet.horizon_s == pytest.approx(warning_policy(95, 0.35).horizon_s + 0.8)
    for p in (0, -10, math.nan, math.inf):
        with pytest.raises(ValueError):
            hydroplaning_reference_kmh(p)


def test_optical_boundaries() -> None:
    assert disk_leak(3.8, 0) == 1 and disk_leak(3.8, 1.9) == 0
    assert disk_leak(3.8, 0.95) == 0.75
    assert retinal_acr(4, 10, 1, reference_nits=10) == 1
    assert retinal_acr(2.5, 10, 1, reference_nits=10) == pytest.approx(2.56)
    for mode in ("night", "twilight"):
        assert not visual_permitted(display="Z100-515", light=mode, vlt=1, yellow_tint=False)
        assert not visual_permitted(display="gen2-sil", light=mode, vlt=1, yellow_tint=True)
    assert not visual_permitted(display="gen2-sil", light="day", vlt=0.849, yellow_tint=False)
    assert visual_permitted(display="gen2-sil", light="day", vlt=0.85, yellow_tint=False)
    assert glance_screen((0.4, 1.49))
    for glances in ((), (1.0,), (0.2, 1.5), (0.1, 0.1, 2.0), (math.nan,)):
        assert not glance_screen(glances)


def test_imu_external_rtc_scale() -> None:
    assert imu_rtc_interval_us(32768) == 1e6
    assert imu_rtc_interval_us(160, clkin_hz=32000) == 5000
    for freq in (30999, 50001, math.nan):
        with pytest.raises(ValueError):
            imu_rtc_interval_us(1, clkin_hz=freq)


def test_blackspot_projection() -> None:
    nav = Navigation((Landmark(17, 78, "nh_blackspot"),))
    assert not nav.lookup(17.01, 78)
    fix = Fix(1200, True, 10, nav.lookup(17, 78))
    with pytest.raises(PermissionError):
        incident_context(fix, "clear", permitted=False)
    data = incident_context(fix, "rain", permitted=True)
    assert data == {"schema": "rv.road_context.v1", "weather": "rain", "near_nh_blackspot": True}
    assert incident_context(Fix(0, False, None), "fog", permitted=True)["near_nh_blackspot"] is None
    for extra in (
        {"latitude": 17},
        {"plate": "X"},
        {"weather": "anything"},
        {"near_nh_blackspot": 1},
    ):
        with pytest.raises(ValueError):
            validate_context({**data, **extra})


def test_twelve_scenario_export_and_firmware(tmp_path: Path) -> None:
    rows = plant()
    assert len(rows) == 12 and rows[10]["rf_allowed"] is False
    assert targets(rows[10], 0) == ()
    assert not targets(rows[4], 0)[0].in_ego_path
    assert targets(rows[4], 20)[0].in_ego_path
    assert alignment() == 11
    assert stroke_radius([-6, 0, 6, 0]) == 0
    assert stroke_radius([6, 0, 6, 0]) == 6
    shutil.copyfile(PLANT / "results.json", tmp_path / "results.json")
    (tmp_path / "scenarios.csv").write_text((PLANT / "scenarios.csv").read_text() + "\n")
    with pytest.raises(ValueError, match="regenerate"):
        plant(tmp_path)


def test_sil_replay_against_host() -> None:
    try:
        host = bridge()
    except FileNotFoundError:
        if os.getenv("CI") or os.getenv("ROADVISION_C_TEST_EXE"):
            raise
        pytest.skip("build the CMake hil_bridge target")
    for row in plant():
        case = stream(row, [str(host), "--hud-ready"], native=False, paced=False)
        assert all(case["checks"].values()), case["id"]
        assert len(case["packets"]) == 25
        assert case["process_startup_ms"] > 0
        assert case["radar_ticks"] == 40
        assert case["negative_fcws"] in (0, None)
        if case["id"] == 10:
            packets = case["packets"]
            assert [p["seq"] for p in packets] == list(range(1, 26))
            assert [p["seq"] for p in packets if p["link"] == "ble"] == list(range(7, 21))
            assert all(p["model_us"] == 9000 for p in packets[6:20])


def test_bench_restores_collection_on_failure() -> None:
    import gc

    from pod.bench.scheduling import bench_writer

    initial = gc.isenabled()
    with pytest.raises(RuntimeError, match="interrupted"):
        with bench_writer():
            assert not gc.isenabled()
            with bench_writer():
                assert not gc.isenabled()
            assert not gc.isenabled()
            raise RuntimeError("interrupted")
    assert gc.isenabled() is initial


def test_worker_tensor_preserves_values_and_wipes_on_failure() -> None:
    image = np.zeros((640, 640, 3), dtype=np.uint8)
    image[1, 2] = [128, 64, 255]
    scratch = np.empty((1, 3, 640, 640), dtype=np.float32)

    def engine(x: Tensor) -> list[Tensor]:
        assert x is scratch
        np.testing.assert_array_equal(x[0, :, 1, 2], image[1, 2].astype(np.float32) / 255)
        raise TimeoutError("engine stalled")

    with pytest.raises(TimeoutError, match="engine stalled"):
        detect(image, YOLO, engine, scratch=scratch)
    assert not np.any(scratch)
    assert image[1, 2, 2] == 255
    with pytest.raises(ValueError, match="dedicated"):
        detect(image, YOLO, engine, scratch=scratch.view())
