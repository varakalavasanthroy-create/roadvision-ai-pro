"""Regenerate and verify actual repository inputs without inventing the missing 17-file manifest."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from mechanical.ansys.run10e.common import OUT, ROOT, sha, write
from mechanical.ansys.thermal_cfd.generate_fluent_mesh import generate


def hashes(directory: Path) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for p in sorted(directory.iterdir()) if p.is_file()}


def prepare() -> dict[str, Any]:
    destination = ROOT / "build/run10/college"
    if not destination.exists():
        generate(destination)
    with TemporaryDirectory(prefix="roadvision_run10e_inputs_") as temporary:
        repeat = Path(temporary) / "repeat"
        generate(repeat)
        actual, expected = hashes(destination), hashes(repeat)
    assert actual == expected, "Existing local bundle differs from the deterministic generator"
    ref = "1935ffeb774149194699e8d08b7adc6890991ed8"
    handoff_path = "docs/RUN_10_COLLEGE_DESKTOP_CODEX_PROMPT.md"
    handoff = subprocess.check_output(["git", "show", f"{ref}:{handoff_path}"], cwd=ROOT)
    report = {
        "schema_version": 1, "status": "DETERMINISTIC_INPUTS_VERIFIED",
        "source_ref": ref, "handoff_path": handoff_path,
        "handoff_sha256": hashlib.sha256(handoff).hexdigest(),
        "generator_path": "mechanical/ansys/thermal_cfd/generate_fluent_mesh.py",
        "generator_sha256": sha(ROOT / "mechanical/ansys/thermal_cfd/generate_fluent_mesh.py"),
        "generated_directory_local_only": destination.relative_to(ROOT).as_posix(),
        "cells": 6528, "generated_files": len(actual), "matching_repeat_files": len(actual),
        "sha256_lf": actual,
        "original_17_file_bundle": {
            "status": "BLOCKED_MISSING_INPUT", "expected_files": 17, "verified_files": 0,
            "reason": f"Neither origin/main nor the supplied 1935ffe handoff contains that frozen manifest; {len(actual)} regenerated files are not a 17/17 verification",
        },
    }
    write(OUT / "inputs.sha256.json", report)
    return report


if __name__ == "__main__":
    print(json.dumps(prepare(), indent=2))
