"""Re-run the two KiCad v4 audits without opening or saving the source projects."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.hardware import rv22_tvs

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "build/twin_v4/pcb"
BOARDS = ("pod_awr2944_ro4350b", "glasses_rigid_flex")
PASS = "VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)"


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def pcb_inventory(path: Path) -> tuple[dict[str, int], set[str]]:
    """Count only top-level KiCad objects. Ignore nested zone and pad net IDs."""
    depth = 0
    counts: Counter[str] = Counter()
    names: list[str] = []
    for match in re.finditer(
        r'"(?:\\.|[^"\\])*"|\(|\)|[^\s()"]+', path.read_text(encoding="utf-8")
    ):
        token = match.group()
        if token == "(":
            depth += 1
            if depth == 2:
                start = match.end()
        elif token == ")":
            if depth == 2:
                obj = match.string[start : match.start()].split(maxsplit=1)
                counts[obj[0]] += 1
                if obj[0] == "net":
                    names.append(obj[1].split('"')[1])
            depth -= 1
    if depth or not names:
        raise ValueError(f"Unexpected KiCad PCB structure: {path}")
    return {
        "net_records": len(names),
        "named_nets": len([name for name in names if name]),
        "zones": counts["zone"],
        "footprints": counts["footprint"],
        "tracks": counts["segment"] + counts["arc"],
        "vias": counts["via"],
    }, set(names) - {""}


def summarize(issues: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "severity": dict(sorted(Counter(i["severity"] for i in issues).items())),
        "types": dict(sorted(Counter(i["type"] for i in issues).items())),
        "count": len(issues),
    }


def ignored_checks(report: dict[str, Any]) -> list[str] | None:
    """KiCad 9 omits this list. Unknown exclusions require review."""
    if "ignored_checks" not in report:
        return None
    return sorted(entry["key"] for entry in report["ignored_checks"])


def run_checks(board: str) -> dict[str, dict[str, Any]]:
    src = ROOT / "hardware/kicad" / board
    out = BUILD / board
    out.mkdir(parents=True, exist_ok=True)
    suffixes = {".kicad_sch", ".kicad_pcb", ".kicad_pro", ".kicad_dru", ".kicad_sym"}
    for source in src.iterdir():
        if source.suffix in suffixes or source.name in {"sym-lib-table", "fp-lib-table"}:
            shutil.copyfile(source, out / source.name)
    shutil.copytree(src.parent / "footprints", BUILD / "footprints", dirs_exist_ok=True)
    sch = board + ".kicad_sch"
    pcb = board + ".kicad_pcb"
    env = dict(
        os.environ, KICAD_CONFIG_HOME=str(BUILD / "settings"), KICAD_DISABLE_UPDATE_CHECK="1"
    )
    flags = ["--format", "json", "--severity-all", "--exit-code-violations"]
    subprocess.run(
        ["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml", "-o", "netlist.xml", sch],
        cwd=out,
        env=env,
        check=True,
    )
    reports: dict[str, dict[str, Any]] = {}
    for kind, cmd, path in (
        ("erc", ["sch", "erc"], sch),
        ("drc", ["pcb", "drc", "--schematic-parity"], pcb),
    ):
        output = kind + ".json"
        result = subprocess.run(
            ["kicad-cli", *cmd, *flags, "-o", output, path], cwd=out, env=env, check=False
        )
        if result.returncode not in (0, 5):
            result.check_returncode()
        reports[kind] = json.loads((out / output).read_text(encoding="utf-8"))
        reports[kind]["exit_code"] = result.returncode

    return reports


def cad_ref(name: str) -> str:
    return "R1" if name == "R_PPS_1K" else name


def placement_review(
    board: str, netlist: ET.ElementTree[ET.Element], bom: list[dict[str, str]]
) -> None:
    """Cross-check XML symbol fields and KiCad placement output before exporting the review set."""
    out = BUILD / board
    raw = out / "positions.csv"
    subprocess.run(
        [
            "kicad-cli",
            "pcb",
            "export",
            "pos",
            "--format",
            "csv",
            "--units",
            "mm",
            "-o",
            raw.name,
            board + ".kicad_pcb",
        ],
        cwd=out,
        check=True,
        env=dict(
            os.environ, KICAD_CONFIG_HOME=str(BUILD / "settings"), KICAD_DISABLE_UPDATE_CHECK="1"
        ),
    )
    components = {c.attrib["ref"]: c for c in netlist.findall("components/comp")}
    placements = rows(raw)
    entries = {r["Ref"]: r for r in placements}
    candidates = {
        cad_ref(r["reference"]) for r in bom if r["footprint_status"] in {"CANDIDATE", "SURGE_HOLD"}
    }
    if len(entries) != len(placements) or candidates != entries.keys():
        raise ValueError(f"{board}: candidate and placement sets differ")
    inventory: dict[str, Any] = {}
    with (out / "review_cpl.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            [
                "reference",
                "candidate_mpn",
                "footprint",
                "x_mm",
                "y_mm",
                "rotation_deg",
                "side",
                "status",
            ]
        )
        for r in bom:
            ref = cad_ref(r["reference"])
            component = components[ref]
            fp = component.findtext("footprint", "")
            mpn = component.findtext("fields/field[@name='MPN']", "")
            if (fp, mpn) != (r["footprint"], r["candidate_mpn"]) or bool(fp) != (ref in candidates):
                raise ValueError(f"{board} {ref}: BOM and symbol disagree")
            if r["footprint_status"] == "KEEPOUT_ONLY":
                # RF boundaries remain in XML as logical ports. Never discount a
                # purchasable item or an arbitrary symbol with a blank footprint.
                expected = "AE2" if board.startswith("pod_") else "AE1"
                name = f"{ref} Wi-Fi 6 + BLE 5.4"
                pcb = (out / (board + ".kicad_pcb")).read_text(encoding="utf-8")
                zones = [
                    z
                    for z in pcb.split("\n  (zone ")[1:]
                    if f'(name "{name}")' in z.split("\n", 1)[0]
                ]
                if (
                    ref != expected
                    or r["qty"] != "0"
                    or fp
                    or mpn
                    or component.find("property[@name='exclude_from_board']") is None
                    or component.find("property[@name='exclude_from_bom']") is None
                    or len(zones) != 1
                    or '(layers "*.Cu")' not in zones[0].split("\n", 1)[0]
                    or "(keepout (tracks not_allowed) (vias not_allowed) (pads not_allowed) "
                    "(copperpour not_allowed) (footprints not_allowed))"
                    not in zones[0].split("(polygon", 1)[0]
                ):
                    raise ValueError(f"{board} {ref}: invalid antenna keepout")
                inventory[ref] = {"status": "KEEPOUT_ONLY", "zone": name}
                continue
            if ref not in candidates:
                if (
                    r["footprint_status"] != "UNASSIGNED"
                    or component.find("property[@name='exclude_from_board']") is not None
                ):
                    raise ValueError(f"{board} {ref}: unresolved component must remain visible")
                inventory[ref] = {"status": "UNASSIGNED"}
                continue
            hold = board.startswith("pod_") and ref == "D1"
            if (r["footprint_status"] == "SURGE_HOLD") != hold:
                raise ValueError(f"{board} {ref}: unexpected surge disposition")
            if hold and (
                mpn not in rv22_tvs.FAMILY
                or component.findtext("value") != f"{mpn} [SURGE HOLD]"
                or components["J1"].findtext("value")
                != f"Protected 9-{rv22_tvs.RAIL_MAX_V} V input"
                or components["U8"].findtext("fields/field[@name='MPN']") != rv22_tvs.CONTROLLER
            ):
                raise ValueError("Recheck D1 surge limits against the input rail and U8")
            pos = entries[ref]
            if fp != "RV:" + pos["Package"] or not mpn:
                raise ValueError(f"{board} {ref}: check footprint and MPN")
            writer.writerow(
                [
                    ref,
                    mpn,
                    fp,
                    pos["PosX"],
                    pos["PosY"],
                    pos["Rot"],
                    pos["Side"],
                    "SURGE_HOLD" if hold else "REVIEW_ONLY",
                ]
            )
            footprint = (
                ROOT / "hardware/kicad/footprints/RV.pretty" / (pos["Package"] + ".kicad_mod")
            )
            pads = re.findall(r'\(pad "([^"]+)"', footprint.read_text(encoding="utf-8"))
            mapping = {
                p.attrib["pin"]: n.attrib["name"]
                for n in netlist.findall("nets/net")
                for p in n
                if p.get("ref") == ref
            }
            if not pads or len(pads) != len(mapping) or set(pads) != mapping.keys():
                raise ValueError(f"{board} {ref}: physical and logical pin sets differ")
            inventory[ref] = {
                "status": r["footprint_status"],
                "mpn": mpn,
                "footprint": fp,
                "library_sha256": hashlib.sha256(
                    footprint.read_bytes().replace(b"\r\n", b"\n")
                ).hexdigest(),
                "nets_by_pad": mapping,
            }
    if board.startswith("pod_"):
        d1 = inventory["D1"]
        pins = inventory["U8"]["nets_by_pad"]
        if (
            d1["nets_by_pad"] != {"1": "/VIN", "2": "/GND"}
            or pins["3"] != pins["6"]
            or pins["6"] != "/VIN"
        ):
            raise ValueError("D1 must shunt the shared ANODE/EN input to ground for this screen")
        d1["surge_screen"] = rv22_tvs.screen(d1["mpn"])
    manifest = {
        "board": board,
        "physical_gate": "PHYSICAL_GATE_OPEN",
        "fabrication_authorized": False,
        "references": inventory,
    }
    (out / "footprint_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )


def audit(board: str, reports: dict[str, dict[str, Any]]) -> dict[str, Any]:
    src = ROOT / "hardware/kicad" / board
    out = BUILD / board
    pcb = board + ".kicad_pcb"
    netlist = ET.parse(out / "netlist.xml")
    parts = {p.attrib["ref"]: p for p in netlist.findall("components/comp")}
    nets = {n.attrib["name"].removeprefix("/"): n for n in netlist.findall("nets/net")}
    nc = [
        n for n, net in nets.items() if any("no_connect" in node.get("pintype", "") for node in net)
    ]
    named = set(nets) - set(nc)
    inventory, pcb_names = pcb_inventory(out / pcb)
    # KiCad prefixes local labels with their sheet path and names each NC pin.
    pcb_names = {n.removeprefix("/") for n in pcb_names} - set(nc)
    bom = rows(src / "BOM.csv")

    placement_review(board, netlist, bom)
    refs = {cad_ref(row["reference"]) for row in bom}
    targets = rows(src / "netlist_constraints.csv")
    endpoints = {row["net"]: set(map(cad_ref, row["endpoints"].split("|"))) for row in targets}
    mismatches = sorted(
        n for n in named if endpoints.get(n) != {node.attrib["ref"] for node in nets[n]}
    )
    class_map = json.loads((src / (board + ".kicad_pro")).read_text(encoding="utf-8"))[
        "net_settings"
    ]
    classes = {
        r["pattern"].removeprefix("/"): r["netclass"] for r in class_map["netclass_patterns"]
    }
    erc = [item for sheet in reports["erc"]["sheets"] for item in sheet["violations"]]
    drc = reports["drc"]
    ignored = ignored_checks(reports["erc"])
    return {
        "inputs_sha256_lf": {
            path.name: hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for path in sorted(src.iterdir())
            if path.suffix in {".kicad_sch", ".kicad_pcb", ".kicad_pro", ".kicad_dru", ".kicad_sym"}
            or path.name in {"BOM.csv", "netlist_constraints.csv", "fp-lib-table", "sym-lib-table"}
        },
        "components": len(parts),
        "pins": sum(len(n) for n in nets.values()),
        "passive_pins": sum(
            node.get("pintype", "").startswith("passive") for n in nets.values() for node in n
        ),
        "schematic_nets": len(named),
        "xml_net_records": len(nets),
        "no_connect": nc,
        "pcb": inventory,
        "pcb_only_after_removing_sheet_prefix": sorted(pcb_names - named),
        "schematic_only_after_removing_sheet_prefix": sorted(named - pcb_names),
        "bom_rows": len(bom),
        "unassigned_footprints": sum(row["footprint_status"] == "UNASSIGNED" for row in bom),
        "bom_only_references": sorted(refs - parts.keys()),
        "schematic_only_references": sorted(parts.keys() - refs),
        "constraints_endpoint_mismatches": mismatches,
        "constraints_outside_named_nets": sorted(
            endpoints.keys() - named - ({"CAN_NC"} if any("CAN_NC" in n for n in nc) else set())
        ),
        "class_mismatches_in_xml": sorted(
            n
            for n in classes
            if n not in nets or nets[n].get("class", "").removesuffix(",Default") != classes[n]
        ),
        "erc": {
            "exit_code": reports["erc"]["exit_code"],
            "status": (
                PASS
                if not erc and reports["erc"]["exit_code"] == 0 and ignored is not None
                else "REVIEW_REQUIRED"
            ),
            "ignored": ignored,
            **summarize(erc),
        },
        "drc": {
            "exit_code": drc["exit_code"],
            "ignored": ignored_checks(drc),
            "geometry": summarize(drc["violations"]),
            "unconnected": summarize(drc["unconnected_items"]),
            "parity": summarize(drc["schematic_parity"]),
        },
    }


def main() -> None:
    if shutil.which("kicad-cli") is None:
        raise SystemExit("KiCad CLI required for a fresh audit. Fabrication remains on hold.")
    (BUILD / "settings").mkdir(parents=True, exist_ok=True)
    report = {
        "tool": "kicad-cli " + subprocess.check_output(["kicad-cli", "version"], text=True).strip(),
        "status": "REVIEW_REQUIRED",
        "physical_gate": "PHYSICAL_GATE_OPEN",
        "fabrication_authorized": False,
        "review": "docs/KICAD_DATASHEET_AUDIT.md",
        "boards": {board: audit(board, run_checks(board)) for board in BOARDS},
    }
    # A lab rerun must never overwrite the reviewed laptop evidence.
    output = BUILD / "kicad.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(output)


if __name__ == "__main__":
    main()
