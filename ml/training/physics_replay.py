"""Generate a separate digest for weather-altered training pixels. Never touch holdouts."""

import json
from pathlib import Path

from ml.training.synthetic import Row, digest
from sim.virtual_world.engine import weather_replay


def prepare(rows: list[Row], out: Path) -> tuple[list[Row], str]:
    out.mkdir(mode=0o700, exist_ok=False)
    results = []
    inventory = []
    for i, row in enumerate(rows):
        if (row.get("source"), row.get("split")) != ("CARLA-synthetic", "train"):
            raise ValueError("only synthetic training pixels")
        if row["condition"] not in {"fog", "glare"}:
            continue
        raw = Path(row["path"]).read_bytes()
        if digest(raw) != row["sha"]:
            raise ValueError("synthetic input drift")
        changed = weather_replay(raw, row["condition"], i)
        sha = digest(changed)
        path = out / (sha + ".rgb")
        with path.open("xb") as f:
            f.write(changed)
        inventory.append([row["sha"], row["condition"], sha])
        results.append(dict(row, path=str(path), sha=sha))
    if {r["condition"] for r in results} != {"glare", "fog"}:
        raise ValueError("both weather strata required")
    raw_index = json.dumps(inventory, separators=(",", ":")).encode()
    (out / "inventory.json").write_bytes(raw_index)
    return results, digest(raw_index)
