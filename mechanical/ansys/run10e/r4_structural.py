"""Verify the R4 D5 change with the same screening loads at two mesh densities."""

import argparse
import json
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import PHYSICAL, sha, write
from mechanical.ansys.run10e.r3_structural import DENSITIES, density

KEY = "D5_KEYED_QUICK_RELEASE"
YIELD_PA = 240e6


def run(cad: Path, work: Path, output: Path, level: str) -> None:
    study: dict[str, Any] = {
        "product": "pod", "cad_sha256": sha(cad), "physical_gates": PHYSICAL,
        "requirements_status": "OPEN_MODEL_SCOPE", "densities": {}, "status": "IN_PROGRESS",
        "scope": "Signed 30 g static equivalents, gravity, inherited drag and nominal bolt prestrain",
    }
    if output.exists():
        study = json.loads(output.read_text(encoding="utf-8"))
        if study["cad_sha256"] != sha(cad) or level in study["densities"]:
            raise ValueError("The native density result must refer to a new density on the same CAD revision")
    study["active_density"] = level
    write(output, study)
    try:
        study["densities"][level] = density(cad, "pod", work / level, dict(DENSITIES)[level])
        if not {"medium", "fine"}.issubset(study["densities"]):
            return
        medium, fine = (study["densities"][name] for name in ("medium", "fine"))
        if fine["elements"] <= medium["elements"] or set(fine["cases"]) != set(medium["cases"]):
            raise ValueError("Expected a genuine refinement with the same six load cases")
        key_fos = {level: {case: data["material_fos"][KEY] for case, data in mesh["cases"].items()}
                   for level, mesh in study["densities"].items()}
        medium_peak, fine_peak = (YIELD_PA / min(key_fos[name].values()) for name in ("medium", "fine"))
        key_delta = {name: 100 * abs(key_fos["medium"][name] / fine_fos - 1)
                     for name, fine_fos in key_fos["fine"].items()}
        peak_delta = 100 * abs(fine_peak / medium_peak - 1)
        overall_delta = {name: 100 * abs(case["peak_von_mises_pa"] / medium["cases"][name]["peak_von_mises_pa"] - 1)
                         for name, case in fine["cases"].items()}
        study.update(status="NATIVE_SCREEN_COMPLETED", d5_fos_by_mesh_and_case=key_fos,
                     d5_peak_stress_pa={"medium": medium_peak, "fine": fine_peak},
                     d5_peak_refinement_delta_pct=peak_delta,
                     d5_case_refinement_delta_pct=key_delta,
                     d5_fos_pass=min(fos for cases in key_fos.values() for fos in cases.values()) >= 2,
                     mesh_independence_pass=peak_delta < 5,
                     whole_pod_peak_change_pct=overall_delta,
                     whole_pod_min_fos=min(case["candidate_fos"] for grid in (medium, fine) for case in grid["cases"].values()))
    except Exception as error:
        study.update(status="NATIVE_SCREEN_FAILED", blocker=f"{type(error).__name__}: {error}")
        raise
    finally:
        write(output, study)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cad", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--density", choices=("medium", "fine"), required=True)
    args = parser.parse_args()
    run(args.cad.resolve(), args.work.resolve(), args.out.resolve(), args.density)
