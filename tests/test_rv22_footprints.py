"""RV-22 checks run without pcbnew or a machine-wide library installation."""

import csv
import hashlib
import json
import re
from pathlib import Path

import pytest

from scripts.hardware.kicad_audit_v4 import BOARDS, cad_ref

ROOT = Path(__file__).resolve().parents[1]
CAD = ROOT / "hardware/kicad"
LIB = CAD / "footprints/RV.pretty"


@pytest.mark.parametrize("board", BOARDS)
def test_review_inventory(board: str) -> None:
    source = CAD / board
    review = json.loads((source / "footprint_manifest.json").read_bytes())
    assert review["board"] == board and review["fabrication_authorized"] is False
    items = review["references"]
    with (source / "BOM.csv").open() as f:
        bom = {cad_ref(r["reference"]): r for r in csv.DictReader(f)}
    with (source / "review_cpl.csv").open() as f:
        placed = list(csv.DictReader(f))
    assert items.keys() == bom.keys()
    assert len(placed) == len({row["reference"] for row in placed})
    refs = {row["reference"] for row in placed}
    pod = board.startswith("pod")
    assert refs == (
        {"J1", "U5", "U6", "R1", "Q1", "D1", "TP1", "U8", "C1", "C2", "C3"}
        if pod
        else {"U5", "U6", "U7", "U8"}
    )
    zone = "AE2" if pod else "AE1"
    missing = (
        {"U1", "U2", "U3", "U4", "U7", "AE1", "J2"}
        if pod
        else {"BT1", "U1", "U2", "U3", "U4", "Q1", "U9"}
    )
    assert bom.keys() - refs == missing | {zone}
    assert bom[zone]["qty"] == "0"
    assert bom[zone]["footprint_status"] == "KEEPOUT_ONLY"
    assert not bom[zone]["candidate_mpn"] and not bom[zone]["footprint"]
    assert items[zone] == {"status": "KEEPOUT_ONLY", "zone": f"{zone} Wi-Fi 6 + BLE 5.4"}
    snapshot = json.loads((ROOT / "docs/reports/twin_v4/kicad.json").read_bytes())["boards"][board]
    files = snapshot["inputs_sha256_lf"]
    assert {board + ".kicad_sch", board + ".kicad_pcb"} <= files.keys()
    for name, digest in files.items():
        data = (source / name).read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(data).hexdigest() == digest
    assert snapshot["unassigned_footprints"] == len(missing)
    assert snapshot["drc"]["parity"]["types"] == {"missing_footprint": len(missing)}
    assert snapshot["erc"]["count"] == snapshot["drc"]["geometry"]["count"] == 0
    assert snapshot["drc"]["unconnected"]["count"] == 0
    assert snapshot["class_mismatches_in_xml"] == snapshot["constraints_endpoint_mismatches"] == []
    for ref in missing:
        assert items[ref] == {"status": "UNASSIGNED"}
        assert bom[ref]["footprint_status"] == "UNASSIGNED"
        assert not bom[ref]["candidate_mpn"] and not bom[ref]["footprint"]

    pcb = (source / f"{board}.kicad_pcb").read_text()
    sheet = (source / f"{board}.kicad_sch").read_text()
    footprints = pcb.split('\n  (footprint "')[1:]
    for row in placed:
        ref = row["reference"]
        item = items[ref]
        hold = pod and ref == "D1"
        assert (
            item["status"]
            == bom[ref]["footprint_status"]
            == ("SURGE_HOLD" if hold else "CANDIDATE")
        )
        assert row["status"] == ("SURGE_HOLD" if hold else "REVIEW_ONLY")
        assert row["candidate_mpn"] == item["mpn"] == bom[ref]["candidate_mpn"]
        fp = item["footprint"]
        assert row["footprint"] == fp == bom[ref]["footprint"]
        lib = (LIB / (fp.removeprefix("RV:") + ".kicad_mod")).read_text()
        assert hashlib.sha256(lib.encode()).hexdigest() == item["library_sha256"]
        assert '(layer "F.CrtYd")' in lib
        (block,) = (s for s in footprints if f'(property "Reference" "{ref}"' in s)
        assert block.startswith(fp + '"')
        assert f'(property "MPN" "{item["mpn"]}"' in block
        (symbol,) = (
            s for s in sheet.split("\n  (symbol (lib_id ")[1:] if f'(reference "{ref}")' in s
        )
        assert f'(property "Footprint" "{fp}"' in symbol
        assert f'(property "MPN" "{item["mpn"]}"' in symbol
        pins = re.findall(r'\(pad "(\d+)".*?\(net \d+ "([^"]+)"\)', block)
        assert dict(pins) == item["nets_by_pad"]
        assert len(pins) == len(item["nets_by_pad"]) == len(re.findall(r'\(pad "', lib))
        for pad in re.findall(r"^  (\(pad .*)\)$", lib, re.M):
            assert pad + " (net " in block
        assert f"(at {float(row['x_mm']):g} {-float(row['y_mm']):g})" in block.splitlines()[0]
    imu = items["U5" if pod else "U8"]["nets_by_pad"]
    spi = "/IMU_SPI_" if pod else "/BROW_SPI_"
    assert imu["9"] == "/IMU_CLKIN_32K"
    assert imu["7"] == imu["6"] == "/GND"
    assert [imu[p] for p in ("1", "12", "13", "14")] == [
        spi + n for n in ("MISO", "CS_N", "SCLK", "MOSI")
    ]
    if pod:
        gps = items["U6"]["nets_by_pad"]
        assert [gps[p] for p in ("1", "7", "8", "10", "11", "12")] == [
            "/GND",
            "/V3V3",
            "/V3V3",
            "/GND",
            "/GNSS_RF",
            "/GND",
        ]
        assert gps["4"] == items["R1"]["nets_by_pad"]["1"] == "/TIMEPULSE_RAW"
        assert gps["18"].startswith("unconnected-")
        assert "CAN_NC" in items["J1"]["nets_by_pad"]["3"]
    else:
        assert items["U5"]["nets_by_pad"]["4"] == "/GND"
        assert items["U6"]["nets_by_pad"]["4"] == "/VDD"
        assert items["U7"]["nets_by_pad"] == {
            "1": "/I2C_SCL",
            "2": "/VDD",
            "3": "/GND",
            "4": "/I2C_SDA",
        }


def test_unplaced_radar_land_pattern() -> None:
    source = (LIB / "TI_ALT0266A_FCBGA266.kicad_mod").read_text()
    pads = re.findall(
        r'\(pad "(\w)(\d+)" smd circle \(at (\S+) ([^)]+)\) \(size 0.32 0.32\)', source
    )
    assert len(pads) == len({(r, n) for r, n, _, _ in pads}) == 266
    for r, n, x, y in pads:
        assert float(x) == pytest.approx((int(n) - 9.5) * 0.65)
        assert float(y) == pytest.approx(("ABCDEFGHJKLMNPRTUV".index(r) - 8.5) * 0.65)


def test_unplaced_pmic_and_clock() -> None:
    for part, count in (("TI_RXV0028A_VQFN-HR28", 28), ("SiTime_SiT1533_SPL", 4)):
        lib = (LIB / (part + ".kicad_mod")).read_text()
        assert set(re.findall(r'\(pad "(\d+)"', lib)) == {str(i) for i in range(1, count + 1)}
        for board in BOARDS:
            assert part not in (CAD / board / f"{board}.kicad_pcb").read_text()


def test_protection_circuit() -> None:
    board = "pod_awr2944_ro4350b"
    parts = json.loads((CAD / board / "footprint_manifest.json").read_bytes())["references"]
    expected = {
        "D1": ("SM15T39CAY", ["VIN", "GND"]),
        "Q1": ("STD105N10F7AG", ["REV_GATE", "VPROT", "VIN"]),
        "U8": ("LM74700QDBVRQ1", ["CHARGE_PUMP", "GND", "VIN", "VPROT", "REV_GATE", "VIN"]),
        "C1": ("CGA3E3X7R1H224K080AB", ["CHARGE_PUMP", "VIN"]),
        "C2": ("CGA5L2X7R2A105K160AA", ["GND", "VIN"]),
        "C3": ("CGA5L2X7R2A105K160AA", ["VPROT", "GND"]),
        "TP1": ("5015", ["SHIELD"]),
    }
    for ref, (mpn, nets) in expected.items():
        assert parts[ref]["mpn"] == mpn
        assert parts[ref]["nets_by_pad"] == {str(i): "/" + net for i, net in enumerate(nets, 1)}
    # ST type A2 Fig. 20, drain tab only. No third lead land.
    dpak = (LIB / "ST_STD105N10F7AG_DPAK_A2.kicad_mod").read_text()
    assert '(pad "1" smd rect (at -4.15 -2.286) (size 2.9 1.5)' in dpak
    assert '(pad "2" smd rect (at 2.35 0) (size 6.5 6.3)' in dpak
    assert '(pad "3" smd rect (at -4.15 2.286) (size 2.9 1.5)' in dpak
    smc = (LIB / "ST_SM15T39CAY_SMC.kicad_mod").read_text()
    for x in ("-3.325", "3.325"):
        assert f"(at {x} 0) (size 1.54 3.14)" in smc


@pytest.mark.parametrize("board", BOARDS)
def test_antenna_zone_preserves_logical_ports(board: str) -> None:
    pod = board.startswith("pod")
    ref, lo, hi = ("AE2", 143, 155) if pod else ("AE1", 177, 189)
    pcb = (CAD / board / (board + ".kicad_pcb")).read_text()
    sheet = (CAD / board / (board + ".kicad_sch")).read_text()
    assert sheet.count("(in_bom no) (on_board no)") == 2
    (symbol,) = (s for s in sheet.split("\n  (symbol (lib_id ")[1:] if f'(reference "{ref}")' in s)
    assert "(in_bom no) (on_board no)" in symbol
    assert '(label "ANT_RF"' in symbol
    if pod:
        assert '(label "GNSS_RF"' in symbol
    (area,) = (
        z.split("(polygon", 1)
        for z in pcb.split("\n  (zone ")[1:]
        if f'(name "{ref} Wi-Fi 6 + BLE 5.4")' in z
    )
    assert '(layers "*.Cu")' in area[0]
    for feature in ("tracks", "vias", "pads", "copperpour", "footprints"):
        assert f"({feature} not_allowed)" in area[0]
    assert f"(xy {lo} 50) (xy {hi} 50) (xy {hi} 60) (xy {lo} 60)" in area[1]
