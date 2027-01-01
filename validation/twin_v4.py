"""Paced CPU SIL over the MATLAB plant export, TI OOB, tracker, ICD-07 and C.

Run from the project root with python -m validation.twin_v4 --output <file>.
For WSL add --native wsl.exe -d RoadVisionLab -u roadvision --exec <elf>.
This is a one-way plant replay. Radio delay and thermal extinction are modeled.
"""

import argparse
import csv
import hashlib
import json
import math
import struct
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np

from pod.bench.recovery import WetLatch
from pod.bench.scheduling import bench_writer
from pod.bench.streams import HEADER, MAGIC, Point, radar_frame
from pod.calibration.online_mount_calibrator import OnlineMountCalibrator
from pod.fusion_kalman import KalmanTracker, RadarDetection, warning_policy
from pod.mount import Mount
from pod.power.automotive_transient_guard import LOAD_W, Reserve, crank
from pod.radar_fmcw import ChirpProfile
from pod.vision_entropy import fuse_features
from protocol.hazard_packet import HazardPacket, State, Threat
from protocol.link_transport import (
    Bearer,
    Receiver,
    RegulatoryComplianceError,
    Session,
    SimulatedLink,
)
from sim.replay.adverse_weather_sim import calibrated_fixture
from validation.hil.hil_replay_harness import bridge
from validation.weather_v4 import surface_warning
from virtual_gates import BADGE

PLANT = Path(__file__).resolve().parents[1] / "sim/matlab_twin"
Row = dict[str, Any]


def plant(folder: Path = PLANT) -> list[Row]:
    """Reject stale plant exports, wrong CSV versions and mismatched model domains."""
    report = json.loads((folder / "results.json").read_text(encoding="utf8"))
    data = (folder / "scenarios.csv").read_text(encoding="utf8").replace("\r\n", "\n")
    checks = {"power", "fog", "band", "wet", "thermal", "simulink", "optics", "imu", "hydroplaning"}
    if not all(report["checks"].get(k) is True for k in checks):
        raise ValueError("plant checks failed")
    rows: list[Row] = report["scenarios"]
    if hashlib.sha256(data.encode()).hexdigest() != report["scenario_sha256"] or [
        r["id"] for r in rows
    ] != list(range(1, 13)):
        raise ValueError("regenerate the plant from scenarios.csv")
    for row, raw in zip(rows, csv.DictReader(data.splitlines()), strict=True):
        if any(row[k] != float(v) for k, v in raw.items()):
            raise ValueError("stale scenario")
        try:
            ChirpProfile(start_ghz=row["start_ghz"])
            valid = True
        except RegulatoryComplianceError:
            valid = False
        wet = bool(row["rain_mm_h"] or row["film_mm"])
        policy = warning_policy(
            row["speed_kmh"], 0.35 if wet else 0.70, rain_or_film=wet, pressure_psi=row["tire_psi"]
        )
        if (
            valid != row["rf_allowed"]
            or valid != (row["id"] != 11)
            or not math.isclose(policy.horizon_s, row["horizon_s"], abs_tol=1e-8)
            or not math.isclose(policy.ssd_m, row["ssd_m"], abs_tol=1e-8)
            or bool(policy.advisory) != row["exceeds_qualified_range"]
        ):
            raise ValueError(f"inconsistent Python and MATLAB policy: {row['id']}")
    return rows


def alignment() -> float:
    """12 independent stationary-clutter epochs. Yaw from Doppler, pitch from gravity."""
    mount = Mount()
    mount.attach("SUV", "aluminum", keyed=True, retained=True)
    cal = OnlineMountCalibrator(mount)
    yaw, pitch = math.radians(8), math.radians(-5)
    for i in range(12):
        points = []
        for deg in (*range(-64, -24, 2), *range(25, 65, 2)):
            angle = math.radians(deg + i / 16)
            x, y = 40 * math.sin(angle), 40 * math.cos(angle)
            points.append(
                Point(
                    x, y * math.cos(pitch), -y * math.sin(pitch), 20 * math.cos(angle + yaw), 17, 1
                )
            )
        locked = cal.update(
            i * 1_000_000,
            (0, 9.80665 * math.sin(pitch), 9.80665 * math.cos(pitch)),
            20,
            tuple(points),
            steady=True,
        )
        if locked and mount.enabled:
            if max(abs(cal.yaw - 8), abs(cal.pitch + 5), abs(cal.roll)) >= 0.5:
                raise RuntimeError("false D5 lock")
            return float(i)
    raise RuntimeError("D5 did not relock by 11 s")


def targets(r: Row, tick: int) -> tuple[RadarDetection, ...]:
    """Constant radial motion over the replay window. S04 is a stationary roadside sign.
    S05 includes a cut-in and three offset road users. S11 rejects the RF profile before use.
    """
    case = r["id"]
    if not r["rf_allowed"]:
        return ()
    near = {1: "pedestrian", 2: "truck", 3: "car", 4: "sign", 5: "2w", 10: "truck"}
    points = []
    if case in near:
        y = r["fft_range_m"] - r["fft_closing_mps"] * tick * 0.025
        x = {4: 5.0, 5: max(0, 2.5 - 3 * tick * 0.025)}.get(case, 0.0)
        points.append((x, y, r["fft_closing_mps"], near[case]))
    if case == 5:
        points.extend([(-3, 24, 6, "auto"), (6, 32, 4, "cattle"), (8, 33, 2, "pedestrian")])
    xyz = b"".join(struct.pack("<ffff", x, y, 0, -v) for x, y, v, _ in points)
    # 20 dB injected dry SNR in this fixture. Side info uses tenths of a dB.
    info = struct.pack("<hh", round(10 * (20 - r["scenario_loss_db"])), 10) * len(points)
    body = struct.pack("<II", 1, len(xyz)) + xyz + struct.pack("<II", 7, len(info)) + info
    body += bytes(-(len(body) + HEADER.size) % 32)
    raw = HEADER.pack(
        MAGIC, 0x04070201, HEADER.size + len(body), 0xA2944, tick, 0, len(points), 2, 0
    )
    return tuple(
        RadarDetection(
            p.range_m,
            p.closing_mps,
            p.azimuth_deg,
            in_ego_path=abs(p.right_m) <= 1.5,
            label=src[-1],
        )
        for p, src in zip(radar_frame(raw + body).points, points, strict=True)
    )


def stroke_radius(coords: list[float]) -> float:
    """Nearest point along the entire firmware stroke, in degrees."""
    x, y, x1, y1 = coords
    dx, dy = x1 - x, y1 - y
    t = min(1, max(0, -(x * dx + y * dy) / (dx * dx + dy * dy or 1)))
    return math.hypot(x + t * dx, y + t * dy)


def stream(r: Row, command: list[str], *, native: bool, paced: bool) -> Row:
    boot = time.perf_counter_ns()
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        if not proc.stdin or not proc.stdout:
            raise RuntimeError("firmware pipes")
        try:
            if native and not any(
                proc.stdout.readline().strip() == b"RV-LINK 4.5.1" for _ in range(8)
            ):
                raise RuntimeError("wrong native link")
            if not native and proc.stdout.readline().strip() != b"RV-LINK HOST":
                raise RuntimeError("rebuild hil_bridge for the host readiness handshake")
            startup = (time.perf_counter_ns() - boot) / 1e6
            result = run_case(r, proc, paced)
            result["process_startup_ms"] = startup
            proc.stdin.close()
            if proc.wait(timeout=10):
                raise RuntimeError("firmware exit")
            return result
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def run_case(r: Row, proc: subprocess.Popen[bytes], paced: bool) -> Row:
    assert proc.stdin and proc.stdout
    case, speed = r["id"], r["speed_kmh"]
    tracker = KalmanTracker(mount=calibrated_fixture())
    link = SimulatedLink(session=Session(42))
    receiver = Receiver(link.session)
    wet = WetLatch()
    packets: list[Row] = []
    tick = seq = 0
    alerts: tuple[Threat, ...] = ()
    base = 1_000_000
    rain = bool(r["rain_mm_h"])
    blind = r["vision_transmission"] < 0.05 or case in (1, 4)
    blocked = not r["rf_allowed"]
    first_lock: int | None = None
    # S10 uses a wet stopping envelope on a clear radome, no RF attenuation.
    t0 = time.perf_counter_ns()
    while seq < 25 or tick < 40:
        radar = tick * 25000 <= seq * 40000
        us = tick * 25000 if radar else seq * 40000
        deadline = t0 + 1000 * us
        if paced:
            delay = deadline - time.perf_counter_ns()
            if delay > 0:
                time.sleep(delay / 1e9)
        if radar:
            blocked = not r["rf_allowed"] or wet.update(base + us, r["wet_loss_db"])
            detections = targets(r, tick)
            tracker.step(base + us, () if blocked else detections)
            alerts = tracker.alerts(
                speed,
                friction=0.35 if rain or case == 10 else 0.70,
                rain_or_film=rain or bool(r["film_mm"]),
                pressure_psi=r["tire_psi"],
            )
            if alerts and first_lock is None:
                first_lock = us
            tick += 1
            continue
        started = time.perf_counter_ns()
        observed = base + (tick - 1) * 25000
        # Explicit fail-closed conditions during remount, bad image pair and both sensors lost.
        critical = case in (7, 9, 11, 12) or (blind and blocked)
        state = (
            State.CRITICAL_FAULT
            if critical
            else State.RADAR_BLOCKED
            if blocked
            else (State.VISION_DEGRADED if blind else State.NOMINAL_FUSION)
        )
        packet = HazardPacket(
            seq + 1,
            base + us,
            state,
            threats=() if critical else alerts,
            session_id=42,
            observed_us=observed,
        )
        delivery = link.transmit(packet, wifi=not (case == 10 and 6 <= seq < 18))
        if delivery is None or not receiver.accept(delivery, delivery.at_us):
            raise RuntimeError(f"S{case}: invalid link at {seq}")
        is_ble = delivery.bearer == Bearer.BLE
        flags = int(blind) + 2 * blocked + 4 * critical + 8 * is_ble + 16 * (r["rain_mm_h"] >= 50)
        temp = r["temple_peak_c"]
        request = (
            f"{delivery.at_us} 42 3 {flags} 1 1 {2 if case == 12 else 0} "
            f"{speed} {temp} {temp} {r['lux']} {delivery.wire.hex()}\n"
        )
        proc.stdin.write(request.encode())
        proc.stdin.flush()
        reply = proc.stdout.readline().split()
        end = time.perf_counter_ns()
        if len(reply) < 10 or reply[6] != b"1" or (len(reply) - 10) % 4:
            raise ValueError(f"invalid C response {reply[:10]}")
        visual = bool(r["z100_visual_allowed"])
        radii = [
            stroke_radius([float(s) for s in reply[i : i + 4]]) for i in range(10, len(reply), 4)
        ]
        packets.append(
            dict(
                seq=seq + 1,
                link=delivery.bearer.value,
                model_us=delivery.at_us - packet.tx_us,
                service_ms=(end - started) / 1e6,
                scheduled_ms=(end - deadline) / 1e6 if paced else None,
                state=int(reply[0]),
                chime=int(reply[2]),
                mask=int(reply[1]),
                nits=float(reply[3]),
                thermal=int(reply[4]),
                compatible=int(reply[7]),
                z100_nits=float(reply[3]) if visual else 0,
                central=sum(z <= 5 for z in radii),
                strokes=len(radii),
            )
        )
        seq += 1
    # Injected two-class evidence on a registered cell. Confidence weights do
    # not modify any independent radar lock.
    features = np.array([[[0.0, 1.0]]], dtype=np.float32)
    _, weights = fuse_features(
        features,
        features,
        camera_health=0 if blind else r["vision_transmission"],
        radar_health=0 if blocked else r["relative_power"],
    )
    alarms = sum(bool(p["chime"]) for p in packets)
    expect = case in (1, 2, 5, 10)
    checks = dict(
        fcw=bool(alarms) == expect,
        lock=first_lock is None or first_lock >= 50000,
        fovea=not any(p["central"] for p in packets),
        modality=not expect
        or not r["z100_visual_allowed"]
        or any(p["chime"] and p["strokes"] for p in packets),
        rf=all(p["model_us"] < (10000 if p["link"] == Bearer.BLE else 8000) for p in packets),
    )
    extra: Row = {}
    if case == 1:
        checks["night"] = all(p["z100_nits"] == 0 for p in packets) and alarms > 0
    if case == 2:
        checks["radar_only"] = bool(weights[0, 0, 1] == 1)
    if case == 3:
        checks["inhibit"] = blocked and bool(tracker.advisory) and not alarms
    if case == 6:
        extra["surface_cues"] = [
            surface_warning(code, speed, heavy_rain=r["rain_mm_h"] >= 50, fcw=bool(alarms))
            for code in ("D40", "D20")
        ]
        checks["surface"] = extra["surface_cues"] == [None, None]
        checks["shock"] = r["shock_g"] >= 8 and not alarms and blocked
    if case == 7:
        checks["shutdown"] = all(p["thermal"] == 2 and not p["nits"] for p in packets)
    if case == 8:
        extra["reserve_s"] = Reserve().usable_j() / LOAD_W
        extra["remaining_j"] = crank(12, cold=True, dip_ms=50, low_v=2.8)
        checks["power"] = extra["remaining_j"] > 0 and round(extra["reserve_s"], 2) >= 53.60
    if case == 9:
        extra["relock_s"] = alignment()
        checks["remount"] = extra["relock_s"] <= 11 and not alarms
    if case == 10:
        # Paired BLE rescues all 12 outages. Wi-Fi must then qualify on
        # three consecutive probes, so the first two still deliver via BLE.
        expected = [Bearer.WIFI] * 6 + [Bearer.BLE] * (12 + 2) + [Bearer.WIFI] * 5
        checks["failover"] = [p["link"] for p in packets] == expected
    if case == 11:
        checks["rf_floor"] = blocked and not r["rf_allowed"]
    if case == 12:
        checks["ota_pair"] = all(not p["compatible"] and not p["nits"] for p in packets)
    return dict(
        id=case,
        checks=checks,
        first_fcw_us=first_lock,
        ttc_s=r["ttc_s"],
        horizon_s=r["horizon_s"],
        wet_extra_s=r["ttc_inflation_s"],
        thermal_c=r["temple_peak_c"],
        vlt=r["vlt"],
        psf_leak=r["psf_leak"],
        weights=weights[0, 0].tolist(),
        negative_fcws=alarms if not expect else None,
        radar_ticks=tick,
        packets=packets,
        **extra,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--fast", action="store_true", help="Functional checks, no wall-clock pacing"
    )
    parser.add_argument("--native", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.native or [str(bridge()), "--hud-ready"]
    with bench_writer():
        cases = [stream(r, command, native=bool(args.native), paced=not args.fast) for r in plant()]
    failed = {
        r["id"]: [k for k, v in r["checks"].items() if not v]
        for r in cases
        if not all(r["checks"].values())
    }
    summary = dict(
        backend="Zephyr native_sim" if args.native else "host C",
        scope="SIL only, 1 s windows, 11 s remount epochs evaluated separately, no physical RF",
        status="FAILED (PHYSICAL_GATE_OPEN)" if failed else BADGE,
        failures=failed,
        paced=not args.fast,
    )
    print(json.dumps(summary))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(dict(**summary, cases=cases), allow_nan=False, indent=2) + "\n", encoding="utf8"
    )
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
