"""Postprocess real native modal tensors and transient modal coordinates.

Stress histories use element-average tensor components, not superposition of
von Mises scalars. This is linear screening, never solder-life qualification.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import time as wall_time
from pathlib import Path
from typing import Any

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")

import numpy as np

from mechanical.ansys.run10e.common import OUT, PHYSICAL, ROOT, sha, write

SOURCE_SHA256 = sha(Path(__file__))


def read_mcf(path: Path) -> tuple[Any, Any]:
    lines = path.read_text().splitlines()
    count = int(next(line.split(":")[1] for line in lines if line.startswith("Number of Modes:")))
    start = next(i for i, line in enumerate(lines) if "Time" in line and "Coordinates" in line)+1
    data = np.loadtxt(lines[start:])
    assert data.ndim == 2 and data.shape[1] == count+1 and np.isfinite(data).all()
    assert len(data) > 111 and np.all(np.diff(data[:, 0]) > 0)
    assert abs(data[-1, 0]-.2) < 1e-7 and np.max(np.abs(data[:, 1:])) > 0
    return data[:, 0], data[:, 1:].T


def post(base: Path, modal: Path, baseline: Path, product: str, wait_for_native: bool = False,
         shock_work: Path | None = None) -> None:
    metadata = json.loads((base / "model-metadata.json").read_text())
    reference = np.loadtxt(baseline / "baseline-stress.csv", delimiter=",")
    reference_u = np.loadtxt(baseline / "baseline-shape.csv", delimiter=",")
    assert np.isfinite(reference).all() and np.isfinite(reference_u).all()
    mat_lookup = {m["mat"]: m for m in metadata["materials"]}
    yields = np.array([mat_lookup[int(mid)]["candidate_yield_pa"] or np.nan for mid in reference[:, 1]])
    body_names = np.array([mat_lookup[int(mid)]["name"] for mid in reference[:, 1]])
    summaries = []
    history_rows: list[tuple[str, float, float, float]] = []
    paths: set[Path] = {baseline / "baseline-stress.csv", baseline / "baseline-shape.csv"}
    fields_s: dict[int, Any] = {}
    fields_u: dict[int, Any] = {}
    shock_root = shock_work or modal
    cases = ([shock_root / f"shock_{axis}_{sign}" for axis in "xyz" for sign in ("m", "p")]
             if wait_for_native else sorted(shock_root.glob("shock_*")))
    for case in cases:
        result_path = case / "result.json"
        deadline = wall_time.monotonic()+10800
        while wait_for_native and not result_path.exists():
            status_path = case / f"{case.name}.json"
            if status_path.exists():
                assert json.loads(status_path.read_text())["clean_native_exit"], f"Native case failed: {case}"
            assert wall_time.monotonic() < deadline, f"Native case has not completed: {case}"
            wall_time.sleep(10)
        if not result_path.exists():
            continue
        native = json.loads(result_path.read_text())
        assert native["clean_native_exit"] and native["error_count"] == 0
        mcf = case / f"{case.name}.mcf"
        time, q = read_mcf(mcf)
        count = q.shape[0]
        if count not in fields_s:
            while wait_for_native and not (modal / "fields.json").exists():
                assert wall_time.monotonic() < deadline, "Native modal field export has not completed"
                wall_time.sleep(10)
            assert json.loads((modal / "fields.json").read_text())["clean_native_exit"]
            tensors, shapes = [], []
            for index in range(1, count+1):
                sp, up = modal / f"mode_stress_{index:03d}.csv", modal / f"mode_shape_{index:03d}.csv"
                s, u = np.loadtxt(sp, delimiter=","), np.loadtxt(up, delimiter=",")
                assert np.array_equal(s[:, 0], reference[:, 0]) and np.array_equal(u[:, 0], reference_u[:, 0])
                assert np.isfinite(s).all() and np.isfinite(u).all()
                tensors.append(s[:, 1:])
                shapes.append(u[:, 1:])
                paths.update((sp, up))
            fields_s[count] = np.stack(tensors, axis=-1).reshape(-1, count)
            fields_u[count] = np.stack(shapes, axis=-1).reshape(-1, count)
        maximum_vm, maximum_u, minimum_fos = -1., -1., np.inf
        peak_time, peak_body, governing_body = 0., "", ""
        for start in range(0, len(time), 64):
            stop = min(start+64, len(time))
            stress = (fields_s[count] @ q[:, start:stop]).reshape(len(reference), 6, -1)
            stress += reference[:, 2:, None]
            sx, sy, sz, sxy, syz, sxz = (stress[:, i, :] for i in range(6))
            vm = np.sqrt(.5*((sx-sy)**2+(sy-sz)**2+(sz-sx)**2)+3*(sxy*sxy+syz*syz+sxz*sxz))
            displacement = (fields_u[count] @ q[:, start:stop]).reshape(len(reference_u), 3, -1)
            displacement += reference_u[:, 1:, None]
            norm = np.linalg.norm(displacement, axis=1)
            assert np.isfinite(vm).all() and np.isfinite(norm).all()
            at = np.unravel_index(int(vm.argmax()), vm.shape)
            if float(vm[at]) > maximum_vm:
                maximum_vm = float(vm[at])
                peak_time = float(time[start+at[1]])
                peak_body = str(body_names[at[0]])
            maximum_u = max(maximum_u, float(norm.max()))
            eligible = np.isfinite(yields) & (yields > 0)
            ratios = yields[eligible, None] / np.maximum(vm[eligible], 1e-300)
            fat = np.unravel_index(int(ratios.argmin()), ratios.shape)
            if float(ratios[fat]) < minimum_fos:
                minimum_fos = float(ratios[fat])
                governing_body = str(body_names[eligible][fat[0]])
            history_rows.extend((native["direction"], float(t), float(s), float(u))
                                for t, s, u in zip(time[start:stop], vm.max(axis=0), norm.max(axis=0), strict=True))
        summary = {"direction": native["direction"], "native_error_count": native["error_count"],
                   "native_warning_count": native["warning_count"], "samples": len(time),
                   "peak_element_average_von_mises_pa": maximum_vm,
                   "peak_stress_time_s": peak_time, "peak_stress_body": peak_body,
                   "peak_global_displacement_m": maximum_u,
                   "candidate_factor_of_safety_min": minimum_fos, "governing_candidate_body": governing_body,
                   "qualified_factor_of_safety": None}
        summaries.append(summary)
        paths.update((mcf, result_path, case / f"{case.name}.mac", case / f"{case.name}.out"))
        print(json.dumps(summary), flush=True)
    assert {s["direction"] for s in summaries} == {sign+axis for sign in ("+", "-") for axis in "XYZ"}
    history = OUT / f"{product}_shock_screening.csv"
    with history.open("w", newline="", encoding="ascii") as handle:
        writer = csv.writer(handle)
        writer.writerow(("base_direction", "time_s", "max_element_average_vm_pa", "max_global_displacement_m"))
        writer.writerows(history_rows)
    report = {"schema_version": 1, "status": "NATIVE_MODAL_POSTPROCESSING_COMPLETED",
              "requirements_status": "OPEN_MODEL_SCOPE", "full_scope_gate": "BLOCKED_MISSING_INPUT",
              "product": product, "bodies": metadata["bodies"], "nodes": metadata["nodes"], "elements": metadata["elements"],
              "shock_work_local_only": shock_root.relative_to(ROOT).as_posix(),
              "native_modal_coordinates": True, "native_modal_tensor_fields": True,
              "postprocessor_sha256": SOURCE_SHA256,
              "stress_statistic": "Maximum over time/elements of element-average tensor von Mises, including uniform-ambient static baseline",
              "coupler_datum_qualified": False, "solder_life_claim": False,
              "assumptions": ["Linear unprestressed modal basis", "2% constant modal damping",
                              "Uniform ambient thermal-strain baseline; not qualified CFD junction temperatures",
                              "Coarse mesh and provisional material/contact/payload properties",
                              "Candidate yields exclude brittle/unspecified materials and do not prove zero plasticity"],
              "cases": summaries, "physical_gates": PHYSICAL,
              "artifacts_sha256": {history.name: sha(history)},
              "native_inputs_sha256": {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(paths)}}
    write(OUT / f"full_{product}_screening.sha256.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--modal", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--product", choices=["pod", "glasses"], required=True)
    parser.add_argument("--wait-for-native", action="store_true")
    parser.add_argument("--shock-work", type=Path)
    args = parser.parse_args()
    post(args.base.resolve(), args.modal.resolve(), args.baseline.resolve(), args.product, args.wait_for_native,
         args.shock_work.resolve() if args.shock_work else None)
