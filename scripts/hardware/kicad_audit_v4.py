"""Re-run the two KiCad v4 audits without opening or saving the source projects."""

import csv
import json
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any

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
        if source.suffix in suffixes or source.name == "sym-lib-table":
            shutil.copyfile(source, out / source.name)
    sch = board + ".kicad_sch"
    pcb = board + ".kicad_pcb"
    env = dict(os.environ, KICAD_CONFIG_HOME=str(BUILD / "settings"))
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
    bom = rows(src / "BOM.csv")
    refs = {row["reference"] for row in bom}
    targets = rows(src / "netlist_constraints.csv")
    endpoints = {row["net"]: set(row["endpoints"].split("|")) for row in targets}
    mismatches = sorted(
        n for n in named if endpoints.get(n) != {node.attrib["ref"] for node in nets[n]}
    )
    class_map = json.loads((src / (board + ".kicad_pro")).read_text(encoding="utf-8"))[
        "net_settings"
    ]
    classes = {r["pattern"]: r["netclass"] for r in class_map["netclass_patterns"]}
    erc = [item for sheet in reports["erc"]["sheets"] for item in sheet["violations"]]
    drc = reports["drc"]
    ignored = ignored_checks(reports["erc"])
    return {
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
        "constraints_outside_named_nets": sorted(endpoints.keys() - named),
        "class_mismatches_in_xml": sorted(
            n for n in classes if n not in nets or classes[n] != nets[n].get("class")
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
