"""Run 10E paths, hashes and exact local executable metadata."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "outputs"
INSTALL = Path(r"C:\Program Files\ANSYS Inc\v261")
EXES = {
    "spaceclaim": INSTALL / "scdm/SpaceClaim.exe",
    "workbench": INSTALL / "Framework/bin/Win64/RunWB2.exe",
    "fluent": INSTALL / "fluent/ntbin/win64/fluent.exe",
    "mapdl": INSTALL / "ansys/bin/winx64/ANSYS261.exe",
}
PHYSICAL = {key: "PHYSICAL_GATE_OPEN" for key in (
    "Stage 1.5", "Stage 4.5", "Stage 7.5", "Stage 8/8.5", "Stage 9", "G1-G5", "GOV-01",
    "Stage 8", "Stage 8.5", "G1", "G2", "G3", "G4", "G5",
    "Stage 12 BIS/WPC", "hardware", "EMC", "optical_lab", "BIS_WPC",
)}


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n")


def version(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"installed": False, "executable": str(path), "blocker": "Executable not found"}
    escaped = str(path).replace("'", "''")
    text = subprocess.check_output([
        "powershell", "-NoProfile", "-Command",
        f"(Get-Item -LiteralPath '{escaped}').VersionInfo | "
        "Select-Object FileName,ProductName,ProductVersion,FileVersion | ConvertTo-Json",
    ], text=True)
    return {"installed": True, "executable": str(path), "executable_sha256": sha(path), **json.loads(text)}


def inventory() -> dict[str, Any]:
    bundle = ROOT / "build/run10/college"
    manifests = list(bundle.glob("*manifest*.json")) if bundle.exists() else []
    # Do not regenerate a manifest and claim it verifies an unavailable frozen bundle.
    bundle_report: dict[str, Any] = {
        "path": str(bundle), "status": "BLOCKED_MISSING_INPUT", "expected_files": 17,
        "verified_files": 0, "blocker": "Frozen college bundle/manifest absent from latest origin/main and this checkout",
    }
    if manifests:
        bundle_report["manifest_candidates"] = [str(p) for p in manifests]
        bundle_report["blocker"] = "Manifest found; validate its schema and every original hash before promotion"
    data = {
        "schema_version": 1, "probed_utc": datetime.now(UTC).isoformat(),
        "base_origin_main": subprocess.check_output(["git", "rev-parse", "origin/main"], cwd=ROOT, text=True).strip(),
        "branch": subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip(),
        "software": {name: version(path) for name, path in EXES.items()},
        "hfss": {"status": "BLOCKED_SOLVER_UNAVAILABLE", "executables_found": [],
                 "reason": "No ansysedt.exe in the installed ANSYS v261 tree; prior ANSYS/AnsysEM roots also absent"},
        "frozen_bundle": bundle_report, "physical_gates": PHYSICAL,
        "thermal_limits": {"frozen_architecture_c": 41.0, "requested_run10e_comparison": 41.1,
                           "uncertainty_c": .30, "ambient_c": 38},
    }
    write(OUT / "inventory.json", data)
    return data


if __name__ == "__main__":
    print(json.dumps(inventory(), indent=2))
