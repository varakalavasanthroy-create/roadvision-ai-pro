"""Phase 1 isolated self-test. A live probe never starts RF, heats a sensor or sends alerts."""

import argparse
import asyncio
import json
import math
import socket
import stat
from pathlib import Path
from typing import Any

from pod.bench import linux, sil
from pod.bench.companion import blank_latency
from pod.bench.edge import RT, YOLO, detect, hef, onnx, synthetic_export, uvc
from pod.bench.loop import closed_loop
from pod.bench.platform_io import linux_host
from pod.bench.radar import ethernet_frames
from pod.bench.rl_policy import load as load_policy
from protocol.link_transport import Session
from scripts.hardware.validate_pinmux import load, serial_paths


def provision(path: Path) -> Session:
    if path.is_symlink() or not path.is_file() or stat.S_IMODE(path.stat().st_mode) not in (0o400, 0o600):
        raise ValueError("require private mode 0400 or 0600 session file")
    data = json.loads(path.read_bytes())
    return Session(data["session_id"], bytes.fromhex(data["key"]))


async def live(a: argparse.Namespace) -> dict[str, Any]:
    cfg = load()
    checks: dict[str, Any] = {}
    failures = []

    def record(name: str, ok: bool) -> None:
        if not ok:
            failures.append(name)

    try:
        sensors = linux.pi_sensors(a.chip, a.seconds)
        checks["sensors"] = sensors
        checks["i2c_response"] = list(cfg["i2c1"])
        record(
            "imu",
            len(sensors["imu_hz"]) == 2
            and all(190 <= hz <= 210 for hz in sensors["imu_hz"])
            and sensors["timing_pairs"] >= 190 * a.seconds
            and not sensors["imu_disagreements"]
            and not sensors["single_imu_samples"]
            and not sensors["missed"],
        )
        record(
            "pps",
            bool(sensors["pps_intervals_us"])
            and all(abs(x - 1000000) <= 500 for x in sensors["pps_intervals_us"]),
        )
        temps = max(sensors["core_c"], sensors["housing_c"])
        record(
            "thermal",
            not sensors["tmp112_alert"] and sensors["thermal_state"] == "normal" and temps < 41.5,
        )
    except Exception as exc:
        failures.append("auxiliary:" + type(exc).__name__)
    tcp = getattr(a, "tcp_source", None)
    udp = getattr(a, "udp_source", None)
    try:
        serial = linux.serial_probe(
            None if tcp or udp else a.data,
            None if tcp or udp else a.cli,
            a.gnss,
            9600,
            a.seconds,
        )
        checks["serial"] = serial
        record("gnss", serial["last_fix_valid"] and serial["nav_errors"] == 0)
        if not (tcp or udp):
            record(
                "radar",
                38 <= serial["radar_frames"] / a.seconds <= 42
                and not serial["gaps"]
                and not serial["rejected"],
            )
    except Exception as exc:
        failures.append("serial:" + type(exc).__name__)
    source = tcp or udp
    if source:
        try:
            with socket.socket(
                socket.AF_INET, socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM
            ) as listener:
                listener.bind((a.bind, a.port))
                if tcp:
                    listener.listen(1)
                count = sum(1 for _ in ethernet_frames(listener, source, a.seconds, udp=bool(udp)))
                checks["tcp_frames" if tcp else "udp_packets"] = count
                record("radar", 38 <= count / a.seconds <= 42)
        except Exception as exc:
            failures.append("ethernet:" + type(exc).__name__)
    try:
        checks["camera"] = linux.camera_probe(a.video, mode=a.exposure, hdr=not a.sdr)
        record("optical_health", not checks["camera"]["health"]["degraded"])
        if a.artifact:
            with uvc(a.video, a.exposure, not a.sdr) as get:
                timestamp, pixels = get()
                try:
                    if a.artifact.suffix == ".hef":
                        checks["device"] = linux.hailo_probe()
                        with hef(a.artifact, a.sha256, a.model, a.heads) as infer:
                            boxes = detect(pixels, a.model, infer)
                    elif a.artifact.suffix == ".onnx":
                        checks["metrics_sha256"] = synthetic_export(a.artifact, a.sha256, a.model)
                        boxes = detect(pixels, a.model, onnx(a.artifact, a.sha256, a.model))
                    else:
                        raise ValueError("unknown test artifact")
                    checks["chart"] = dict(dequeued_us=timestamp, boxes=len(boxes))
                finally:
                    pixels.fill(0)
    except Exception as exc:
        failures.append("camera_or_inference:" + type(exc).__name__)
    try:
        checks["hailo"] = linux.hailo_probe()
    except Exception as exc:
        failures.append("hailo:" + type(exc).__name__)
    if a.peer and a.session:
        try:
            timing = await blank_latency(a.peer, provision(a.session), a.sequence)
            checks["ble"] = timing
            record("buffer_roundtrip", timing["blank_buffer_roundtrip_ms"] < 10)
        except Exception as exc:
            failures.append("companion:" + type(exc).__name__)
    else:
        failures.append("companion_unprovisioned")
    return dict(checks=checks, holds=failures, physical_trip="PHYSICAL_GATE_OPEN")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_mutually_exclusive_group(required=True)
    modes.add_argument("--mock", action="store_true")
    modes.add_argument("--live", action="store_true")
    p.add_argument("--test-chart", action="store_true")
    p.add_argument("--seconds", type=float, default=3)
    p.add_argument("--chip", default="/dev/gpiochip0")
    p.add_argument("--video", default="/dev/video0")
    ports = load()["uart"]
    p.add_argument("--data", default=ports["radar_data"][0])
    p.add_argument("--cli", default=ports["radar_cli"][0])
    p.add_argument("--gnss", default=ports["gnss"][0])
    p.add_argument("--peer")
    p.add_argument("--session", type=Path)
    p.add_argument("--sequence", type=int, default=1)
    ethernet = p.add_mutually_exclusive_group()
    ethernet.add_argument("--udp-source")
    ethernet.add_argument("--tcp-source")
    p.add_argument("--bind", default="127.0.0.1")
    p.add_argument("--port", type=int, default=4098)
    p.add_argument("--artifact", type=Path)
    p.add_argument("--sha256")
    p.add_argument("--heads", nargs="+", default=[])
    p.add_argument("--model", choices=[YOLO, RT])
    p.add_argument("--sdr", action="store_true")
    p.add_argument("--exposure", choices=["day", "dusk", "night", "glare"], default="glare")
    p.add_argument("--enable-rl-policy", type=Path, metavar="SIL_ONNX")
    p.add_argument("--policy-sha256")
    a = p.parse_args()
    if bool(a.enable_rl_policy) != bool(a.policy_sha256) or (a.enable_rl_policy and a.live):
        p.error("use --mock --enable-rl-policy FILE --policy-sha256 SHA")
    policy = load_policy(a.enable_rl_policy, a.policy_sha256) if a.enable_rl_policy else None
    if a.live and not linux_host():
        p.error("Live probes require Linux. Use the mock bench.")
    if a.live and (not a.test_chart or not math.isfinite(a.seconds) or not 2 <= a.seconds <= 60):
        p.error("live requires isolated --test-chart and 2 to 60 seconds")
    if a.live:
        if a.tcp_source or a.udp_source:
            if a.gnss != ports["gnss"][0]:
                p.error("use the mapped GNSS UART")
        else:
            serial_paths(a.gnss, a.cli, a.data)
    if a.artifact and not (a.model and a.sha256):
        p.error("supply model and independent SHA-256")
    result = dict(
        mode="mock" if a.mock else "live",
        status="PHYSICAL_GATE_OPEN",
        assistance_enabled=False,
        rl_filter=bool(policy),
        synthetic_d2_and_link=asyncio.run(closed_loop(policy=policy)),
    )
    report = asyncio.run(sil.exercise()) if a.mock else asyncio.run(live(a))
    print(json.dumps({**result, "probe": report}, indent=2, allow_nan=False))
    if report.get("holds"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
