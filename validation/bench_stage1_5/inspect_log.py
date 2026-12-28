"""Bench screening only. No automatic promotion to release evidence."""

import csv
import json
import math
import sys
from pathlib import Path

FIELDS = {
    "wet": "angle_deg tilt_deg bevel_mm initial_um residual_um dry_snr_db wet_snr_db delta_limit_db",
    "glare": "intensity_cd angle_deg haze_pct vlt_pct straylight_cd_m2 straylight_limit_cd_m2 rainbow_visible",
}


def read_log(path: Path, kind: str) -> list[dict[str, object]]:
    if path.suffix == ".csv":
        with path.open(newline="", encoding="utf8") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
                raise ValueError("missing or duplicate columns")
            rows = list(reader)
    elif path.suffix == ".json":
        rows = json.loads(path.read_text())
    else:
        raise ValueError("expected CSV or JSON")
    if not isinstance(rows, list) or not rows:
        raise ValueError("empty run")
    results: list[dict[str, object]] = []
    angles: dict[tuple[str, str], set[float]] = {}
    for row in rows:
        keys = FIELDS[kind].split()
        if (
            not isinstance(row, dict)
            or set(row) != set(keys + ["run", "trace", "criteria_ref"])
            or not all(
                isinstance(row[k], str) and row[k].strip() for k in ("run", "trace", "criteria_ref")
            )
        ):
            raise ValueError("missing measurement or evidence")
        if any(type(row[k]) not in (int, float, str) for k in keys):
            raise ValueError("numeric measurements required")
        values = [float(row[k]) for k in keys]
        if not all(map(math.isfinite, values)):
            raise ValueError("nonfinite reading")
        result: dict[str, object] = {
            "run": row["run"],
            "trace": row["trace"],
            "physical": "PHYSICAL_GATE_OPEN",
        }
        if kind == "wet":
            contact, tilt, bevel, before, after, dry, wet, limit = values
            delta = dry - wet
            ok = (
                150 <= contact <= 180
                and tilt == 15
                and bevel == 1
                and before == 200
                and 10 <= after <= 25
                and 0 <= delta <= limit
            )
            result.update(loss_delta_db=delta, removed_pct=100 * (1 - after / 200))
        else:
            cd, angle, haze, vlt, stray, limit, halo = values
            angles.setdefault((row["run"], row["criteria_ref"]), set()).add(angle)
            ok = (
                cd == 40000
                and 2 <= angle <= 10
                and 0 <= haze <= 3
                and 85 <= vlt <= 100
                and 0 <= stray <= limit
                and halo == 0
            )
        result["screen"] = "PASS" if ok else "FAIL"
        results.append(result)
    if kind == "glare" and any(not {2, 4, 6, 8, 10} <= sweep for sweep in angles.values()):
        raise ValueError("incomplete angular sweep")
    return results


if __name__ == "__main__":
    report = read_log(Path(sys.argv[2]), sys.argv[1])
    print(json.dumps(report, indent=2, allow_nan=False))
    sys.exit(int(any(r["screen"] != "PASS" for r in report)))
