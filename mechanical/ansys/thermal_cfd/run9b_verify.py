"""Run repository verification and retain failures in a compact, honest exit report."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "outputs"


def main(work: Path) -> int:
    work.mkdir(parents=True, exist_ok=False)
    env = os.environ.copy()
    host = ROOT / "mechanical/ansys/structural_fea/outputs/host_build/test_glasses_safety.exe"
    if not host.is_file():
        raise FileNotFoundError("Build the unchanged native C host fixture before full pytest")
    env["ROADVISION_C_TEST_EXE"] = str(host)
    junit = work / "pytest.xml"
    commands = {
        "pytest": [sys.executable, "-m", "pytest", "-q", "--tb=short", f"--junitxml={junit}"],
        "ruff": [sys.executable, "-m", "ruff", "check", "."],
        "mypy": [sys.executable, "-m", "mypy", "--exclude-gitignore"],
        "license_firewall": [sys.executable, "scripts/check_license_firewall.py", "--strict"],
        "diff_check": ["git", "diff", "--check"],
        "ownership_and_staged_artifacts": [sys.executable, "-m", "mechanical.ansys.thermal_cfd.run9b_git_audit"],
    }
    checks: dict[str, Any] = {}
    for name, command in commands.items():
        print(f"Running {name}", flush=True)
        result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True,
                                encoding="utf8", errors="replace", check=False)
        text = result.stdout + result.stderr
        (work / f"{name}.log").write_text(text, encoding="utf8")
        checks[name] = {"command": command, "exit_code": result.returncode,
                        "status": "PASS" if not result.returncode else "FAIL",
                        "log_local_only": (work / f"{name}.log").relative_to(ROOT).as_posix()}
        if name == "pytest":
            tree = ET.parse(junit)
            tests = tree.findall(".//testcase")
            failed = [t for t in tests if t.find("failure") is not None or t.find("error") is not None]
            skipped = [t for t in tests if t.find("skipped") is not None]
            checks[name].update({
                "passed": len(tests) - len(failed) - len(skipped), "failed": len(failed),
                "skipped": len(skipped),
                "failures": [f"{t.get('classname')}::{t.get('name')}" for t in failed],
                "run9b_contracts_passed": sum("test_run9b_college_solvers" in t.get("classname", "")
                                              and t not in failed for t in tests),
            })
        elif name == "ownership_and_staged_artifacts":
            checks[name]["audit"] = json.loads(result.stdout)
        else:
            checks[name]["output"] = text.strip()[-5000:]
        print(f"{name}: {checks[name]['status']}", flush=True)
    report = {
        "schema_version": 1, "design_revision": 2,
        "overall_status": "TARGETED_MODELS_PASS_RELEASE_AND_INTEGRATION_OPEN",
        "branch": subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip(),
        "checks": checks, "native_C_fixture": str(host),
        "mypy_scope": "Project source; ignored generated IronPython/SDK work directories excluded",
        "physical_gates": {k: "PHYSICAL_GATE_OPEN" for k in ("hardware", "EMC", "optical_lab", "BIS_WPC")},
    }
    (OUT / "run9b_verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps({k: {f: v[f] for f in ("status", "exit_code", "passed", "failed") if f in v}
                      for k, v in checks.items()}, indent=2))
    return int(any(check["exit_code"] for check in checks.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(main(args.work.resolve()))
