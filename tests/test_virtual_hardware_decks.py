"""Run available tools and validate portable inputs even on minimal CI workers."""

import csv
import json
import math
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml

from hardware.spice.transient_reference import screen
from hardware.spice.validate import LIMITS, ROOT, check_output, validate
from mechanical.ansys.rf_hfss_openems.awr2944_asa_radome_openems import sweep
from mechanical.ansys.structural_fea.prepost import loads
from mechanical.ansys.structural_fea.prepost import prepare as structures
from mechanical.ansys.thermal_cfd.prepost import prepare
from mechanical.cad.opensource.mass_cog_budget_verifier import BUDGET, scad, verify

BASE = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("name", sorted(LIMITS))
def test_spice(name: str) -> None:
    status = validate(ROOT / f"{name}.cir")
    assert status == ("SIL_HARNESS_PASS" if shutil.which("ngspice") else "STATIC_ONLY")
    probes = LIMITS[name]
    report = "\n".join(f"{key} = {(lo + hi) / 2}" for key, (lo, hi) in probes.items())
    assert set(check_output(name, report)) == set(probes)
    for key, (_, hi) in probes.items():
        with pytest.raises(ValueError):
            check_output(name, report + f"\n{key} = {hi}")
    with pytest.raises(ValueError):
        check_output(name, "")


def test_transient_reference() -> None:
    result = screen()
    assert result["tmp112_thermal_cutoff"]["threshold"] == 43
    assert result["d2_watchdog_blanking"]["optical"] < 0.015
    assert result["iso7637_power_protection"]["reverse5"] == 0


def test_independent_cutoff_budget() -> None:
    # RC timer decay, gate discharge to threshold, then 1% optical tail.
    deck = (ROOT / "d2_watchdog_blanking.cir").read_text()
    assert "Rtimeout timer 0 5k" in deck and "Ctimeout timer 0 1u" in deck
    assert "Cdecay flux 0 1u" in deck and "Rdecay commanded flux 330" in deck
    electrical = 470 * 47e-9 * math.log(3.3)
    assert electrical < 0.002
    assert 0.005 * math.log(3.3 / 1.214) + electrical + 0.00033 * math.log(100) < 0.015


@pytest.mark.parametrize("name", ["pod_awr2944_ro4350b", "glasses_rigid_flex"])
def test_kicad_projects(name: str, tmp_path: Path) -> None:
    directory = ROOT.parent / "kicad" / name
    project = directory / name
    pro = json.loads(project.with_suffix(".kicad_pro").read_text())
    assert pro["meta"]["filename"] == name + ".kicad_pro"
    for ext in (".kicad_sch", ".kicad_pcb", ".kicad_dru"):
        source = project.with_suffix(ext).read_text()
        level = 0
        for token in re.findall(r'"[^"]*"|[()]', source):
            level += int(token == "(") - int(token == ")")
            assert level >= 0
        assert level == 0
    sheet = project.with_suffix(".kicad_sch").read_text()
    board = project.with_suffix(".kicad_pcb").read_text()
    assert "(keepout " in board and "Edge.Cuts" in board
    with (directory / "BOM.csv").open() as f:
        refs = {item["reference"] for item in csv.DictReader(f)}
    assert len(refs) == (13 if name == "pod_awr2944_ro4350b" else 12)
    # Logical PPS resistor ID is retained in the BOM. KiCad requires a numeric suffix.
    cad_refs = {ref: "R1" if ref == "R_PPS_1K" else ref for ref in refs}
    assert set(cad_refs.values()) == set(re.findall(r'\(reference "(\w+)"\)', sheet))
    expected: dict[str, set[str]] = {}
    with (directory / "netlist_constraints.csv").open() as f:
        for row in csv.DictReader(f):
            assert set(row["endpoints"].split("|")) <= refs
            if row["net"] == "CAN_NC":
                assert '(name "CAN_NC"' in sheet and "(no_connect (at 31.75 31.75)" in sheet
                continue
            assert f'(label "{row["net"]}"' in sheet and f'"/{row["net"]}"' in board
            expected[row["net"]] = {cad_refs[ref] for ref in row["endpoints"].split("|")}
    cli = shutil.which("kicad-cli")
    if cli:
        # Keep tool settings, project locks and generated files out of the working tree.
        shutil.copytree(directory.parent / "footprints", tmp_path / "footprints")
        tmp_path = tmp_path / name
        tmp_path.mkdir()
        for suffix in (".kicad_pro", ".kicad_sch", ".kicad_pcb", ".kicad_dru"):
            shutil.copy2(project.with_suffix(suffix), tmp_path)
        for file in ("RV.kicad_sym", "sym-lib-table", "fp-lib-table"):
            shutil.copy2(directory / file, tmp_path)
        env = {
            **os.environ,
            "KICAD_CONFIG_HOME": str(tmp_path / "cfg"),
            "KICAD_DISABLE_UPDATE_CHECK": "1",
        }
        for sub, action, ext in [("sch", "erc", "sch"), ("pcb", "drc", "pcb")]:
            result = subprocess.run(
                [
                    cli,
                    sub,
                    action,
                    "-o",
                    str(tmp_path / sub),
                    "--exit-code-violations",
                    "--format",
                    "json",
                    str((tmp_path / name).with_suffix(".kicad_" + ext)),
                ],
                env=env,
                check=False,
            )
            if sub == "sch":
                result.check_returncode()
                continue
            # RV-22 has a review placement, with the open ratsnest recorded explicitly.
            # Fail on any physical rule violation, tool error or change in routing debt.
            report = json.loads((tmp_path / sub).read_bytes())
            assert report["violations"] == []
            connections = report["unconnected_items"]
            assert len(connections) == (9 if name.startswith("pod") else 14)
            assert all(item["type"] == "unconnected_items" for item in connections)
            assert result.returncode == 5
        xml = tmp_path / "nets.xml"
        subprocess.run(
            [
                cli,
                "sch",
                "export",
                "netlist",
                "--format",
                "kicadxml",
                "-o",
                str(xml),
                str(tmp_path / (name + ".kicad_sch")),
            ],
            env=env,
            check=True,
        )
        nets = {
            node.attrib["name"].lstrip("/"): {
                (pin.attrib["ref"], pin.attrib["pin"]) for pin in node.findall("node")
            }
            for node in ET.parse(xml).findall("./nets/net")
        }
        for net, endpoints in expected.items():
            assert {ref for ref, _ in nets[net]} == endpoints
        imu = "U5" if name == "pod_awr2944_ro4350b" else "U8"
        assert (imu, "9") in nets["IMU_CLKIN_32K"]
        if "R_PPS_1K" in refs:
            assert nets["TIMEPULSE_RAW"] == {("U6", "4"), ("R1", "1")}
            assert nets["PPS"] == {("R1", "2"), ("U4", "8")}


@pytest.mark.parametrize("product", ["pod", "glasses"])
def test_mass_and_balance(product: str) -> None:
    data = json.loads(BUDGET.read_text())
    result = verify(data, product)
    assert 0.5 <= result["rear_fraction"] <= 0.55
    assert result["mass_g"] <= (44 if product == "glasses" else 340)
    rendered = BUDGET.parent / "opensource/pod_and_glasses_parametric.scad"
    assert scad(data) == rendered.read_text()
    data["payloads"][product][0][1] += 400
    with pytest.raises(ValueError, match="mass"):
        verify(data, product)
    data = json.loads(BUDGET.read_text())
    for item in data["payloads"][product]:
        item[2] = 0
    with pytest.raises(ValueError, match="balance"):
        verify(data, product)


def test_envelope_rejection() -> None:
    data = json.loads(BUDGET.read_text())
    data["parts"]["pod"][0]["box"][3] += 1
    with pytest.raises(ValueError, match="envelope"):
        verify(data, "pod")


def test_thermal_cases(tmp_path: Path) -> None:
    cases = {r["case"]: r for r in prepare(tmp_path)}
    assert len(cases) == 10
    assert cases["38C_5625"]["screen_upper_c"] == 41
    assert cases["38C_6500"]["screen"] == "DERATE"
    assert all(r["screen"] == "INHIBIT" for c, r in cases.items() if int(c[:2]) >= 45)
    for journal in tmp_path.glob("*.jou"):
        text = journal.read_text()
        assert "@" not in text and text.endswith("/exit yes\n")
        assert "skin-contact" in text and text.count("(") == text.count(")")
    report = tmp_path / "skin-38C_5625.txt"
    report.write_text("skin-contact 314.15\n")
    assert prepare(tmp_path)[2]["fluent"] == "DERATE"
    report.write_text("bad")
    with pytest.raises(ValueError):
        prepare(tmp_path)


def test_radome_and_hfss(tmp_path: Path) -> None:
    params = yaml.safe_load(
        (BASE / "mechanical/ansys/rf_hfss_openems/hfss_radome_params.yaml").read_text()
    )
    assert params["hfss"]["adaptive_ghz"] == 81 and params["asa"]["epsilon_r"] == 3.0
    rows = sweep(tmp_path)
    assert len(rows) == 20 and {r["film_mm"] for r in rows} == {0, 0.2, 0.5, 1}
    for freq in range(77, 82):
        losses = [r["analytic_db"] for r in rows if r["ghz"] == freq]
        assert 0 < losses[0] < losses[1] < losses[2] < losses[3]
    assert all(r["fdtd_db"] == "OPEN" for r in rows)


@pytest.mark.parametrize("name", ["glasses_frame_fit_apdl", "pod_mount_120kmh_apdl"])
def test_apdl_structure(name: str) -> None:
    text = (BASE / "mechanical/ansys/structural_fea" / (name + ".mac")).read_text()
    assert text.count("*DO,") == text.count("*ENDDO") > 0
    assert text.count("*IF,") == text.count("*ENDIF")
    assert text.index("/PREP7") < text.index("/SOLU") < text.index("SOLVE") < text.index("/POST1")


def test_mechanical_equivalents(tmp_path: Path) -> None:
    forces = loads()
    assert 0 < forces["drag"] < forces["vibration"] < forces["drop"]
    structures(tmp_path)
    coupons = list(tmp_path.glob("*.inp"))
    assert len(coupons) == 6
    for deck in coupons:
        assert "*CLOAD" in deck.read_text() and "*END STEP" in deck.read_text()
    (tmp_path / "fit.csv").write_text("134,nan,2")
    with pytest.raises(ValueError):
        structures(tmp_path)


def test_matlab_batch_outputs() -> None:
    root = BASE / "simulation/matlab"
    master = (root / "run_all_matlab_virtual_tests.m").read_text()
    for f in root.glob("*.m"):
        code = f.read_text()
        assert f.stem in master and f.stem in code.splitlines()[0]
        assert code.rstrip().endswith("end")
    out = root / "outputs"
    data = json.loads((out / "summary.json").read_text())
    assert data["radar"]["hz40"]["matched"] == data["radar"]["hz20"]["matched"] == 3
    assert data["radar"]["mask_screen"]
    assert data["fusion"]["actionable"] == 21 and data["fusion"]["inhibited"] == 3
    assert data["optics"]["foveal_pixels"] == data["optics"]["derated_5_nits"] == 0
    for name in ("optics", "fusion", "radar"):
        assert (out / f"{name}.png").read_bytes().startswith(b"\x89PNG")
