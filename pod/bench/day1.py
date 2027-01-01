"""Pi 5 stationary shadow bench. Single authenticated writer and separate vision process."""

import argparse
import asyncio
import hashlib
import json
import math
import os
from contextlib import ExitStack
from pathlib import Path
from time import monotonic_ns, sleep
from typing import Any

from pod.bench import edge
from pod.bench.companion import Gatt
from pod.bench.fusion import Fusion
from pod.bench.gpio import Lines
from pod.bench.platform_io import linux_driver
from pod.bench.process_slot import ProcessSlot
from pod.bench.recovery import extrinsics
from pod.bench.rl_policy import load
from pod.bench.runtime import Capture, PodRuntime, VisionResult
from pod.bench.sensors import Icm42688, Motion, contact_c, light_lux, start_light
from pod.bench.streams import Fix, InterferenceField, Landmark, Navigation, RadarStream
from pod.dual_imu_decoupler import clocked_rate_hz
from pod.mount import Mount
from pod.radar_fmcw import DATA_BAUD, data_baud
from pod.time_sync import TimeSync
from protocol.link_transport import HEARTBEAT_US
from scripts.hardware.bench_selftest import provision


def clock() -> int:
    return monotonic_ns() // 1000


def vision(cfg: dict[str, Any], slot: ProcessSlot) -> None:
    model = Path(cfg["artifact"])
    lag = cfg["max_camera_age_us"]
    if type(lag) is not int or not 0 < lag < 35000:
        raise ValueError("require measured capture age bound")
    with ExitStack() as stack:
        if model.suffix == ".hef":
            infer = stack.enter_context(edge.hef(model, cfg["sha256"], edge.R34, cfg["heads"]))
        elif model.suffix == ".onnx":
            infer = edge.onnx(model, cfg["sha256"], edge.R34)
        else:
            raise ValueError("unsupported detector")
        acquire = stack.enter_context(
            edge.uvc(str(Path("/dev/roadvision_camera").resolve(strict=True)), "glare")
        )
        while True:
            stamp, frame = acquire()
            try:
                objects = tuple(edge.detect(frame, edge.R34, infer))
                at = stamp - lag
                if 0 <= clock() - at <= 35000:
                    slot.offer(VisionResult(at, (0, 0, 0, 0), objects))
            finally:
                frame.fill(0)


def offline_navigation(cfg: dict[str, Any]) -> Navigation:
    """Optional locally reviewed route subset. Do not fetch, persist fixes or infer approval."""
    if not any(
        key in cfg for key in ("nh_blackspots", "nh_blackspots_sha256", "nh_blackspots_reviewed")
    ):
        return Navigation()
    source = cfg.get("nh_blackspots")
    if cfg.get("nh_blackspots_reviewed") is not True or not isinstance(source, str):
        raise ValueError("reviewed blackspot subset required")
    path = Path(source)
    if path.is_symlink() or not path.is_file():
        raise ValueError("local regular file required")
    with path.open("rb") as handle:
        raw = handle.read(65537)
    if len(raw) > 65536 or hashlib.sha256(raw).hexdigest() != cfg.get("nh_blackspots_sha256"):
        raise ValueError("unverified blackspot subset")
    rows = json.loads(raw)
    # Bound per-fix work on the safety process. Require a route subset, never
    # load a nationwide corpus into the real-time sensor polling loop.
    if not isinstance(rows, list) or not 1 <= len(rows) <= 256:
        raise ValueError("invalid blackspot subset")
    points = []
    for row in rows:
        if (
            not isinstance(row, list)
            or len(row) != 2
            or any(type(v) not in (float, int) for v in row)
        ):
            raise ValueError("invalid blackspot pair")
        point = Landmark(row[0], row[1], "nh_blackspot")
        point.nearby(0, 0)  # validate before opening hardware
        points.append(point)
    return Navigation(tuple(points))


class Inputs:
    """Read only on the stationary reflector jig. Invalidate any ambiguous target."""

    clkin_khz: float | None = None

    def __init__(self, cfg: dict[str, Any], stack: ExitStack):
        self.clkin_khz = cfg.get("imu_clkin_khz")
        self.cfg = cfg
        abi = cfg.get("interference_tlv")
        self.radar = RadarStream(diagnostic=InterferenceField(**abi) if abi is not None else None)
        self.nav = offline_navigation(cfg)
        self.data = stack.enter_context(
            linux_driver("serial").Serial(
                "/dev/roadvision_radar_data",
                data_baud(cfg.get("data_baud", DATA_BAUD)),
                timeout=0,
                exclusive=True,
            )
        )
        self.gps = stack.enter_context(
            linux_driver("serial").Serial("/dev/roadvision_gnss", 9600, timeout=0, exclusive=True)
        )
        self.i2c = stack.enter_context(linux_driver("smbus2").SMBus(1))
        start_light(self.i2c, high_range=True)
        self.imu = []
        for channel in range(2):
            spi = linux_driver("spidev").SpiDev()
            spi.open(0, channel)
            stack.callback(spi.close)
            spi.mode = 0
            spi.max_speed_hz = 4000000
            sensor = Icm42688(spi, shock_range=True)
            sensor.configure(clkin_khz=self.clkin_khz)
            self.imu.append(sensor)
        sleep(0.22)
        self.pins = stack.enter_context(Lines("/dev/gpiochip0", (22, 23, 18), (24, 25)))
        self.motion: dict[int, Motion] = {}
        self.last = 0
        self.fix: tuple[Fix | None, int] = (None, 0)
        self.pps: list[int] = []

    def start_window(self) -> None:
        """Start dark after BLE negotiation. Never timestamp queued input as fresh."""
        if hasattr(self, "started") or self.last or self.motion or self.pps:
            raise RuntimeError("cannot resynchronize an active writer")
        # The MCU is still unarmed. Reject even a short ALERT pulse during startup.
        while self.pins.wait_edge_events(0):
            for e in self.pins.read_edge_events():
                if e.global_seqno != self.last + 1 or e.line_offset in (24, 25):
                    raise OSError("startup alert or lost edge")
                self.last = e.global_seqno
        if not self.pins.get_value(24) or not self.pins.get_value(25):
            raise OSError("temperature alert")
        self.data.reset_input_buffer()
        self.gps.reset_input_buffer()
        if self.clkin_khz is not None:
            for sensor in self.imu:
                sensor.start_fifo()
        self.started = clock()

    def poll(self) -> tuple[list[int], Capture | None]:
        at_poll = clock()
        if not 0 <= at_poll - self.started < 25000:
            raise TimeoutError("radar observation interval lost")
        self.started = at_poll
        while self.pins.wait_edge_events(0):
            for e in self.pins.read_edge_events():
                if e.global_seqno != self.last + 1 or e.line_offset in (24, 25):
                    raise OSError("lost GPIO event or temperature alert")
                self.last = e.global_seqno
                at = e.timestamp_ns // 1000
                if e.line_offset == 18:
                    self.pps.append(at)
                else:
                    idx = e.line_offset - 22
                    self.motion[idx] = self.imu[idx].sample(at)
        if not self.pins.get_value(24) or not self.pins.get_value(25):
            raise OSError("temperature alert")
        gps = self.nav.feed(self.gps.read(4096))
        if len(gps) > 1 or (gps and self.fix[0] is not None):
            raise OSError("navigation backlog")
        if gps:
            self.fix = (gps[0], clock() - self.cfg["max_gnss_age_us"])
        frames = self.radar.feed(self.data.read(16384))
        if len(frames) > 1 or self.radar.rejected or self.radar.gaps or self.nav.rejected:
            raise OSError("corrupt or delayed serial data")
        edges, self.pps = self.pps, []
        if not frames:
            return edges, None
        fix, fix_at = self.fix
        self.fix = (None, 0)
        frame = frames[0]
        stamp = at_poll - self.cfg["max_radar_age_us"]
        if clock() - stamp >= 25000:
            raise TimeoutError("late sensor transaction")
        refs = [
            p
            for p in frame.points
            if abs(p.right_m - self.cfg["reference_right_m"]) < 0.25
            and abs(p.forward_m - self.cfg["reference_forward_m"]) < 0.5
            and abs(p.closing_mps) < 0.25
        ]
        ref = (self.cfg["dry_snr_db"], refs[0].snr_db) if len(refs) == 1 else None
        return edges, Capture(
            frame,
            stamp,
            None,
            0,
            (self.motion.get(0), self.motion.get(1)),
            fix,
            fix_at,
            light_lux(self.i2c),
            ref,
            self.cfg["weather"],
            pressure_psi=self.cfg.get("pressure_psi"),
            noise_rise_db=refs[0].noise_db - self.cfg["dry_noise_db"]
            if ref and "dry_noise_db" in self.cfg
            else 0.0,
            temperatures=(contact_c(self.i2c, 0x48), contact_c(self.i2c, 0x49)),
        )


def check(cfg: dict[str, Any]) -> None:
    data_baud(cfg.get("data_baud", DATA_BAUD))
    if "imu_clkin_khz" in cfg:
        freq = cfg["imu_clkin_khz"]
        if type(freq) not in (float, int):
            raise ValueError("require measured CLKIN")
        clocked_rate_hz(freq)
    noise = cfg.get("dry_noise_db", 0.0)
    if type(noise) not in (int, float) or not math.isfinite(noise):
        raise ValueError("bad noise baseline")
    if "pressure_psi" in cfg:
        pressure = cfg["pressure_psi"]
        if type(pressure) not in (int, float) or not math.isfinite(pressure) or pressure <= 0:
            raise ValueError("invalid measured tyre pressure")
    if cfg["use"] != "STATIONARY_DUMMY_LOAD" or cfg["weather"] not in ("highway", "monsoon", "fog"):
        raise ValueError("bench only")
    for name, limit in (("max_radar_age_us", 25000), ("max_gnss_age_us", 100000)):
        if type(cfg[name]) is not int or not 0 < cfg[name] < limit:
            raise ValueError("missing measured delay")
    if not all(
        type(cfg[k]) in (int, float) and math.isfinite(cfg[k])
        for k in ("dry_snr_db", "reference_right_m", "reference_forward_m")
    ) or not (
        0 < cfg["dry_snr_db"] <= 100
        and abs(cfg["reference_right_m"]) > 2
        and cfg["reference_forward_m"] > 0
    ):
        raise ValueError("require a measured off-path reference")


async def pump(inputs: Inputs, pod: PodRuntime, slot: ProcessSlot, link: Gatt) -> None:
    # A slow, blocked or failed sensor read never holds the packet writer.
    inputs.start_window()
    deadline = clock() + HEARTBEAT_US
    pending = asyncio.create_task(asyncio.to_thread(inputs.poll))
    sync = 0
    while True:
        now = clock()
        if sync and now - sync > 1100000:
            # The runtime suppresses extended horizons while coasting. Expiry
            # or discontinuity invalidates the session, never forge a new epoch.
            try:
                for clock_state in pod.clock.clocks.values():
                    clock_state.holdover(now)
            except ValueError:
                pod.invalidate()
                raise TimeoutError("PPS holdover exhausted") from None
        if now >= deadline:
            if sync:
                await pod.heartbeat(clock, link, due_us=deadline)
                if clock() - deadline >= 10000:
                    raise TimeoutError("heartbeat deadline")
            deadline += HEARTBEAT_US
        if pending.done():
            edges, raw = pending.result()
            for stamp in edges:
                for pps in pod.clock.clocks.values():
                    pps.edge(stamp, round(stamp / 1e6) * 1000000)
                sync = stamp if all(c.previous for c in pod.clock.clocks.values()) else 0
            if raw is not None and sync:
                candidate = slot.take(clock())
                if candidate:
                    pod.vision.append(candidate)
                await pod.cycle(raw, clock, link)
                if pod.link_ns is not None and pod.link_ns >= 10_000_000:
                    raise TimeoutError("event write deadline")
            await asyncio.sleep(0.001)
            pending = asyncio.create_task(asyncio.to_thread(inputs.poll))
        else:
            await asyncio.wait([pending], timeout=max(0, deadline - clock()) / 1e6)


async def safety(cfg: dict[str, Any], slot: ProcessSlot) -> None:
    check(cfg)
    session = provision(Path(os.environ["CREDENTIALS_DIRECTORY"]) / "session")
    mount = Mount()
    gen = mount.attach(
        cfg["vehicle"], cfg["material"], keyed=cfg["keyed"], retained=cfg["retained"]
    )
    if not mount.verify(gen, cfg["yaw"], cfg["pitch"], certain=cfg["alignment_verified"]):
        raise ValueError("mount not verified")
    cal = extrinsics(Path(cfg["calibration"]), cfg["mount"], cfg["calibration_sha256"])
    policy = load(Path(cfg["policy"]), cfg["policy_sha256"]) if cfg.get("policy") else None
    fusion = Fusion(cal, mount, session.session_id, policy=policy)
    pod = PodRuntime(TimeSync(), fusion, edge.R34, lambda _: (), session)
    with ExitStack() as stack:
        inputs = Inputs(cfg, stack)
        async with linux_driver("bleak").BleakClient(cfg["peer"], timeout=8) as link:
            if link.mtu_size < 99:
                raise ValueError("require 96 byte authenticated GATT payload")
            await pump(inputs, pod, slot, link)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("role", choices=("safety", "vision"))
    a = p.parse_args()
    cfg = json.loads(Path("/etc/roadvision/bench.json").read_bytes())
    check(cfg)
    slot = ProcessSlot(Path("/run/roadvision/slot"), Path("/opt/roadvision/slot.so"))
    if a.role == "vision":
        vision(cfg, slot)
    else:
        asyncio.run(safety(cfg, slot))


if __name__ == "__main__":
    main()
