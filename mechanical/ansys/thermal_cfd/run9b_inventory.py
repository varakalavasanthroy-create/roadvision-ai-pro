"""Reproducible desktop preflight; absence never becomes solver verification."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
ANSYS_ROOT = Path(r"C:\Program Files\ANSYS Inc\v261")
FUSION_ROOT = Path.home() / "AppData/Local/Autodesk/webdeploy/production"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf8")


def file_version(path: Path) -> str | None:
    if not path.is_file():
        return None
    escaped = str(path).replace("'", "''")
    result = subprocess.run([
        "powershell", "-NoProfile", "-Command",
        f"(Get-Item -LiteralPath '{escaped}').VersionInfo.ProductVersion",
    ], capture_output=True, text=True, check=True)
    return result.stdout.strip() or None


def verify_bundle() -> dict[str, Any]:
    bundle = ROOT / "mechanical/ansys/thermal_cfd/outputs/desktop_run9b"
    manifest = bundle / "manifest.json"
    if not manifest.exists():
        return {"status": "NOT_PREPARED"}
    records = json.loads(manifest.read_text("utf8"))["files"]
    checks = {
        name: {"expected_sha256": expected, "actual_sha256": digest(bundle / name),
               "match": digest(bundle / name) == expected}
        for name, expected in records.items()
    }
    result: dict[str, Any] = {
        "status": "INPUT_HASH_VERIFIED" if all(r["match"] for r in checks.values()) else "FAIL",
        "manifest_sha256": digest(manifest), "file_count": len(checks), "checks": checks,
        "bundle_local_path": str(bundle),
        "basis": "Locally regenerated bundle from the current GitHub main checkout",
    }
    dump(ROOT / "mechanical/ansys/thermal_cfd/outputs/run9b_manifest_verification.json", result)
    return {key: value for key, value in result.items() if key != "checks"}


def main() -> None:
    fluent = ANSYS_ROOT / "fluent/ntbin/win64/fluent.exe"
    mapdl = ANSYS_ROOT / "ansys/bin/winx64/ANSYS261.exe"
    fusion = sorted(FUSION_ROOT.glob("*/Fusion360.exe"))
    spaceclaim = ANSYS_ROOT / "scdm/SpaceClaim.exe"
    search_roots = [
        Path("C:/Program Files/ANSYS Inc"), Path("C:/Program Files (x86)/AnsysEM"),
        Path("C:/Program Files/AnsysEM"), Path("D:/Ansys"),
    ]
    hfss = [p for root in search_roots if root.exists() for p in root.rglob("ansysedt.exe")]
    summary_path = ROOT / "mechanical/ansys/structural_fea/outputs/mapdl_fea_summary.json"
    native = json.loads(summary_path.read_text("utf8")) if summary_path.exists() else {}
    thermal_path = ROOT / "mechanical/ansys/thermal_cfd/outputs/fluent_thermal_summary.json"
    thermal = json.loads(thermal_path.read_text("utf8")) if thermal_path.exists() else {}
    fusion_path = ROOT / "mechanical/cad/fusion360/outputs/fusion360_mass_cog_report.json"
    fusion_evidence = json.loads(fusion_path.read_text("utf8")) if fusion_path.exists() else {}
    cad_path = ROOT / "mechanical/cad/fusion360/outputs/spaceclaim_mass_cog_report.json"
    cad_evidence = json.loads(cad_path.read_text("utf8")) if cad_path.exists() else {}
    inventory: dict[str, Any] = {
        "schema_version": 1,
        "probed_utc": datetime.now(UTC).isoformat(),
        "repository": "https://github.com/varakalavasanthroy-create/roadvision-ai-pro.git",
        "branch": subprocess.check_output(
            ["git", "branch", "--show-current"], cwd=ROOT, text=True,
        ).strip(),
        "base_origin_main_commit": subprocess.check_output(
            ["git", "rev-parse", "origin/main"], cwd=ROOT, text=True,
        ).strip(),
        "software": {
            "fluent": {
                "installed": fluent.is_file(), "executable": str(fluent),
                "version": file_version(fluent),
                "build": (ANSYS_ROOT / "fluent/FLUENT.Build.win64").read_text().splitlines()[0],
                "run_status": thermal.get("status", "NOT_RUN"),
                "requirements_status": thermal.get("requirements_status", "OPEN"),
                "input_status": "Repository mesh generator and material/UDF configuration available",
                "legacy_cas_h5_required": False,
            },
            "mapdl": {
                "installed": mapdl.is_file(), "executable": str(mapdl),
                "version": native.get("software_version"),
                "run_status": native.get("status", "NOT_RUN"),
                "requirements_status": native.get("requirements_status", "NOT_RUN"),
                "license_product": "Ansys Mechanical Enterprise Academic Research",
            },
            "hfss": {
                "installed": bool(hfss), "executables": [str(p) for p in hfss],
                "version": file_version(hfss[0]) if hfss else None,
                "searched_roots": [str(r) for r in search_roots],
                "run_status": "BLOCKED_SOLVER_UNAVAILABLE" if not hfss else "NOT_RUN",
                "reason": "No AEDT executable found; fluid/structures media is not HFSS",
            },
            "fusion360": {
                "installed": bool(fusion), "executables": [str(p) for p in fusion],
                "version": file_version(fusion[0]) if fusion else None,
                "run_status": fusion_evidence.get("status", "NOT_RUN"),
                "reason": "User confirmed Autodesk sign-in unavailable; no design workspace available",
                "active_workflow": False,
                "replacement": "SpaceClaim, explicitly requested by user",
            },
            "spaceclaim": {
                "installed": spaceclaim.is_file(), "executable": str(spaceclaim),
                "version": file_version(spaceclaim), "active_workflow": True,
                "run_status": cad_evidence.get("status", "NOT_RUN"),
                "requirements_status": cad_evidence.get("requirements_status", "OPEN"),
                "native_identification": cad_evidence.get("software_version"),
            },
        },
        "ansys_environment_roots": {
            key: {"path": value, "exists": Path(value).exists()}
            for key, value in os.environ.items() if key.startswith(("AWP_ROOT", "ANSYS"))
            and key.endswith(("_DIR", "251", "261"))
        },
        "physical_gates": {
            key: "PHYSICAL_GATE_OPEN" for key in ("hardware", "EMC", "optical_lab", "BIS_WPC")
        },
        "input_bundle_verification": verify_bundle(),
    }
    dump(ROOT / "mechanical/ansys/college_desktop_solver_inventory.json", inventory)
    print(json.dumps(inventory, indent=2))


if __name__ == "__main__":
    main()
