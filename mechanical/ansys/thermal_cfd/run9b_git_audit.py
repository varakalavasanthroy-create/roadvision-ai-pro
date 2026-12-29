"""Enforce Run 9B ownership and lightweight-only staged artifacts."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import subprocess
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[3]
DIRECTORIES = (
    "mechanical/ansys/thermal_cfd/", "mechanical/ansys/structural_fea/",
    "mechanical/cad/fusion360/",
)
EXACT_FILES = {
    "mechanical/ansys/college_desktop_solver_inventory.json",
    "docs/RUN_9B_COLLEGE_ANSYS_FUSION.md", "tests/test_run9b_college_solvers.py",
}
# The user explicitly authorized fixing the seven integration failures after
# revision 2. This narrow extension keeps every architecture/policy source locked.
INTEGRATION_FILES = {
    "validation/virtual_lab/solver_acceptance.py",
    "validation/virtual_lab/test_release_acceptance.py",
    "validation/virtual_lab/cross_solver_correlation.py",
    "tests/test_cross_solver_correlation.py",
    "docs/RUN_9_COMBINED_VIRTUAL_SIGN_OFF.md",
    "docs/evidence_register_v2.json", "docs/RTM_V2.csv",
}
HFSS_DIRECTORY = "mechanical/ansys/rf_hfss_openems/"
LIGHTWEIGHT = {".py", ".c", ".mac", ".jou", ".yaml", ".json", ".csv", ".png", ".step", ".md"}
EVIDENCE = (
    "mechanical/ansys/thermal_cfd/outputs/fluent_thermal_summary.json",
    "mechanical/ansys/structural_fea/outputs/mapdl_fea_summary.json",
    "mechanical/cad/fusion360/outputs/spaceclaim_mass_cog_report.json",
)


def path_is_owned(name: str) -> bool:
    if name in EXACT_FILES or name in INTEGRATION_FILES or name.startswith(DIRECTORIES):
        return True
    if name.startswith(HFSS_DIRECTORY):
        leaf = PurePosixPath(name).name
        return leaf.startswith("hfss_") or name == HFSS_DIRECTORY + ".gitignore"
    return False


def audit_entry(name: str, size: int) -> list[str]:
    errors = []
    path = PurePosixPath(name)
    if not path_is_owned(name):
        errors.append(f"Outside Run 9B ownership: {name}")
    if size > 50_000_000:
        errors.append(f"Exceeds 50 MB: {name}")
    if path.suffix.lower() == ".step" and size >= 10_000_000:
        errors.append(f"STEP must be strictly below 10 MB: {name}")
    if path.suffix.lower() not in LIGHTWEIGHT and path.name not in {".gitignore", ".gitattributes"}:
        errors.append(f"Not a permitted compact deliverable: {name}")
    if any(p.lower().endswith(".aedtresults") for p in path.parts) or (
        path.suffix.lower().startswith((".cas", ".dat"))
        or path.suffix.lower() in {".rst", ".db", ".aedt", ".aedtz", ".h5", ".hdf5", ".msh"}
        or any(s.lower().startswith((".cas", ".dat")) for s in path.suffixes)
    ):
        errors.append(f"Native solver binary or mesh prohibited: {name}")
    return errors


def traceability_errors(
    register_before: dict[str, object], register_after: dict[str, object],
    matrix_before: list[dict[str, str]], matrix_after: list[dict[str, str]],
) -> list[str]:
    errors = []
    if ({k: v for k, v in register_before.items() if k != "run9_virtual"}
            != {k: v for k, v in register_after.items() if k != "run9_virtual"}):
        errors.append("Run 8/source locks outside run9_virtual were changed")
    if len(matrix_before) != len(matrix_after):
        return [*errors, "Requirement matrix row coverage changed"]
    for before, after in zip(matrix_before, matrix_after, strict=True):
        if before.keys() != after.keys():
            errors.append("Requirement matrix schema changed")
            continue
        for key, original in before.items():
            updated = after[key]
            if key in {"verification_method", "evidence_type", "status"}:
                original, updated = [v.split(" / Run 9 · ")[0] for v in (original, updated)]
            if original != updated:
                errors.append(f"Protected requirement content changed: {before.get('req_id')} {key}")
    return errors


def main() -> int:
    names = subprocess.check_output(
        ["git", "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR"], cwd=ROOT,
    ).decode("utf8").split("\0")
    errors: list[str] = []
    entries = []
    maximum = 0
    for name in filter(None, names):
        size = int(subprocess.check_output(["git", "cat-file", "-s", f":{name}"], cwd=ROOT))
        entries.append({"path": name, "bytes": size})
        maximum = max(maximum, size)
        errors.extend(audit_entry(name, size))
    changed = subprocess.check_output(
        ["git", "diff", "--name-only", "origin/main"], cwd=ROOT, text=True,
    ).splitlines()
    errors.extend(f"Protected/unowned content changed: {name}" for name in changed if not path_is_owned(name))
    register_name, matrix_name = "docs/evidence_register_v2.json", "docs/RTM_V2.csv"
    original_register = json.loads(subprocess.check_output(["git", "show", f"origin/main:{register_name}"], cwd=ROOT))
    original_matrix = subprocess.check_output(["git", "show", f"origin/main:{matrix_name}"], cwd=ROOT).decode("utf8")
    errors.extend(traceability_errors(
        original_register, json.loads((ROOT / register_name).read_text("utf8")),
        list(csv.DictReader(io.StringIO(original_matrix))),
        list(csv.DictReader((ROOT / matrix_name).read_text("utf8").splitlines())),
    ))
    # Hash the actual Git index, catching Windows CRLF conversion before a push.
    indexed = set(subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode("utf8").split("\0"))
    verified = 0
    executed_inputs = 0
    for name in EVIDENCE:
        if name not in indexed:
            continue
        data = json.loads(subprocess.check_output(["git", "show", f":{name}"], cwd=ROOT))
        if name.endswith("mapdl_fea_summary.json") and "input_snapshot" in data["assembly"]:
            native = data["assembly"]
            snapshot = native["input_snapshot"]
            if snapshot not in indexed:
                errors.append("Executed MAPDL input snapshot missing from index")
            else:
                blob = subprocess.check_output(["git", "show", f":{snapshot}"], cwd=ROOT)
                if (hashlib.sha256(blob).hexdigest() != native["input_sha256"]
                        or hashlib.sha256(blob.replace(b"\r\n", b"\n")).hexdigest() != native["input_sha256_lf"]):
                    errors.append("Executed MAPDL input snapshot SHA-256 mismatch")
                else:
                    executed_inputs += 1
        for artifact, expected in data.get("artifacts_sha256", {}).items():
            relative = (PurePosixPath(name).parent / artifact).as_posix()
            if relative not in indexed:
                errors.append(f"Evidence artifact missing from Git index: {relative}")
                continue
            blob = subprocess.check_output(["git", "show", f":{relative}"], cwd=ROOT)
            if hashlib.sha256(blob).hexdigest() != expected:
                errors.append(f"Indexed evidence SHA-256 mismatch: {relative}")
            else:
                verified += 1
    print(json.dumps({"status": "FAIL" if errors else "PASS", "staged_count": len(entries),
                      "max_staged_bytes": maximum,
                      "indexed_evidence_hashes_verified": verified,
                      "indexed_executed_inputs_verified": executed_inputs,
                      "traceability_source_locks_preserved": not any("requirement" in e.lower() or "source locks" in e.lower() for e in errors),
                      "errors": errors, "entries": entries}, indent=2))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
