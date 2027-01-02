"""Fail closed on unrelated edits and heavy native artifacts staged for Run 10E."""

from __future__ import annotations

import json
import subprocess
from pathlib import PurePosixPath

from mechanical.ansys.run10e.common import ROOT

FILES = {
    "docs/RUN_10E_COLLEGE_WORKBENCH_VERIFICATION.md", "tests/test_run10e_workbench.py",
    "tests/test_run9b_college_solvers.py", "validation/virtual_lab/legacy_run9b_reports.py",
    "validation/virtual_lab/test_release_acceptance.py", "pyproject.toml",
}


def audit_entry(name: str, size: int) -> list[str]:
    path = PurePosixPath(name)
    lower = name.lower()
    errors: list[str] = []
    if name not in FILES and not name.startswith(("mechanical/ansys/run10e/", "mechanical/cad/spaceclaim/")):
        errors.append("Outside Run 10E ownership")
    if path.name not in {".gitignore", ".gitattributes"} and path.suffix.lower() not in {
        ".py", ".mac", ".jou", ".ps1", ".c", ".h", ".json", ".csv", ".png", ".step", ".stp",
        ".scscript", ".yaml", ".yml", ".md", ".toml", ".tmpl",
    }:
        errors.append("Only source, lightweight summaries and compact STEP exports may be committed")
    if size > 50_000_000:
        errors.append("File exceeds 50 MB")
    if path.suffix.lower() in {".step", ".stp"} and size >= 10_000_000:
        errors.append("STEP must be smaller than 10 MB")
    if any(token.startswith(("openems_", ".aedtresults")) or token.endswith(".aedtresults")
           for token in lower.split("/")):
        errors.append("OpenEMS/native result tree is protected")
    if any(path.match(pattern) for pattern in ("*.cas*", "*.dat*", "*.rst*", "*.db", "*.msh*", "*.scdoc*")):
        errors.append("Native solver binary/mesh must remain local and ignored")
    if path.suffix.lower() in {".exe", ".dll", ".pyd", ".lib", ".aedt", ".wbpj", ".mechdat", ".mechdb",
                              ".rdsp", ".mode", ".full", ".emat", ".esav", ".mlv"}:
        errors.append("Native binary/project must remain local and ignored")
    return errors


def audit_staged() -> dict[str, object]:
    names = subprocess.check_output(["git", "diff", "--cached", "--name-only", "-z"], cwd=ROOT).decode().split("\0")
    entries = []
    errors: list[str] = []
    largest = 0
    for name in filter(None, names):
        size = int(subprocess.check_output(["git", "cat-file", "-s", f":{name}"], cwd=ROOT))
        largest = max(largest, size)
        problems = audit_entry(name, size)
        entries.append({"path": name, "bytes": size})
        errors.extend(f"{name}: {message}" for message in problems)
    assert entries, "No staged Run 10E files to audit"
    assert not errors, "\n".join(errors)
    return {"status": "PASS", "staged_files": len(entries),
            "largest_staged_bytes": largest, "entries": entries}


if __name__ == "__main__":
    print(json.dumps(audit_staged(), indent=2))
