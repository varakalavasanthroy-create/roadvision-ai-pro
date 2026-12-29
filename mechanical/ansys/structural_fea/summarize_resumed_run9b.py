"""Export native coupon and nonlinear assembly evidence, preserving design misses."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
from importlib import import_module
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[2]
OUT = ROOT / "outputs"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def transcript_info(path: Path, source: Path) -> dict[str, Any]:
    text = path.read_text(errors="replace")
    error = re.search(r"NUMBER OF ERROR\s+MESSAGES ENCOUNTERED=\s*(\d+)", text)
    warning = re.search(r"NUMBER OF WARNING MESSAGES ENCOUNTERED=\s*(\d+)", text)
    version = re.search(r"Release: (.*?)\s+Platform: WINDOWS x64", text)
    if not error or int(error[1]) or not warning or int(warning[1]) or "RUN COMPLETED" not in text:
        raise ValueError(f"Incomplete or nonclean native transcript: {path}")
    return {
        "status": "NATIVE_SOLVER_PASS", "error_count": 0, "warning_count": 0,
        "exit_code": 0, "version": version[1].strip() if version else None,
        "input_sha256": sha(source), "transcript_sha256": sha(path),
        "transcript_local_only": path.relative_to(REPO).as_posix(),
        "license_product": "Ansys Mechanical Enterprise Academic Research",
    }


def numeric_rows(path: Path, fields: list[str]) -> list[dict[str, float]]:
    with path.open(newline="", encoding="ascii") as handle:
        return [dict(zip(fields, map(float, row), strict=True)) for row in csv.reader(handle)]


def export_csv(path: Path, rows: list[dict[str, float]]) -> None:
    with path.open("w", newline="", encoding="ascii") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main(coupon: Path, assembly: Path) -> None:
    previous = OUT / "prior_tracked_run9b"
    if not previous.exists():
        previous.mkdir()
        for path in OUT.iterdir():
            if path.is_file() and path.suffix in {".json", ".csv", ".png"}:
                shutil.copyfile(path, previous / path.name)
    report = json.loads((OUT / "mapdl_fea_summary.json").read_text("utf8"))
    runs = {
        key: transcript_info(coupon / f"{name}.out", coupon.parent.parent / "structural_fea" / f"{name}.mac")
        for key, name in (("glasses", "glasses_frame_fit_apdl"), ("mount", "pod_mount_120kmh_apdl"))
    }
    fit = numeric_rows(coupon / "fit_metrics.csv", [
        "head_width_mm", "clamp_n", "nose_pad_pa", "peak_vm_pa", "peak_deflection_m",
    ])
    mount = numeric_rows(coupon / "mount_metrics.csv", [
        "case_id", "path_id", "peak_vm_pa", "peak_deflection_m", "drag_n", "axial_n",
    ])
    if len(fit) != 3 or len(mount) != 6:
        raise ValueError("Incomplete native coupon table")
    native_input = assembly / "input.mac"
    source = ROOT / "pod_mount_120kmh_full_assembly.mac"
    canonical = native_input.read_bytes().replace(b"\r\n", b"\n")
    if source.read_bytes().replace(b"\r\n", b"\n") != canonical:
        raise ValueError("Current assembly source differs from the retained executed input")
    assembly_run = transcript_info(assembly / "assembly.out", native_input)
    assembly_run["input_sha256_lf"] = hashlib.sha256(canonical).hexdigest()
    assembly_run["input_hash_convention"] = "input_sha256 hashes executed bytes; input_sha256_lf is portable source comparison"
    snapshot = ROOT / "inputs/run9b_revision2_executed.mac"
    snapshot.parent.mkdir(exist_ok=True)
    if snapshot.exists() and snapshot.read_bytes() != native_input.read_bytes():
        raise ValueError("Refusing to overwrite the retained revision 2 executed input")
    if not snapshot.exists():
        shutil.copyfile(native_input, snapshot)
    assembly_run["input_snapshot"] = snapshot.relative_to(REPO).as_posix()
    with (assembly / "assembly_fos.csv").open(newline="", encoding="ascii") as handle:
        rows = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(handle)]
    if len(rows) != 10 or {(r["step"], r["mat"]) for r in rows} != {
        (float(s), float(m)) for s in (1, 2) for m in range(1, 6)
    }:
        raise ValueError("Both independent assembly load paths and all five materials are required")
    if any(r["peak_vm_pa"] <= 0 or r["fos"] <= 0 for r in rows):
        raise ValueError("Invalid native stress or FoS")
    worst = min(rows, key=lambda r: r["fos"])
    report["runs"] = runs
    report["software_version"] = runs["glasses"]["version"]
    report["requirements_status"] = "OPEN_MODEL_SCOPE"
    report["native_execution_scope"] = (
        "TR90 beam, isolated lugs, and ideal bonded nonlinear pod/mount/strap assembly surrogate"
    )
    report["stress_recovery"] = {
        "coupon": "Maximum nodal averaged equivalent stress; not mesh-converged",
        "assembly": "Maximum element-node equivalent stress, ETABLE S EQV MAX",
    }
    report["glasses"].update({
        "head_widths_mm": [r["head_width_mm"] for r in fit],
        "max_clamp_force_n_per_temple": max(r["clamp_n"] for r in fit),
        "tr90_peak_von_mises_pa": max(r["peak_vm_pa"] for r in fit),
        "peak_deflection_m": max(r["peak_deflection_m"] for r in fit),
        "first_unloaded_coupon_mode_hz": float((coupon / "fit_modal.csv").read_text().strip()),
        "full_assembly_first_mode_hz": None,
        "cases": fit,
    })
    report["mount"].update({
        "cases": mount, "factor_of_safety_min": worst["fos"],
        "factor_of_safety_basis": "Ideal bonded assembly with provisional source-deck allowables",
        "no_permanent_deformation_verified": None,
        "retention_strength_screen_pass": worst["fos"] >= 2,
    })
    report["assembly"] = {
        **assembly_run,
        "geometry": "4 mm structured shared-node surrogate; ideal bonded joints and taut steel strap",
        "design_revision": 2,
        "strap_section_mm": [4, 16], "load_spreader_mm": [24, 32, 4],
        "loads_or_material_allowables_relaxed": False,
        "geometric_nonlinearity": True,
        "plastic_material_model": False,
        "steps": {"1": "primary key/base only with bolt contraction preload",
                  "2": "released primary base, secondary strap only, no bolt preload"},
        "loads": "120 km/h aero plus equivalent-static 3-sigma road vibration",
        "screening_acceptance": "FAIL_FOS_BELOW_2" if worst["fos"] < 2 else "SCREENING_PASS",
        "factor_of_safety_min": worst["fos"], "governing": worst, "cases": rows,
        "failed_materials": [r for r in rows if r["fos"] < 2],
        "material_names": {"1": "AZ91D key", "2": "TR90 pad", "3": "ASA shell",
                           "4": "304 steel strap", "5": "304 steel bolt equivalents"},
        "material_allowables_qualification": "PHYSICAL_GATE_OPEN",
    }
    report["limitations"] = [
        "Full glasses assembly, AZ91D brow stress and complete-assembly modal response remain absent.",
        "Fit result is a linear 120 mm TR90 cantilever reaching 13 mm imposed displacement.",
        "Assembly uses geometric nonlinearity with elastic materials and ideal shared-node bonding.",
        "Joint slip, opening, fastener proof, tether slack and material plasticity are not modeled.",
        "Yield/ultimate screening values in the source deck are provisional, not certified lot minima.",
        "Revision 2 passes FoS >= 2 in this surrogate; complete retention qualification remains open.",
        "Road PSD, transmissibility and impact stop assumptions remain unqualified.",
        "No solver result establishes zero plastic strain or permanent set in hardware.",
    ]
    export_csv(OUT / "mapdl_fit_metrics.csv", fit)
    export_csv(OUT / "mapdl_mount_metrics.csv", mount)
    export_csv(OUT / "mapdl_assembly_fos.csv", rows)
    for source, target in (
        (coupon / "glasses_frame_fit_apdl000.png", OUT / "glasses_von_mises.png"),
        (coupon / "pod_mount_120kmh_apdl000.png", OUT / "pod_mount_120kmh_stress.png"),
        (assembly / "assembly001.png", OUT / "pod_mount_120kmh_assembly_stress.png"),
    ):
        shutil.copyfile(source, target)
    import_module("matplotlib").use("Agg")
    plt = import_module("matplotlib.pyplot")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for step, ax in enumerate(axes, 1):
        cases = [r for r in rows if r["step"] == step]
        vals = [r["fos"] for r in cases]
        bars = ax.bar(["AZ91D key", "TR90 pad", "ASA shell", "Steel strap", "Steel bolts"], vals,
                      color=["#b91c1c" if v < 2 else "#0f766e" for v in vals])
        ax.set_yscale("log")
        ax.set_ylim(0.8, 300)
        ax.axhline(2, color="#b91c1c", linestyle="--", label="Required FoS >= 2")
        ax.set_title("Primary path" if step == 1 else "Secondary strap only")
        ax.tick_params(axis="x", labelrotation=32)
        ax.bar_label(bars, labels=[f"{v:.3f}" for v in vals], padding=3, fontsize=8)
        ax.grid(axis="y", alpha=0.2)
    axes[0].set_ylabel("Yield-based screening factor of safety")
    axes[1].legend(loc="upper left", fontsize=8)
    fig.suptitle("MAPDL 2026 R1: ideal bonded assembly, provisional material allowables")
    fig.tight_layout()
    fig.savefig(OUT / "pod_mount_120kmh_fos.png", dpi=150)
    plt.close(fig)
    names = ["mapdl_fit_metrics.csv", "mapdl_mount_metrics.csv", "mapdl_assembly_fos.csv",
             "glasses_von_mises.png", "pod_mount_120kmh_stress.png",
             "pod_mount_120kmh_assembly_stress.png", "pod_mount_120kmh_fos.png"]
    report["artifacts_sha256"] = {name: sha(OUT / name) for name in names}
    (OUT / "mapdl_fea_summary.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8",
    )
    print(json.dumps(report["assembly"], indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coupon-dir", type=Path, required=True)
    parser.add_argument("--assembly-dir", type=Path, required=True)
    args = parser.parse_args()
    main(args.coupon_dir.resolve(), args.assembly_dir.resolve())
