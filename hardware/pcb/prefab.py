"""Assembly allocation checks in millimeters, never machine placement coordinates."""

import csv
import math
from pathlib import Path
from typing import Any

import yaml

from scripts.hardware.validate_pinmux import PinLoader, load

SPEC = Path(__file__).with_name("pcb_fab_constraints.yaml")
# Reference anchor proposals from lower left. Verify courtyard and pin one in ECAD.
ANCHORS = {
    "J1": (55, 57),
    "J2": (8, 8),
    "F1": (20, 8),
    "Q1": (34, 8),
    "FL1": (47, 8),
    "U1": (63, 10),
    "U2": (80, 10),
    "J3": (101, 10),
    "D1": (13, 19),
    "D2": (24, 19),
    "J4": (14, 48),
    "J5": (37, 48),
    "J6": (60, 48),
    "J7": (83, 48),
    "J8": (101, 48),
    "J9": (89, 29),
    "J10": (7, 35),
    "J11": (25, 35),
    "J12": (41, 33),
    "J13": (56, 33),
    "R1": (59, 41),
    "R2": (82, 41),
    "R3": (83, 24),
    "R4": (87, 24),
    "TV1": (89, 33),
    "TV2": (101, 44),
    "TV3": (12, 44),
    "TV4": (16, 44),
    "TV5": (37, 44),
    "TV6": (10, 35),
    "TV7": (10, 38),
    "TV8": (41, 37),
    "TV9": (38, 41),
    "TV10": (61, 44),
}


def verify(spec: dict[str, Any]) -> dict[str, float]:
    if spec != yaml.load(SPEC.read_bytes(), Loader=PinLoader):
        raise ValueError("unreviewed fabrication rules")
    stack = spec["stackup"]
    group = spec["routing"]
    power = spec["power"]
    if (
        stack["order"] != ["L1_signal", "L2_solid_GND", "L3_power", "L4_signal"]
        or not math.isclose(sum(stack["copper_um"]) / 1000 + sum(stack["dielectric_mm"]), 1.6)
        or [group[n]["ohms"] for n in ("usb3", "ethernet", "single")] != [90, 100, 50]
        or not group["no_plane_crossing"]
        or power["minimum_margin_pct"] < 25
        or power["minimum_vias_per_exposed_pad"] < 4
        or power["opposed_tvs"] != ["D1", "D2"]
        or power["protected_path"] != ["J2", "F1", "Q1", "FL1", "U1", "U2"]
        or spec["harness"]["pin1"] != "J2.1_VIN"
        or spec["harness"]["pin2"] != "J2.2_GND"
    ):
        raise ValueError("stackup or protection")
    margins = {}
    for name, r in load()["rails"].items():
        load_ma = sum(r["loads_ma"].values())
        watts = load_ma * r["mv"] / 1e6
        loss = watts * (1 / power["worst_case_efficiency"][name] - 1)
        delta = loss * power["required_theta_ja_max"][name]
        limits = power["thermal_limits_c"]
        margins[name] = 100 * min(
            1 - load_ma / r["hot_ma"],
            1 - delta / (limits["design_junction"] - limits["hot_ambient"]),
        )
        if not margins[name] >= power["minimum_margin_pct"]:
            raise ValueError("derating")
    return margins


def place(out: Path, codes: dict[str, tuple[str, str, str]]) -> None:
    spec = yaml.load(SPEC.read_bytes(), Loader=PinLoader)
    verify(spec)
    width, height = spec["outline_mm"]
    if set(codes) != set(ANCHORS) or len(set(ANCHORS.values())) != len(codes):
        raise ValueError("duplicate or absent placement reference")
    with (out / "placement_review.csv").open("x", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            [
                "Reference",
                "Candidate_MPN",
                "Proposed_X_mm",
                "Proposed_Y_mm",
                "Side",
                "Orientation_review",
                "Fab_release",
            ]
        )
        for ref, (x, y) in ANCHORS.items():
            if not (0 < x < width and 0 < y < height and codes[ref][1]):
                raise ValueError("unassigned assembly location")
            writer.writerow([ref, codes[ref][1], x, y, "top", "PIN1_PENDING", "HOLD"])
