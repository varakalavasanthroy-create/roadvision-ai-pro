"""Offline Run 8 source and boundary checks. No physical measurement credit."""

import csv
import json
from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest
import yaml

from glasses.hud_desktop_sim import optical_screen, urgent_accent
from mechanical.ansys.thermal_cfd.prepost import prepare as thermal
from pod.dual_imu_decoupler import DualImu, imu_covariances
from pod.fusion_kalman import warning_policy
from pod.radar_fmcw import ChirpProfile, analytical_rf_screen
from pod.silicon import BASELINES
from protocol.link_transport import RegulatoryComplianceError
from sim.physics.atmosphere import extinction_from_mor, transmittance
from simulation.scenarios.scenario_runner import LIBRARY, braking_friction, hydroplaning_speed_kmh
from simulation.virtual_loop.run_virtual_glasses_e2e import verify_stroke

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "simulation/matlab/outputs"
BOARDS = ROOT / "hardware/kicad"
POD = BOARDS / "pod_awr2944_ro4350b"


def test_awr2944_datasheet_and_matlab_mirror() -> None:
    a = BASELINES["awr2944"]
    assert a["source_id"] == "DS-001" and a["pages"]["transceiver"] == 39
    assert a["freq_ghz"] == [76, 81] and a["india_legal_band_ghz"] == [77, 81]
    assert a["tx_channels"] == a["rx_channels"] == a["bw_ghz"] == 4
    assert a["rails_v"] == [1.2, 1.8, 3.3] and a["rf_rails_v"] == [1.0]
    assert a["package"] == "FCBGA-266 12x12mm 0.65mm pitch"
    result = json.loads((LAB / "summary.json").read_text())["radar"]
    for key, v in (
        ("tx_power_dbm", 13.5),
        ("rx_noise_figure_db", 12),
        ("phase_noise_1mhz_dbc_hz", -95),
    ):
        assert result[key] == a[key] == v
    assert result["if_mhz_at_150m"] <= a["if_max_mhz"] == 15
    assert result["full_sweep_if_mhz_at_70m"] > a["if_max_mhz"]
    for key, value in analytical_rf_screen().items():
        assert result[key] == pytest.approx(value, abs=1e-5)
    assert result["avg_dbm"] <= a["gsr_468e_avg_eirp_dbm"] == 50
    assert result["peak_dbm"] <= a["gsr_468e_peak_eirp_dbm"] == 55
    assert result["worst_unwanted_dbm_per_mhz"] <= a["gsr_468e_oob_dbm_mhz"] == -30
    for avg, peak, oob in [(50.01, 55, -30), (50, 55.01, -30), (50, 55, -29.99)]:
        with pytest.raises(RegulatoryComplianceError):
            ChirpProfile(average_eirp_dbm=avg, peak_eirp_dbm=peak, unwanted_dbm_mhz=oob)


def rows(path: Path, key: str) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf8", newline="") as inp:
        return {r[key]: r for r in csv.DictReader(inp)}


def test_gnss_series_and_clkin() -> None:
    cfg = BASELINES["max_m10s"]
    assert cfg["source_id"] == "DS-003" and cfg["timepulse_pin"] == 4
    assert cfg["timepulse_series_resistor_ohm"] == 1000 and cfg["secure_boot"] is True
    assert [
        cfg[k] for k in ("tracking_power_mw", "cep_m", "tracking_sens_dbm", "cold_start_sens_dbm")
    ] == [25, 1.5, -167, -148]
    parts = rows(POD / "BOM.csv", "reference")
    assert "1 kOhm" in parts["R_PPS_1K"]["component"] and parts["R_PPS_1K"]["qty"] == "1"
    nets = rows(POD / "netlist_constraints.csv", "net")
    assert set(nets["TIMEPULSE_RAW"]["endpoints"].split("|")) == {"R_PPS_1K", "U6"}
    assert set(nets["PPS"]["endpoints"].split("|")) == {"R_PPS_1K", "U4"}
    assert "pin 4" in nets["TIMEPULSE_RAW"]["rule"]
    for rail in (
        "VDD_1V2",
        "VDD_SRAM_1V2",
        "VNWA_1V2",
        "VIOIN_18_1V8",
        "VDDA_18CLK_1V8",
        "VIOIN_3V3",
        "VDDA_10RF1_1V0",
        "VDDA_10RF2_1V0",
    ):
        assert "0.65 mm" in nets[rail]["rule"] and nets[rail]["endpoints"] == "U1|U2"
    for board, imu in ((POD, "U5"), (BOARDS / "glasses_rigid_flex", "U8")):
        clock = rows(board / "netlist_constraints.csv", "net")["IMU_CLKIN_32K"]
        assert "32.768 kHz" in clock["rule"] and imu in clock["endpoints"].split("|")


def test_d6_noise_and_relative_yaw() -> None:
    cfg = BASELINES["icm42688p"]
    assert cfg["odr_hz"] == 200 and cfg["source_id"] == "DS-002"
    assert cfg["spi_max_mhz"] == 24 and cfg["ext_rtc_clk_khz"] == 32.768
    assert cfg["vdd_range_v"] == [1.71, 3.6] and cfg["temp_range_c"] == [-40, 85]
    assert cfg["package"] == "14-Pin LGA 2.5x3mm"
    q, r = imu_covariances()
    np.testing.assert_allclose(q, np.eye(3) * (0.005 * 0.005) ** 2)
    np.testing.assert_allclose(
        np.diag(r), 100 * np.square([0.0028] * 3 + [65 * 9.80665e-6] * 2 + [70 * 9.80665e-6])
    )
    result = json.loads((LAB / "summary.json").read_text())["fusion"]
    np.testing.assert_allclose(result["Qbias"], np.diag(q))
    np.testing.assert_allclose(result["Rimu"], np.diag(r))
    imu = DualImu()
    rng = np.random.default_rng(42688)
    peak = 0.0
    for j in range(-200, 1200):
        t = max(0, j) * 0.005
        yaw = 32 * np.sin(2 * np.pi * t / 3)
        rate = (32 * np.sin(2 * np.pi * (t + 0.005) / 3) - yaw) / 0.005 if j >= 0 else 0
        samples = rng.normal(0, np.sqrt(r[2, 2]), (2, 3))
        samples[:, 2] += [
            0.05 + 10 * np.sin(2 * t),
            -0.025 + 10 * np.sin(2 * t) + rate + 0.005 * t / 12,
        ]
        _, relative = imu.update(samples[0], samples[1], 0.005, verified_stationary=j < 0)
        peak = max(peak, abs(relative - yaw - rate * 0.005))
    assert peak < 0.05 and result["yaw_error_deg"] < 0.05


def test_hfe_flash_and_neutral_optics() -> None:
    optical = BASELINES["optics"]
    pulses = [urgent_accent(i * 1000, 2000) for i in range(1000)]
    assert (
        3
        <= sum(on and not pulses[i - 1] for i, on in enumerate(pulses))
        == optical["flash_hz"]
        == 4
    )
    assert not urgent_accent(0, 2001)
    for side in (-1, 1):
        for dy in (-0.55, 0.55):
            verify_stroke(side * 7.82, dy, side * 8.87, 0.0)
    assert optical["comparison_nm"] == 521
    for pupil in (2.5, 4):
        for nits in (5, 15):
            assert optical_screen(tuple(optical["neutral_transmission"]), 525, pupil, nits) == 0
    with pytest.raises(ValueError):
        optical_screen((0.93, 0.9, 0.85), 525, 3, 11)
    result = json.loads((LAB / "summary.json").read_text())["optics"]
    assert result["yellow_bias"] == result["foveal_pixels"] == 0 and result["flash_hz"] == 4


def test_nasa_project_trigger_and_mor() -> None:
    threshold = hydroplaning_speed_kmh(32)
    assert threshold == pytest.approx(58.55, abs=0.005)
    for bad in (-1, 0, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            hydroplaning_speed_kmh(bad)
    case = {"wet": True, "tire_psi": 32}
    assert braking_friction({}, 80) == 0.70
    assert braking_friction({}, 80, heavy_rain=True) == 0.32
    for speed in (-1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            braking_friction(case, speed)
    assert (
        braking_friction(case, threshold - 0.01) == 0.35
        and braking_friction(case, threshold) == 0.32
    )
    assert warning_policy(80, 0.32).horizon_s > warning_policy(80, 0.35).horizon_s
    assert warning_policy(100, 0.32).advisory
    for row in yaml.safe_load(LIBRARY.read_text("utf8"))["compound"]:
        if row.get("wet"):
            assert row["hydroplaning_risk"] is (row.get("speed", 60) >= threshold)
    assert transmittance(extinction_from_mor(13), 13) == pytest.approx(0.05)


def test_wet_trigger_matlab_policy_parity() -> None:
    fusion = json.loads((LAB / "summary.json").read_text())["fusion"]
    assert fusion["wet_trigger_kmh"] == pytest.approx(hydroplaning_speed_kmh(32))
    assert fusion["wet_speed_kmh"] == [40, 60, 80, 100]
    for speed, distance, inhibited in zip(
        fusion["wet_speed_kmh"], fusion["wet_ssd_m"], fusion["wet_advisory"], strict=True
    ):
        policy = warning_policy(speed, braking_friction({"wet": True}, speed))
        assert distance == pytest.approx(policy.ssd_m)
        assert inhibited is (policy.advisory is not None)


def test_thermal_reference_margin(tmp_path: Path) -> None:
    cases = {row["case"]: row for row in thermal(tmp_path)}
    assert cases["38C_5625"]["reference_margin_c"] == 2
    assert cases["38C_6500"]["screen"] == "DERATE"


def test_evidence_links_and_open_gates() -> None:
    docs = ROOT / "docs"
    index = json.loads((docs / "evidence_register_v2.json").read_text("utf8"))
    coverage = json.loads((ROOT / index["coverage_report"]).read_text("utf8"))
    assert coverage["namespace"] == index["namespace"] == "RUN8_LOCAL"
    sources = {r["id"]: r for r in coverage["documents"]}
    assert len(sources) == 39
    assert coverage["expected"] == coverage["available"] == 36
    assert coverage["missing"] == 0 and coverage["optional_available"] == 3
    assert coverage["total_available"] == len(sources) == len(index["source_locks"])
    assert all(r["status"] == "PRESENT" for r in sources.values())
    assert {sources[k]["path"].split("/")[-1] for k in ("PAPER-007", "PAPER-017", "REG-005")} == {
        "2304.07013v4.pdf",
        "2209.08538v1.pdf",
        "1755600919_Annual-Report-English-with-Cover.pdf",
    }
    for source, digest in index["source_locks"].items():
        assert sources[source]["sha256"] == digest
        pdf = ROOT / sources[source]["path"]
        if pdf.exists():
            assert sha256(pdf.read_bytes()).hexdigest() == digest
    assert set(index["reviewed_pages"]) <= set(index["source_locks"])
    rtm = rows(docs / "RTM_V2.csv", "req_id")
    assert len({entry["id"] for entry in index["entries"]}) == 10
    for entry in index["entries"]:
        assert set(entry["sources"]) <= sources.keys()
        if entry["evidence_type"] == "DATASHEET_CALIBRATED":
            assert set(entry["sources"]) <= index["reviewed_pages"].keys()
        for req in entry["requirements"]:
            assert f"[{entry['id']}](evidence_register_v2.json)" in rtm[req]["verification_method"]
            assert entry["evidence_type"] in rtm[req]["evidence_type"]
            assert "OPEN_PHYSICAL_GATE" in rtm[req]["status"]
        for path in entry["artifacts"]:
            assert (ROOT / path).is_file()
        for ref in entry["tests"]:
            path, case = ref.split("::")
            assert f" {case}(" in (ROOT / path).read_text("utf8")
    regulation = (docs / "REGULATORY_INDIA.md").read_text("utf8")
    fields = [line.split()[3] for line in regulation.splitlines() if line.startswith("- [ ] ")]
    assert fields == [f"{n:02}" for n in range(1, 31)]
    for token in ("Reg/2026/G-01", "4,87,707", "1,77,175", "4,71,441", "REGULATORY_LOCKED"):
        assert token in regulation
