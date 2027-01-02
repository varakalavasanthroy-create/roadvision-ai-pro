"""Run all five checks. Any unmet criterion returns a nonzero status after saving evidence."""

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from pod.bench.loaded import loaded_packets
from pod.bench.loop import repeat_packets
from virtual_gates import (
    BADGE,
    gate1v_optics_heat,
    gate2v_pod_radio,
    gate3v_human_factors,
    gate4v_arai_track,
    gate5v_shadow_fleet,
)


def evaluate(
    out: Path, native: Path | None = None, *, fifo: bool = False, baseline: Path | None = None
) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=False)
    jitter = asyncio.run(repeat_packets(fifo=fifo))
    loaded = asyncio.run(loaded_packets(realtime=fifo))
    gates = {
        "1V": gate1v_optics_heat.run(),
        "2V": gate2v_pod_radio.run(native),
        "3V": gate3v_human_factors.run(),
        "4V": gate4v_arai_track.run(),
    }
    with (out / "shadow.jsonl").open("x", encoding="utf8", newline="\n") as log:
        gates["5V"] = gate5v_shadow_fleet.run(log, baseline=baseline)
    failed = [
        f"{gate}.{key}"
        for gate, item in gates.items()
        for key, ok in item["checks"].items()
        if not ok
    ]
    if jitter["over_10ms"] or jitter["max_ms"] >= 10:
        failed.append("link.max_ms")
    if (
        loaded["watchdog_expirations"]
        or loaded["max_observation_age_ms"] >= 150
        or max(loaded["max_ms"], loaded["event_max_ms"], loaded["timer_to_sink_max_ms"]) >= 10
        or not all(loaded[k] for k in ("inferences", "dropped", "visible", "inference_stalls"))
    ):
        failed.append("link.loaded")
    evidence = dict(badge=BADGE, failed=failed, link=jitter, loaded=loaded, gates=gates)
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
    parser.add_argument("--fifo", action="store_true", help="dedicated Linux bench only")
    parser.add_argument(
        "--baseline", type=Path, help="03bf707 shadow.jsonl for a paired comparison"
    )
    args = parser.parse_args()
    evidence = evaluate(args.out, args.native, fifo=args.fifo, baseline=args.baseline)
    print(json.dumps({k: evidence[k] for k in ("badge", "link", "loaded", "failed")}))
    for gate, item in evidence["gates"].items():
        print(gate, "PASS" if item["passed"] else "FAIL", item["badge"])
    return int(bool(evidence["failed"]))


if __name__ == "__main__":
    raise SystemExit(main())
