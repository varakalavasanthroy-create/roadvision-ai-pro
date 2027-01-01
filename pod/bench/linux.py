"""Optional Linux bindings. Import board packages only when probing the corresponding device."""

from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path
from subprocess import run
from time import monotonic_ns, sleep
from typing import Any

import numpy as np

from pod.bench.gpio import Lines
from pod.bench.platform_io import linux_driver as import_module
from pod.bench.sensors import (
    PHASE1_BENCH_PINMAP,
    TMP,
    Icm42688,
    ImuMonitor,
    Motion,
    ThermalGuard,
    contact_c,
    light_lux,
    pair_ok,
    start_light,
)
from pod.bench.streams import Navigation, RadarStream
from pod.perception.optical_health import OpticalMonitor
from pod.radar_fmcw import CFG_BAUD, data_baud


def serial_probe(
    data: str | None,
    cli: str | None,
    gnss: str,
    baud: int,
    seconds: float,
    *,
    radar_baud: int = 921600,
) -> dict[str, Any]:
    paths = [Path(d).resolve() for d in (data, cli, gnss) if d is not None]
    if (data is None) != (cli is None) or len(set(paths)) != len(paths):
        raise ValueError("independent serial ports required")
    last_valid = False
    serial = import_module("serial")
    radar = RadarStream()
    nav = Navigation()
    frames = fixes = valid = points = 0
    with ExitStack() as stack:

        def port(path: str, rate: int) -> Any:
            return stack.enter_context(serial.Serial(path, rate, timeout=0.01, exclusive=True))

        control = port(cli, CFG_BAUD) if cli is not None else None
        stream = port(data, data_baud(radar_baud)) if data is not None else None
        gps = port(gnss, baud)
        # No sensorStart, configuration, firmware or RF commands.
        stop = monotonic_ns() + int(seconds * 1e9)
        cli_seen = False
        while monotonic_ns() < stop:
            if stream is not None and control is not None:
                cli_seen |= bool(control.in_waiting)
                incoming = radar.feed(stream.read(min(16384, stream.in_waiting or 1)))
                frames += len(incoming)
                points += sum(len(f.points) for f in incoming)
            if gps.in_waiting or stream is None:
                messages = nav.feed(gps.read(min(4096, gps.in_waiting or 1)))
                if messages:
                    last_valid = messages[-1].valid
                fixes += len(messages)
                valid += sum(m.valid for m in messages)
    return dict(
        radar_frames=frames,
        points=points,
        rejected=radar.rejected,
        gaps=radar.gaps,
        cli_bytes_seen=cli_seen,
        nav_messages=fixes,
        fixes=valid,
        last_fix_valid=last_valid,
        nav_errors=nav.rejected,
        clock_locked=False,
        chirp_timing_qualified=False,
    )


def pi_sensors(chip: str, seconds: float) -> dict[str, Any]:
    spi = import_module("spidev")
    smbus = import_module("smbus2")
    drdy = PHASE1_BENCH_PINMAP["imu_drdy"]
    alerts = PHASE1_BENCH_PINMAP["tmp112_alert_n"]
    pps = PHASE1_BENCH_PINMAP["pps"][0]
    with ExitStack() as stack:
        bus = stack.enter_context(smbus.SMBus(1))
        start_light(bus, high_range=True)
        devices = []
        for ce in range(2):
            dev = spi.SpiDev()
            dev.open(0, ce)
            stack.callback(dev.close)
            dev.mode = 0
            dev.max_speed_hz = 4000000
            imu = Icm42688(dev, shock_range=True)
            imu.configure()
            devices.append(imu)
        sleep(0.22)
        request = stack.enter_context(Lines(chip, (*drdy, pps), alerts))
        disagreements = shocks = degraded = 0
        health = ImuMonitor()
        thermal = ThermalGuard()

        def observe(now: int) -> None:
            nonlocal disagreements, shocks, degraded
            try:
                health.update((motion.get(0), motion.get(1)), now)
                shocks += int(health.impulse)
                degraded += int(health.failed is not None)
            except ValueError:
                disagreements += 1

        motion: dict[int, Motion] = {}
        counts = [0, 0]
        edges: list[int] = []
        pairs = lost = last = 0
        alarm = any(request.get_value(p) == 0 for p in alerts)
        start = monotonic_ns()
        while (stamp := monotonic_ns()) - start < int(seconds * 1e9):
            if thermal.at < 0 or stamp // 1000 - thermal.at >= 62500:
                if thermal.read(bus, stamp // 1000) == "off":
                    alarm = True
                    break
            if not request.wait_edge_events(timeout=0.02):
                continue
            for event in request.read_edge_events():
                pin = event.line_offset
                when = event.timestamp_ns // 1000
                if event.global_seqno != last + 1:
                    lost += 1
                    motion.clear()
                last = event.global_seqno
                if pin == pps:
                    edges.append(when)
                elif pin in alerts:
                    alarm = True
                else:
                    side = drdy.index(pin)
                    if side in motion:
                        observe(when)
                        motion.clear()
                        lost += 1
                    # Never attach a queued interrupt to a later register sample.
                    if not 0 <= monotonic_ns() // 1000 - when < 5000:
                        motion.clear()
                        lost += 1
                        continue
                    try:
                        reading = devices[side].sample(when)
                    except (ValueError, OSError):
                        if motion:
                            observe(when)
                            motion.clear()
                        lost += 1
                        continue
                    if monotonic_ns() // 1000 - when >= 5000:
                        motion.clear()
                        lost += 1
                        continue
                    counts[side] += 1
                    motion[side] = reading
                    if len(motion) == 2:
                        now = monotonic_ns() // 1000
                        if pair_ok(motion[0], motion[1], now):
                            pairs += 1
                            observe(now)
                        else:
                            lost += 1
                        motion.clear()
        elapsed = (monotonic_ns() - start) / 1e9
        return dict(
            imu_samples=counts,
            imu_hz=[n / elapsed for n in counts],
            timing_pairs=pairs,
            imu_disagreements=disagreements,
            single_imu_samples=degraded,
            thermal_state=thermal.state,
            shock_samples=shocks,
            missed=lost,
            pps_edges=len(edges),
            pps_intervals_us=[b - a for a, b in zip(edges, edges[1:], strict=False)],
            tmp112_alert=alarm,
            core_c=contact_c(bus, TMP[0]),
            housing_c=contact_c(bus, TMP[1]),
            lux=light_lux(bus),
            clock_locked=False,
            pose_calibrated=False,
        )


def camera_probe(
    path: str, frames: int = 4, *, mode: str | None = None, hdr: bool = True
) -> dict[str, Any]:
    """UVC test chart only. Discard pixels. USB dequeue time is not exposure time."""
    cv = import_module("cv2")
    capture = cv.VideoCapture(path, cv.CAP_V4L2)
    monitor = OpticalMonitor()
    try:
        if not capture.isOpened():
            raise OSError("V4L2 camera unavailable")
        if mode is not None:
            from pod.bench.edge import exposure

            exposure(path, mode, hdr)
        result: dict[str, Any] = {}
        for _ in range(frames):
            ok, image = capture.read()
            grey = None
            try:
                if (
                    not ok
                    or image is None
                    or image.dtype != np.uint8
                    or image.ndim != 3
                    or image.shape[2] != 3
                ):
                    raise OSError("incomplete UVC frame")
                grey = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
                health = monitor.update(grey)
                result = dict(
                    shape=list(image.shape),
                    stride=image.strides[0],
                    health=asdict(health),
                    exposure_midpoint_valid=False,
                    hdr_verified=False,
                    lfm_verified=False,
                )
            finally:
                if isinstance(image, np.ndarray):
                    image.fill(0)
                if grey is not None:
                    grey.fill(0)
        return result
    finally:
        if monitor.previous is not None:
            monitor.previous.fill(0)
            monitor.previous = None
        capture.release()


def hailo_probe() -> dict[str, Any]:
    """Check the attached silicon through the installed HailoRT CLI. No HEF is loaded."""
    r = run(
        ["hailortcli", "fw-control", "identify"],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    if "HAILO8L" not in r.stdout.upper().replace("-", ""):
        raise ValueError("Hailo-8L not identified")
    return dict(device="Hailo-8L", inference="UNVERIFIED", model_loaded=False)
