"""Run all five checks. Any unmet criterion returns a nonzero status after saving evidence."""

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from pod.bench.loop import repeat_packets
from virtual_gates import (
    BADGE,
    gate1v_optics_heat,
    gate2v_pod_radio,
    gate3v_human_factors,
    gate4v_arai_track,
    gate5v_shadow_fleet,
)


def evaluate(out: Path, native: Path | None = None, *, fifo: bool = False) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=False)
    jitter = asyncio.run(repeat_packets(fifo=fifo))
    gates = {
        "1V": gate1v_optics_heat.run(),
        "2V": gate2v_pod_radio.run(native),
        "3V": gate3v_human_factors.run(),
        "4V": gate4v_arai_track.run(),
    }
    with (out / "shadow.jsonl").open("x", encoding="utf8", newline="\n") as log:
        gates["5V"] = gate5v_shadow_fleet.run(log)
    failed = [
        f"{gate}.{key}"
        for gate, item in gates.items()
        for key, ok in item["checks"].items()
        if not ok
    ]
    if jitter["over_10ms"] or jitter["max_ms"] >= 10:
        failed.append("link.max_ms")
    evidence = dict(badge=BADGE, failed=failed, link=jitter, gates=gates)
    (out / "metrics.json").write_text(
        json.dumps(evidence, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="fresh output directory")
    parser.add_argument(
        "--native", type=Path, help="optional Zephyr 4.5.1 RV_NATIVE_LINK executable"
    )
    parser.add_argument("--fifo", action="store_true", help="isolated Linux bench thread only")
    args = parser.parse_args()
    evidence = evaluate(args.out, args.native, fifo=args.fifo)
    print(json.dumps({k: evidence[k] for k in ("badge", "link", "failed")}))
    for gate, item in evidence["gates"].items():
        print(gate, "PASS" if item["passed"] else "FAIL", item["badge"])
    return int(bool(evidence["failed"]))


if __name__ == "__main__":
    raise SystemExit(main())
