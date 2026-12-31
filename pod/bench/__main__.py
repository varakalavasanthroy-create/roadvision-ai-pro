"""Run an offline bench rehearsal by default. Live subcommands never enable assistance."""

import argparse
import asyncio
import json
import math
from typing import Any

from pod.bench import linux, sil
from pod.bench.platform_io import linux_host
from pod.bench.sensors import PHASE1_BENCH_PINMAP


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "probe", nargs="?", default="sil", choices=("sil", "serial", "sensors", "camera", "hailo")
    )
    parser.add_argument("--seconds", type=float, default=3)
    parser.add_argument("--data", default="/dev/ttyACM1")
    parser.add_argument("--cli", default="/dev/ttyACM0")
    parser.add_argument("--gnss", default="/dev/ttyAMA0")
    parser.add_argument("--baud", type=int, default=9600)
    parser.add_argument("--chip", default="/dev/gpiochip0")
    parser.add_argument("--video", default="/dev/video0")
    parser.add_argument("--test-chart", action="store_true")
    args = parser.parse_args()
    if args.probe != "sil" and not linux_host():
        parser.error("Live probes require Linux. Use the mock bench.")
    if not math.isfinite(args.seconds) or not 0.1 <= args.seconds <= 60:
        parser.error("choose a bounded acquisition interval")
    result: dict[str, Any]
    if args.probe == "sil":
        result = asyncio.run(sil.exercise())
    elif args.probe == "serial":
        result = linux.serial_probe(args.data, args.cli, args.gnss, args.baud, args.seconds)
    elif args.probe == "sensors":
        result = linux.pi_sensors(args.chip, args.seconds)
    elif args.probe == "camera":
        if not args.test_chart:
            parser.error("isolate camera and confirm --test-chart")
        result = linux.camera_probe(args.video)
    else:
        result = linux.hailo_probe()
    print(
        json.dumps(
            dict(
                probe=args.probe,
                PHASE1_BENCH_PINMAP=PHASE1_BENCH_PINMAP,
                assistance_enabled=False,
                status="PHYSICAL_GATE_OPEN",
                measurements=result,
            ),
            allow_nan=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
