"""Single fail-closed entry point for measured prequalification, including RL retraining."""

import argparse
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sim.rl_fusion_env import run
from sim.virtual_world.engine import regression
from virtual_gates import BADGE
from virtual_gates.__main__ import evaluate

GATES = ("1V", "2V", "3V", "4V", "5V")


def scoreboard(report: dict[str, Any], rl: dict[str, Any]) -> dict[str, Any]:
    gates = {k: {"passed": v["passed"], "badge": v["badge"]} for k, v in report["gates"].items()}
    isolated, loaded = report["link"], report["loaded"]
    failed = list(report["failed"])
    if set(gates) != set(GATES) or any(
        g["badge"] != BADGE or g["passed"] is not True for g in gates.values()
    ):
        failed.append("virtual gates")
    if isolated["count"] != 1000 or isolated["over_10ms"] or isolated["max_ms"] >= 10:
        failed.append("isolated")
    if (
        loaded["count"] != 250
        or loaded["timer_over_10ms"]
        or loaded["over_10ms"]
        or max(loaded["timer_to_sink_max_ms"], loaded["event_max_ms"], loaded["max_ms"]) >= 10
        or loaded["watchdog_expirations"]
        or loaded["max_observation_age_ms"] >= 150
    ):
        failed.append("loaded")
    if rl.get("passed") is not True:
        failed.append("shielded RL")
    return dict(
        badge=BADGE,
        gates=gates,
        passed=not failed,
        failed=failed,
        link=isolated,
        loaded=loaded,
        rl=rl,
        stage4="OPEN",
        hef="BLOCKED_SDK_UNAVAILABLE",
        release="PHYSICAL_GATE_OPEN",
    )


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("build/continuous-5gate"))
    p.add_argument("--native", type=Path)
    p.add_argument("--fifo", action="store_true", help="Opt in on a dedicated Linux bench only")
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    result: dict[str, Any]
    try:
        # Build in this invocation's output tree. Never pick up a stale or
        # missing hil_bridge from a previous job or the caller's environment.
        host = args.out.resolve() / "host"
        src = Path(__file__).resolve().parents[2] / "glasses/firmware_c"
        subprocess.run(
            ["cmake", "-S", str(src), "-B", str(host), "-DCMAKE_BUILD_TYPE=Release"], check=True
        )
        subprocess.run(
            ["cmake", "--build", str(host), "--config", "Release", "--parallel", "2"], check=True
        )
        subprocess.run(
            ["ctest", "--test-dir", str(host), "-C", "Release", "--output-on-failure"], check=True
        )
        if (host / "Release").is_dir():
            host = host / "Release"
        os.environ["ROADVISION_C_TEST_EXE"] = str(
            host / ("test_glasses_safety.exe" if os.name == "nt" else "test_glasses_safety")
        )
        evidence = evaluate(args.out / "virtual", args.native, fifo=args.fifo)
        try:
            rl = run(args.out / "rl")
        except Exception as exc:
            traceback.print_exc()
            rl = dict(passed=False, error=type(exc).__name__, detail=str(exc))
        result = scoreboard(evidence, rl)
        result["world"] = regression()
        if not result["world"]["passed"]:
            result["failed"].append("coupled world")
            result["passed"] = False
    except Exception as exc:
        traceback.print_exc()
        result = dict(
            badge=BADGE,
            passed=False,
            failed=[type(exc).__name__],
            detail=str(exc),
            release="PHYSICAL_GATE_OPEN",
        )
    print(json.dumps(result, allow_nan=False))
    (args.out / "scoreboard.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf8") as f:
            print("## Architecture C", "PASS" if result["passed"] else "FAIL", file=f)
            print(BADGE, file=f)
            for key in GATES:
                state = result.get("gates", {}).get(key, {}).get("passed")
                print("-", key, {True: "PASS", False: "FAIL", None: "UNAVAILABLE"}[state], file=f)
            if "link" in result:
                print("- Isolated max {:.3f} ms".format(result["link"]["max_ms"]), file=f)
                print(
                    "- Loaded timer max {:.3f} ms".format(result["loaded"]["timer_to_sink_max_ms"]),
                    file=f,
                )
                print("- Watchdog expirations", result["loaded"]["watchdog_expirations"], file=f)
                print("- Shielded policy", "PASS" if result["rl"]["passed"] else "FAIL", file=f)
            print("- Open for physical validation and Stage 4 solver evidence", file=f)
    return int(not result["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
