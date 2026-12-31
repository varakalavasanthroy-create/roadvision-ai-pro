"""Single fail-closed entry point for measured prequalification, including RL retraining."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sim.rl_fusion_env import run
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
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    evidence = evaluate(args.out / "virtual", args.native)
    try:
        rl = run(args.out / "rl")
    except Exception as exc:
        rl = dict(passed=False, error=type(exc).__name__, detail=str(exc))
    result = scoreboard(evidence, rl)
    print(json.dumps(result, allow_nan=False))
    (args.out / "scoreboard.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    return int(not result["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
