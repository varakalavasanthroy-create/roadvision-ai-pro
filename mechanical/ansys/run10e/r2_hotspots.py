"""Recover the five highest element-average stresses from each R1 shock peak."""

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np

from mechanical.ansys.run10e.common import OUT, ROOT, sha, write
from mechanical.ansys.run10e.post_screening import read_mcf


def hotspots(product: str, item: dict[str, Any]) -> dict[str, Any]:
    work = ROOT / "build/run10e"
    chosen = item["selected_work"]
    modal = work / chosen["modal"]
    base = work / chosen["base"]
    baseline = work / chosen["baseline"] / "baseline-stress.csv"
    case = max(item["shock"], key=lambda entry: entry["peak_element_average_von_mises_pa"])
    direction = case["direction"]
    job = f"shock_{direction[1].lower()}_{'p' if direction[0] == '+' else 'm'}"
    coordinates = work / chosen.get("shock", chosen["modal"]) / job / (job + ".mcf")
    times, modal_coordinates = read_mcf(coordinates)
    at = int(np.argmin(np.abs(times - case["peak_stress_time_s"])))
    static = np.loadtxt(baseline, delimiter=",")
    stress = static[:, 2:].copy()
    source_files = [baseline, coordinates]
    for index, coordinate in enumerate(modal_coordinates[:, at], 1):
        source = modal / f"mode_stress_{index:03}.csv"
        native = np.loadtxt(source, delimiter=",")
        assert np.array_equal(native[:, 0], static[:, 0])
        stress += native[:, 1:] * coordinate
        source_files.append(source)
    sx, sy, sz, xy, yz, xz = stress.T
    vm = np.sqrt(.5*((sx-sy)**2+(sy-sz)**2+(sz-sx)**2)+3*(xy**2+yz**2+xz**2))
    assert np.isclose(vm.max(), case["peak_element_average_von_mises_pa"], rtol=1e-8)
    meta = json.loads((base / "model-metadata.json").read_text())
    names = {row["mat"]: row["name"] for row in meta["materials"]}
    top = [{"element": int(static[i, 0]), "body": names[int(static[i, 1])],
            "von_mises_pa": float(vm[i])} for i in np.argsort(vm)[-5:][::-1]]
    return {"assembly": product, "direction": direction, "time_s": float(times[at]),
            "stress_statistic": "Maximum six-component element-average tensor von Mises at archived peak time",
            "top_five": top, "source_sha256": {p.relative_to(ROOT).as_posix(): sha(p) for p in source_files}}


def main(output: Path) -> None:
    data = json.loads((OUT / "mapdl_summary.json").read_text())
    write(output, {name: hotspots(name, item) for name, item in data["products"].items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    main(parser.parse_args().out)
