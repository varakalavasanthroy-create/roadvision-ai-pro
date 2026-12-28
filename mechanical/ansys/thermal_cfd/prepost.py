"""Expand each CHT case. Keep reduced-order screening separate from Fluent reports."""

import csv
import math
import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent


def disposition(ambient: float, power: float, upper: float) -> str:
    if not math.isfinite(upper):
        raise ValueError("invalid temperature")
    if ambient > 38 or power == 0:
        return "INHIBIT"
    return "IN_LIMIT" if upper <= 41 else "DERATE"


def prepare(
    out: Path, template: Path = ROOT / "glasses_thermal_fluent.jou", *, assembly: bool = False
) -> list[dict[str, Any]]:
    cfg = yaml.safe_load((ROOT / "thermal_boundary_conditions.yaml").read_text("utf8"))
    anchors = cfg["literature"]
    if anchors != {
        "low_temp_burn_floor_c": 43.0,
        "dual_temple_split_reduction_pct": 51.4,
        "distal_source_placement_reduction_pct": 11.1,
        "high_k_spreader_plus_low_k_temple_reduction_pct": 65.3,
    }:
        raise ValueError("PAPER-008 comparison conditions changed")
    journal = template.read_text("utf8")
    out.mkdir(parents=True, exist_ok=True)
    mat = cfg["materials"]
    r = (
        cfg["brow_length_m"] / cfg["brow_area_m2"] / mat["AZ91D"]["k_w_mk"]
        + cfg["sleeve_thickness_m"] / cfg["contact_area_m2"] / mat["TR90"]["k_w_mk"]
        + 1 / cfg["air_conductance_w_k"]
    )
    # Do not stack literature reductions on the independently modelled heat path.
    nominal = 38 + r * 0.5625 + cfg["uncertainty_c"]
    margin = anchors["low_temp_burn_floor_c"] - nominal
    if cfg["limit_c"] != 41 or nominal > 41 + 1e-9 or margin < 2 - 1e-9:
        raise ValueError("C-03 uncertainty-inclusive margin below 2 C")
    rows = []
    for ambient in cfg["ambient_c"] + cfg["soak_c"]:
        powers = [0.0] if ambient in cfg["soak_c"] else list(cfg["power_w"])
        if assembly and ambient == 38:
            powers.append(0.50)
        for power in powers:
            tag = f"{ambient}C_{round(power * 10000)}"
            text = (
                journal.replace("@KELVIN@", str(ambient + 273.15))
                .replace("@SOURCE@", str(power / cfg["source_volume_m3"]))
                .replace("@TAG@", tag)
            )
            (out / f"{tag}.jou").write_text(text, encoding="ascii")
            upper = round(ambient + r * power + cfg["uncertainty_c"], 6)
            row = dict(
                case=tag,
                screen_upper_c=upper,
                reference_margin_c=round(anchors["low_temp_burn_floor_c"] - upper, 6),
                screen=disposition(ambient, power, upper),
                fluent_upper_c="",
                fluent="OPEN",
            )
            report = out / f"skin-{tag}.txt"
            if report.exists():
                pairs = re.findall(
                    r"(?im)^[ \t]*(skin-contact|skin_contact_nose|skin_contact_temple)[ \t]+([0-9.eE+-]+)[ \t]*$",
                    report.read_text("utf8"),
                )
                labels = sorted(label.lower() for label, _ in pairs)
                values = [float(v) for _, v in pairs]
                if (
                    (assembly and labels == ["skin-contact"])
                    or labels
                    not in (
                        ["skin-contact"],
                        ["skin_contact_nose", "skin_contact_temple"],
                    )
                    or not all(200 < v < 500 for v in values)
                ):
                    raise ValueError("missing or invalid skin-contact temperature in kelvin")
                measured = round(max(values) - 273.15 + cfg["uncertainty_c"], 6)
                row.update(fluent_upper_c=measured, fluent=disposition(ambient, power, measured))
            rows.append(row)
    with (out / "thermal.csv").open("w", newline="", encoding="utf8") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return rows


if __name__ == "__main__":
    for entry in prepare(ROOT / "outputs"):
        print(entry)
