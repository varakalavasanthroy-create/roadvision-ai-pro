"""Run the unfiltered verification suite and preserve every failing release gate."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import OUT, ROOT, sha, write


def main(work: Path, firmware: Path, output: Path = OUT / "verification.json") -> bool:
    work.mkdir(parents=True, exist_ok=False)
    environment = os.environ.copy()
    environment["ROADVISION_C_TEST_EXE"] = str(firmware / "test_glasses_safety.exe")
    assert (firmware / "test_glasses_safety.exe").is_file() and (firmware / "hil_bridge.exe").is_file()
    rules = firmware / "build.ninja"
    compile_flags = [line.split("=", 1)[1] for line in rules.read_text().splitlines() if line.strip().startswith("FLAGS =") and "-std=c11" in line]
    assert compile_flags and all(all(flag in line for flag in ("-Wall", "-Wextra", "-Werror", "-pedantic", "-UNDEBUG"))
                                 and line.rfind("-UNDEBUG") > line.rfind("-DNDEBUG") for line in compile_flags)
    ctest = Path(sys.executable).with_name("ctest.exe")
    commands = {
        "pytest": [sys.executable, "-m", "pytest", "-q", f"--junitxml={work / 'pytest.xml'}"],
        "ctest": [str(ctest), "--test-dir", str(firmware), "--output-on-failure"],
        "ruff": [sys.executable, "-m", "ruff", "check", "."],
        "mypy": [sys.executable, "-m", "mypy"],
        "license_firewall": [sys.executable, "scripts/check_license_firewall.py", "--strict"],
        "staged_artifacts": [sys.executable, "-m", "mechanical.ansys.run10e.audit"],
        "protected_sources": ["git", "diff", "--exit-code", "origin/main", "--", "docs/SRS_ARCHITECTURE_C.md",
                              "docs/ROADVISION_AI_PRO_MASTER_PLAN_V2.0.md", "scripts/check_license_firewall.py"],
        "git_diff_check": ["git", "diff", "--check"],
        "git_staged_diff_check": ["git", "diff", "--cached", "--check"],
    }
    results: dict[str, Any] = {}
    for name, command in commands.items():
        path = work / f"{name}.log"
        with path.open("w", encoding="utf8") as log:
            run = subprocess.run(command, cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT, check=False)
        results[name] = {"exit_code": run.returncode, "command": command,
                         "log_local_only": path.relative_to(ROOT).as_posix(), "sha256": sha(path)}
        print(name, run.returncode, flush=True)
    suites = ET.parse(work / "pytest.xml").getroot()
    failed = []
    skipped_tests = []
    total = errors = failures = skipped = 0
    for suite in suites:
        total += int(suite.attrib["tests"])
        errors += int(suite.attrib["errors"])
        failures += int(suite.attrib["failures"])
        skipped += int(suite.attrib["skipped"])
        for test in suite:
            if (skip := test.find("skipped")) is not None:
                skipped_tests.append({"test_id": f"{test.attrib['classname']}::{test.attrib['name']}",
                                      "reason": skip.attrib.get("message", skip.text or "")})
            if test.find("failure") is not None or test.find("error") is not None:
                failed.append(f"{test.attrib['classname']}::{test.attrib['name']}")
    results["pytest"]["counts"] = {"total": total, "passed": total-errors-failures-skipped,
                                    "failed": failures, "errors": errors, "skipped": skipped}
    results["pytest"]["failed_test_ids"] = failed
    results["pytest"]["skipped_tests"] = skipped_tests
    results["ctest"]["output"] = (work / "ctest.log").read_text()
    ctest_total = re.search(r"out of (\d+)", results["ctest"]["output"])
    ctest_failed = re.search(r"(\d+) tests failed", results["ctest"]["output"])
    assert ctest_total, "CTest summary counts are missing"
    failures_c = int(ctest_failed[1]) if ctest_failed else 0
    assert ctest_failed or "100% tests passed" in results["ctest"]["output"]
    results["ctest"]["counts"] = {"total": int(ctest_total[1]), "failed": failures_c,
                                     "passed": int(ctest_total[1])-failures_c}
    results["license_firewall"]["output"] = (work / "license_firewall.log").read_text()
    passed = all(r["exit_code"] == 0 for r in results.values())
    report = {"schema_version": 1, "status": "PASS" if passed else "FAIL",
              "completed_utc": datetime.now(UTC).isoformat(), "checks": results,
              "verified_git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
              "verified_origin_main": subprocess.check_output(["git", "rev-parse", "origin/main"], cwd=ROOT, text=True).strip(),
              "nonrelease_test_failures": [name for name in failed if not name.startswith("validation.virtual_lab.test_release_acceptance::")],
              "firmware": {"build_directory_local_only": firmware.relative_to(ROOT).as_posix(),
                           "strict_flags": "-Wall -Wextra -Werror -pedantic -UNDEBUG",
                           "cache_sha256": sha(firmware / "CMakeCache.txt"),
                           "build_rules_sha256": sha(rules), "assertions_enabled": True,
                           "checked_compile_rules": len(compile_flags),
                           "test_executable_sha256": sha(firmware / "test_glasses_safety.exe")}}
    write(output, report)
    print(json.dumps({"status": report["status"], "pytest": results["pytest"]["counts"], "failed_tests": failed}, indent=2))
    return passed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--firmware", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=OUT / "verification.json")
    arguments = parser.parse_args()
    raise SystemExit(0 if main(arguments.work.resolve(), arguments.firmware.resolve(), arguments.out.resolve()) else 1)
