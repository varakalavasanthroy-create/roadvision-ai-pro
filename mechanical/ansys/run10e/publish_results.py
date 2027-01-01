"""Publish lightweight result data from the verified Run 10E lab archives."""

import csv
import json
import shutil
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import OUT, ROOT, sha, write

PUBLIC = OUT / "publication"
CAD = ROOT / "mechanical/cad/spaceclaim/outputs"
BUILD = ROOT / "build/run10e"


def read(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def csv_export(name: str, fields: list[str], rows: list[dict[str, Any]]) -> Path:
    path = PUBLIC / name
    with path.open("w", encoding="utf-8", newline="") as dst:
        writer = csv.DictWriter(dst, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return path


def static_cases() -> tuple[Path, dict[str, str]]:
    fields = ["study", "assembly", "density", "case", "body_name", "body_id", "mat", "peak_eqv_pa",
              "peak_displacement_m", "candidate_yield_pa", "source_csv_sha256"]
    rows: list[dict[str, Any]] = []
    sources: dict[str, str] = {}
    for report in sorted(OUT.glob("r[23]_*_mapdl.sha256.json")):
        study = read(report)
        for density, mesh in study["densities"].items():
            for name, case in mesh["cases"].items():
                work = ROOT / (mesh.get("work_local_only") or case["work_local_only"])
                path = work / f"{name}.csv"
                digest = sha(path)
                if digest != case["csv_sha256"]:
                    raise ValueError(f"Native result digest changed for {path}")
                bodies = {part["body_id"]: part["name"] for part in read(work / "model-metadata.json")["materials"]}
                with path.open(encoding="utf-8", newline="") as source:
                    for row in csv.DictReader(source):
                        rows.append({
                            **{field: row[field].strip() for field in fields[5:-1]},
                            "study": report.name, "assembly": study["product"], "density": density, "case": name,
                            "body_name": bodies[int(float(row["body_id"]))], "source_csv_sha256": digest,
                        })
                sources[path.relative_to(ROOT).as_posix()] = digest
    return csv_export("mapdl_static_cases.csv", fields, rows), sources


def fluent_monitors() -> tuple[Path, Path, dict[str, str]]:
    fields = ["study", "status", "ambient_c", "iteration", "energy_imbalance_pct", "mass_imbalance_pct",
              "continuity_residual", "energy_residual", "max_reported_temperature_c"]
    component_fields = ["study", "iteration", "component_envelope", "temperature_c"]
    rows: list[dict[str, Any]] = []
    components: list[dict[str, Any]] = []
    sources: dict[str, str] = {}
    for path in sorted(OUT.glob("r[23]_*_fluent.sha256.json")):
        report = read(path)
        sources[path.relative_to(ROOT).as_posix()] = sha(path)
        for sample in report.get("monitor_samples") or report.get("samples") or []:
            row = {"study": path.name, "status": report["status"], "ambient_c": report.get("ambient_c"),
                   "iteration": sample.get("iteration"),
                   "energy_imbalance_pct": sample.get("energy_imbalance_pct", sample.get("net_energy_imbalance_pct")),
                   "mass_imbalance_pct": sample.get("net_mass_imbalance_pct"),
                   "continuity_residual": sample.get("continuity"), "energy_residual": sample.get("energy"),
                   "max_reported_temperature_c": sample.get("max_temperature_c")}
            rows.append(row)
            for name, temperature in sample.get("component_envelope_c", {}).items():
                components.append({"study": path.name, "iteration": row["iteration"], "component_envelope": name,
                                   "temperature_c": temperature})
    return (csv_export("fluent_monitors.csv", fields, rows),
            csv_export("fluent_component_temperatures.csv", component_fields, components), sources)


def cad_variants() -> list[Path]:
    exports = []
    for report in sorted(OUT.glob("r3_cad_*.sha256.json")):
        case = read(report)
        tag = report.name.split(".")[0].replace("r3_cad_", "r3_variant_")
        native = ROOT / case["native_work_local_only"] / "verified-exports"
        for name, digest in case["artifacts_sha256"].items():
            source = native / name
            if source.suffix not in {".png", ".step"} or source.stat().st_size >= 10_000_000 or sha(source) != digest:
                raise ValueError(f"Unapproved or changed CAD export: {source}")
            dest = CAD / name.replace("run10e_", f"run10e_{tag}_", 1)
            shutil.copyfile(source, dest)
            exports.append(dest)
    return exports


def main() -> None:
    PUBLIC.mkdir(exist_ok=True)
    mapdl, mapdl_sources = static_cases()
    monitors, temperatures, fluent_sources = fluent_monitors()
    artifacts = [mapdl, monitors, temperatures, *cad_variants()]
    retry_work = BUILD / "r3_fl_glasses_40_serial_01"
    retry_final = BUILD / "r3_glasses_40_serial_result.json"
    retry = retry_final if retry_final.is_file() else retry_work / "progress.json"
    # Read once so the hash and published data refer to the same monitor block.
    raw = retry.read_bytes()
    snapshot = json.loads(raw)
    snapshot["source_sha256"] = sha256(raw).hexdigest()
    snapshot["captured_utc"] = datetime.now(UTC).isoformat()
    snapshot["snapshot_status"] = "FINAL_NATIVE_REPORT" if retry == retry_final else "IN_PROGRESS_MONITOR_SNAPSHOT"
    snapshot_path = PUBLIC / "fluent_glasses_40c_retry.json"
    write(snapshot_path, snapshot)
    artifacts.append(snapshot_path)
    write(PUBLIC / "index.sha256.json", {
        "mechanical_evidence": {path.relative_to(ROOT).as_posix(): sha(path) for path in artifacts},
        "source_data": {**mapdl_sources, **fluent_sources, retry.relative_to(ROOT).as_posix(): snapshot["source_sha256"]},
        "lab_archive_ledgers": ["r2_artifacts.sha256.json", "r3_artifacts.sha256.json"],
        "retained_locally": ["native solver databases", "computational meshes", "case and data files", "full transcripts"],
    })


if __name__ == "__main__":
    main()
