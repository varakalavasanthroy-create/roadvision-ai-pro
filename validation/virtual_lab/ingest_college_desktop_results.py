"""Read only a returned result tree. No returned code or project files are executed."""

import argparse
import csv
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any

from mechanical.cad.opensource.mass_cog_budget_verifier import BUDGET, verify


def number(value: Any) -> float:
    if isinstance(value, bool) or not math.isfinite(float(value)):
        raise ValueError("nonfinite value")
    return float(value)


def ingest(path: Path) -> dict[str, Any]:
    folder = path.resolve(strict=True)
    hashes = {}

    def require(name: str) -> Path:
        file = folder / name
        if file.resolve() != file or not file.is_file() or not file.stat().st_size:
            raise ValueError("missing/linked " + name)
        with file.open("rb") as raw:
            hashes[name] = hashlib.file_digest(raw, "sha256").hexdigest()
        return file

    for solver in ("fluent", "mapdl", "hfss"):
        version = json.loads(require(solver + "/version.json").read_text("utf-8-sig"))
        if not version.get("ProductVersion") and not version.get("FileVersion"):
            raise ValueError("missing version")
    thermal = require("fluent/skin-38C_5625.txt").read_text("utf-8-sig")
    values = re.findall(r"(?mi)^\s*skin-contact\s+([-+0-9.eE]+)\s*$", thermal)
    if len(values) != 1 or not 200 < number(values[0]) < 500:
        raise ValueError("invalid skin monitor")
    upper = round(number(values[0]) - 273.15 + 0.30, 6)
    require("fluent/result-38C_5625.dat.h5")
    for log in (
        "fluent/console.log",
        "mapdl/glasses_frame_fit_apdl.out",
        "mapdl/pod_mount_120kmh_apdl.out",
    ):
        if re.search(
            r"(?i)\*\*\*\s*error\s*\*\*\*|error:|invalid command|unbound variable",
            require(log).read_text("utf-8-sig", errors="replace"),
        ):
            raise ValueError("solver error in " + log)

    def rows(name: str, width: int = 3) -> list[list[float]]:
        with require("mapdl/" + name + ".csv").open(encoding="utf-8-sig") as file:
            data = [[number(x) for x in row] for row in csv.reader(file)]
        if any(len(row) != width or min(row) <= 0 for row in data):
            raise ValueError("bad MAPDL table")
        return data

    # The verified college macros export scalar fit results and six-column lug data.
    if any((folder / "mapdl" / name).exists() for name in ("fit_metrics.csv", "mount_metrics.csv")):
        fit = [r[:3] for r in rows("fit_metrics", 5)]
        mount = [[r[0], r[1], r[3]] for r in rows("mount_metrics", 6)]
    else:
        fit = rows("fit")
        mount = rows("mount")
    if sorted(r[0] for r in fit) != [134, 145, 156] or sorted((r[0], r[1]) for r in mount) != [
        (i, j) for i in (1, 2, 3) for j in (1, 2)
    ]:
        raise ValueError("wrong load cases")
    with require("hfss/radome.csv").open(encoding="utf-8-sig") as raw:
        rf = list(csv.DictReader(raw))
    if len(rf) != 20 or {(number(r["ghz"]), number(r["film_mm"])) for r in rf} != {
        (i, j) for i in range(77, 82) for j in (0, 0.2, 0.5, 1)
    }:
        raise ValueError("incomplete RF sweep")
    misses = []
    for r in rf:
        a, b = number(r["s11_db"]), number(r["s21_db"])
        if max(a, b) > 0.1:
            raise ValueError("unexpected active gain")
        if number(r["film_mm"]) == 0 and (a > -10 or 2 * abs(b) > 1.5):
            misses.append(number(r["ghz"]))
    data = json.loads(BUDGET.read_text("utf8"))
    masses = {}
    for key in ("glasses", "pod"):
        step = require(f"fusion360/{key}.step").read_bytes()
        if (
            not step.lstrip().startswith(b"ISO-10303-21;")
            or b"DATA;" not in step
            or not step.rstrip().endswith(b"END-ISO-10303-21;")
        ):
            raise ValueError("invalid STEP envelope")
        result = json.loads(require(f"fusion360/{key}.json").read_text("utf-8-sig"))
        if result.get("product") != key or not result.get("fusion_version"):
            raise ValueError("unknown product or version")
        mass = sum(row[1] for row in data["payloads"][key])
        if abs(number(result["allocated_payload_g"]) - mass) > 0.001:
            raise ValueError("payload mismatch")
        for returned, part in zip(result["parts"], data["parts"][key], strict=True):
            v = (math.prod(part["box"][3:]) - sum(math.prod(b[3:]) for b in part["cuts"])) / 1000
            vol = number(returned["volume_cm3"])
            g = vol * part["density"]
            if (
                returned["name"] != part["name"]
                or abs(number(returned["density_g_cm3"]) - part["density"]) > 1e-6
                or abs(vol - v) > max(v * 0.001, 1e-5)
                or abs(number(returned["mass_g"]) - g) > 0.001
            ):
                raise ValueError("component mismatch")
            mass += g
        if (
            abs(number(result["total_g"]) - mass) > 0.01
            or abs(mass - verify(data, key)["mass_g"]) > 0.05
        ):
            raise ValueError("mass mismatch")
        masses[key] = mass
    return dict(
        status="REVIEW_REQUIRED",
        physical="PHYSICAL_GATE_OPEN",
        sha256=hashes,
        skin_upper_c=upper,
        thermal_within_limit=upper <= 41,
        fit=fit,
        mount=mount,
        dry_rf_misses_ghz=misses,
        masses_g=masses,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(ingest(args.folder), indent=2, allow_nan=False))
