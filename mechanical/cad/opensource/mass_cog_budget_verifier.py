"""Analytical box CSG budget. All voids must be contained and disjoint."""

import json
from itertools import combinations
from math import isfinite, prod
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BUDGET = ROOT / "budget.json"


def overlaps(a: list[float], b: list[float]) -> bool:
    return all(min(a[i] + a[i + 3], b[i] + b[i + 3]) - max(a[i], b[i]) > 1e-8 for i in range(3))


def verify(data: dict[str, Any], key: str) -> dict[str, Any]:
    parts = data["parts"][key]
    payloads = data["payloads"][key]
    span = 140 if key == "glasses" else 68
    mass = moment = 0.0
    solids = []
    for item in parts:
        box = item["box"]
        if item["density"] <= 0 or any(overlaps(a, b) for a, b in combinations(item["cuts"], 2)):
            raise ValueError("invalid density or intersecting voids")
        for idx, b in enumerate([box, *item["cuts"]]):
            if len(b) != 6 or min(b[3:]) <= 0 or not all(map(isfinite, b)):
                raise ValueError("invalid cuboid")
            if any(b[i] < box[i] or b[i] + b[i + 3] > box[i] + box[i + 3] + 1e-8 for i in range(3)):
                raise ValueError("cut outside part")
            grams = prod(b[3:]) * item["density"] / 1000 * (1 if idx == 0 else -1)
            mass += grams
            moment += grams * (b[1] + b[4] / 2)
        solids.append(box)
    for _, grams, y in payloads:
        if not (grams > 0 and 0 <= y <= span):
            raise ValueError("invalid payload")
        mass += grams
        moment += grams * y
    envelope = [max(b[i] + b[i + 3] for b in solids) - min(b[i] for b in solids) for i in range(3)]
    if not 0 < mass <= (44 if key == "glasses" else 340):
        raise ValueError("mass budget")
    rear = moment / (mass * span)
    if not 0.50 <= rear <= 0.55:
        raise ValueError("rear balance")
    if key == "pod" and any(x > y for x, y in zip(envelope, [115, 68, 42], strict=True)):
        raise ValueError("envelope")
    return dict(mass_g=mass, rear_fraction=rear, envelope_mm=envelope)


def scad(data: dict[str, Any]) -> str:
    lines = [
        "// Generated from budget.json. Units mm. Use -D to select a model.",
        'model="both";',
        "exploded=0;",
        "module block(b){translate([b[0],b[1],b[2]]) cube([b[3],b[4],b[5]]);}",
    ]
    for key, items in data["parts"].items():
        lines.append("module " + key + "(){")
        for j, p in enumerate(items):
            color = (
                "LightSkyBlue"
                if "Waveguide" in p["name"]
                else "SlateGray"
                if j == 0
                else "CadetBlue"
                if j % 2
                else "LightSlateGray"
            )
            lines.extend(
                [
                    "  // " + p["name"],
                    f'  translate([0,0,exploded*{j}]) color("{color}") difference() {{',
                    "    block(" + str(p["box"]) + ");",
                    *["    block(" + str(b) + ");" for b in p["cuts"]],
                    "  }",
                ]
            )
        lines.append("}")
    return "\n".join(
        lines
        + [
            'if(model!="pod") glasses();',
            'if(model!="glasses") translate([model=="both"?95:0,0,0]) pod();',
            "",
        ]
    )


if __name__ == "__main__":
    data = json.loads(BUDGET.read_text("utf8"))
    for product in ("glasses", "pod"):
        print(product, verify(data, product))
    (ROOT / "opensource/pod_and_glasses_parametric.scad").write_text(scad(data), encoding="utf8")
