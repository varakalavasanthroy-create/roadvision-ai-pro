"""Execute the available 6,528-cell native baseline; do not imply complete-product scope."""

from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
from importlib import import_module
from pathlib import Path

from mechanical.ansys.run10e import fluent_native as native
from mechanical.ansys.run10e.common import EXES, OUT, PHYSICAL, ROOT, sha, write
from mechanical.ansys.thermal_cfd.generate_fluent_mesh import write_mesh


def main(work: Path, iterations: int) -> None:
    work.mkdir(parents=True, exist_ok=False)
    mesh = work / "glasses_6528.msh"
    write_mesh(mesh)
    shutil.copyfile(Path(__file__), work / "driver.py")
    shutil.copyfile(Path(native.__file__), work / "fluent_native.py")
    session = import_module("ansys.fluent.core").launch_fluent(
        product_version="26.1.0", fluent_path=str(EXES["fluent"]), precision="double", dimension=3,
        processor_count=2, ui_mode="no_gui", cwd=str(work), start_timeout=90,
    )
    rows = []
    try:
        native_version = session.get_fluent_version().value
        session.transcript.start(file_name=str(work / "console.log"), write_to_stdout=False)
        native.configure(session, work, mesh)
        native.stable_numerics(session)
        session.settings.solution.controls.under_relaxation["temperature"].set_state(1)
        session.settings.solution.monitor.residual.equations["energy"].absolute_criteria.set_state(1e-12)
        session.settings.solution.monitor.residual.options.print.set_state(False)
        session.settings.solution.initialization.hybrid_initialize()
        for power in (.65, .5625, .5):
            session.scheme.eval(f"(rpsetvar 'rv/source {power / 4.2e-6:.15g})")
            history = session.monitors.get_monitor_set_data("residual")
            start = int(history[0][-1]) if len(history[0]) else 0
            session.settings.solution.run_calculation.iterate(iter_count=iterations)
            row = native.export_case(session, work, power, start_iteration=start)
            mass_report = work / f"mass-{row['case']}.txt"
            session.settings.results.report.fluxes.mass_flow(
                zones=["ambient_air_38c", "outlet"], write_to_file=True, file_name=str(mass_report),
            )
            row["net_mass_imbalance_kg_s"] = native.net_value(mass_report)
            row["architecture_limit_pass"] = row["converged"] and row["T_skin_max_c"] <= 41
            row["requested_41p1_comparison_pass"] = row["converged"] and row["T_skin_max_c"] <= 41.1
            row["mesh_cells"] = 6528
            row["native_report_sha256"] = {kind: sha(work / f"{kind}-{row['case']}.txt")
                                            for kind in ("mass", "skin", "brow", "flux")}
            rows.append(row)
            write(work / "progress.json", row)
            print(json.dumps({k: row[k] for k in ("power_w", "converged", "T_skin_max_c", "last_residuals")}), flush=True)
        native.export_skin_faces(session, work, converged=all(r["converged"] for r in rows))
    finally:
        session.exit()
    version_ok = native_version == "26.1.0"
    numerical = version_ok and all(r["converged"] for r in rows)
    report = {
        "schema_version": 1, "status": "NATIVE_SOLVER_PASS" if numerical else "NATIVE_SOLVER_FAIL",
        "requirements_status": "OPEN_MODEL_SCOPE", "native_run_attempted": True,
        "software_version": "ANSYS Fluent 2026 R1 / 26.1.0 / Build Id 10262" if version_ok else None,
        "scope": "Repository-generated 6,528-cell U-frame surrogate; not the missing frozen 17-file bundle",
        "converged": numerical, "cases": rows,
        "T_skin_max_c": max(r["T_skin_max_c"] for r in rows) if numerical else None,
        "diagnostic_skin_upper_c": max(r["T_skin_max_c"] for r in rows),
        "thermal_target_pass": numerical and all(r["architecture_limit_pass"] for r in rows),
        "full_pod_55c_thermal_verified": False, "tilted_pod_120kmh_aerodynamics_verified": False,
        "blockers": [
            "Frozen 17-file input manifest unavailable; this mesh is freshly regenerated from origin/main.",
            "New CAD-derived domains require separate boundary and sealed-cavity qualification; they were not used in this baseline.",
            "User supplied 9.5 W and component limits; package junction models, detailed heat-source map and thermal contacts remain unqualified.",
            "The glasses surrogate is not a 15-degree pod aero model; drag/pressure must not be inferred from it.",
        ],
        "physical_gates": PHYSICAL, "work_local_only": work.relative_to(ROOT).as_posix(),
        "input_sha256": {p.name: sha(p) for p in (mesh, work / "driver.py", work / "fluent_native.py", work / "thermal_profiles.c")},
        "transcript_sha256": sha(work / "console.log"),
    }
    if not numerical:
        report["blockers"].append("Native baseline did not satisfy all strict residual/conservation criteria.")
    elif not report["thermal_target_pass"]:
        report["blockers"].append("Converged baseline exceeds the frozen 41.0 C skin-contact limit.")
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "fluent_residuals.csv").open("w", newline="", encoding="ascii") as handle:
        writer = csv.writer(handle)
        for index, row in enumerate(rows):
            with (work / f"residuals-{row['case']}.csv").open(newline="") as source:
                values = list(csv.reader(source))
            writer.writerows(values if index == 0 else values[1:])
    shutil.copyfile(work / "skin-contact-facets.png", OUT / "fluent_skin.png")
    report["artifacts_sha256"] = {name: sha(OUT / name) for name in ("fluent_residuals.csv", "fluent_skin.png")}
    assert all(math.isfinite(r["T_skin_max_c"]) for r in rows)
    write(OUT / "fluent_summary.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--iterations", type=int, default=2000)
    args = parser.parse_args()
    main(args.work.resolve(), args.iterations)
