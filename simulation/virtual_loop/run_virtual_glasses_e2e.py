"""Offline Stage 10A cockpit. Measurements, images and detector logits are SIL fixtures."""

import argparse
import json
import socket
import subprocess
from collections.abc import Generator, Iterator
from dataclasses import asdict, dataclass, replace
from importlib import import_module
from math import hypot, sin
from typing import Any, Protocol

import numpy as np
import yaml

from datasets.pipelines.ontology import CLASSES
from glasses.hud_desktop_sim import show_lab
from pod.dual_imu_decoupler import AlignedPose, Extrinsics, ImuSample
from pod.fusion_kalman import KalmanTracker, RadarDetection
from pod.perception.optical_health import OpticalMonitor
from pod.perception.yolox_baseline import YOLOX
from protocol.hazard_packet import HazardPacket, Kind, State, Threat, Weather
from protocol.link_transport import Bearer, Delivery, Receiver, Session, SimulatedLink
from sim.replay.adverse_weather_sim import calibrated_fixture
from simulation.scenarios.scenario_runner import LIBRARY, braking_friction, prepare
from simulation.virtual_loop.manual_drive import ManualDrive
from validation.hil.hil_replay_harness import bridge

DRIVE_LABELS = {
    "pedestrian": "pedestrian",
    "bike": "two_three_wheeler",
    "cattle": "cattle_dog",
    "breaker": "speed_breaker",
    "pothole": "pothole",
}


@dataclass(frozen=True)
class Output:
    scene: str
    tick: int
    speed: float
    state: str
    nits: float
    chime: int
    bearer: str
    wire_bytes: int
    strokes: tuple[tuple[float, float, float, float], ...]
    relative_yaw: float | None
    ttc_ms: int | None
    advisory: str | None
    cutoff_us: int
    optical_faults: tuple[str, ...]
    evidence: str = "SIL_HARNESS_PASS"
    simulated_delivery_us: int = 0
    udp_sequence: int = 0


def verify_stroke(x: float, y: float, u: float, v: float) -> None:
    # Exact closest point on the line segment, including stroke width allowance.
    dx, dy = u - x, v - y
    t = max(0.0, min(1.0, -(x * dx + y * dy) / (dx * dx + dy * dy or 1.0)))
    if hypot(x + t * dx, y + t * dy) < 6.1 or max(hypot(x, y), hypot(u, v)) > 9.9:
        raise ValueError("unsafe HUD stroke")


def loopback(packet: Delivery) -> Delivery:
    # Session authenticator is carried separately by the virtual secure bearer.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.settimeout(1)
        sock.sendto(packet.wire, sock.getsockname())
        wire, source = sock.recvfrom(65)
        if source != sock.getsockname() or len(wire) != 64:
            raise ValueError("unexpected UDP sender or frame size")
        return replace(packet, wire=wire)


class MotionSource(Protocol):
    """Independent source of ego speed (km/h), lead range and closing rate (SI)."""

    def read(self) -> tuple[float, float, float]: ...


class CarlaFeed:
    """Read only an existing local world. Project nearest lead actor as ideal radar."""

    def __init__(self) -> None:
        self.client = import_module("carla").Client("127.0.0.1", 2000)
        self.client.set_timeout(3.0)
        self.world = self.client.get_world()
        self.last_frame = -1

    def read(self) -> tuple[float, float, float]:
        snap = self.world.wait_for_tick(3.0)
        if snap.frame <= self.last_frame:
            raise ValueError("stale CARLA world")
        self.last_frame = snap.frame
        cars = self.world.get_actors().filter("vehicle.*")
        ego = next(
            (v for v in cars if v.attributes.get("role_name") in ("hero", "ego_vehicle")), None
        )
        if ego is None:
            raise ValueError("CARLA requires an existing hero vehicle")
        pose = ego.get_transform()
        forward = pose.get_forward_vector()
        speed = ego.get_velocity().dot(forward)
        leads = []
        for car in cars:
            delta = car.get_location() - pose.location
            along = delta.dot(forward)
            if 5 <= along <= 150 and abs(delta.dot(pose.get_right_vector())) < 1.8:
                leads.append((along, speed - car.get_velocity().dot(forward)))
        distance, closing = min(leads, default=(151.0, 0.0))
        return max(0.0, speed * 3.6), distance, closing


def scenes() -> dict[str, dict[str, Any]]:
    cfg = yaml.safe_load(LIBRARY.read_text("utf8"))
    return {s["id"]: s for s in cfg["cases"] + cfg["compound"]}


def run(
    scene: str = "tractor",
    frames: int = 40,
    *,
    stall: int = -1,
    hot: int = -1,
    stuck_left: bool = False,
    radar_off: int = -1,
    udp: bool = False,
    carla: MotionSource | None = None,
    driver: ManualDrive | None = None,
) -> Generator[Output, None, None]:
    if driver is not None and carla is not None:
        raise ValueError("choose exactly one motion source")
    tracked_target = None
    case = scenes()[scene]
    trace, truth, _ = prepare(case, "nominal", 40)
    mount = calibrated_fixture()
    pose = AlignedPose(
        mount,
        Extrinsics(np.eye(3), np.array([0.08, 0.0, 0.0])),
        Extrinsics(np.eye(3), np.array([0.06, 0.0, 0.04])),
        0.03,
    )
    pose.anchor(0)
    if trace.remount_deg is not None:
        mount.verify(mount.generation, trace.remount_deg, 0, certain=True)
    tracker = KalmanTracker(frame_rate_hz=40, mount=mount)
    monitor = OpticalMonitor()
    link = SimulatedLink(session=Session(42))
    receiver = Receiver(link.session)
    radio = Bearer.WIFI
    ble_only = False
    rng = np.random.default_rng(2944)
    with subprocess.Popen(
        [str(bridge()), "--hud"],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        bufsize=1,
    ) as c:
        assert c.stdin and c.stdout
        for i in range(frames):
            at = (i + 1) * 25000
            speed = trace.speed_kmh
            closing = speed / 3.6
            distance = truth["range_m"] - closing * i / 40
            if driver is not None:
                speed, distance, closing = driver.read()
                # The single-target feed must not carry closing evidence across lane changes.
                if tracked_target != driver.target:
                    tracker.tracks.clear()
                    tracked_target = driver.target
            elif carla:
                speed, distance, closing = carla.read()
            relative = None
            for now in range(at - 20000, at + 1, 5000):
                base = 0.12 * sin(now / 300000)
                a = ImuSample(now, np.array([0.0, 0.0, base]), np.zeros(3))
                b = ImuSample(
                    now, np.array([0.0, 0.0, base + 0.4 * sin(now / 200000)]), np.zeros(3)
                )
                live_samples = getattr(carla, "imu_samples", None)
                if live_samples is not None:
                    a, b = live_samples(now, (now // 5000 - 1) % 5)
                relative = pose.update(a, b, now)
            image = rng.integers(5, 85, (60, 96), dtype=np.uint8)
            lighting = driver.night_scene if driver else None
            heavy = trace.heavy_rain or bool(driver and driver.inputs.heavy_rain) or bool(getattr(carla, "rain", False))
            if lighting and driver:
                lighting.expose(image, driver.inputs.dense_fog, heavy)
            if getattr(carla, "fog", False):
                depth_m = float(getattr(carla, "gap", distance))
                contrast = 0.05 ** (max(depth_m, 0.0) / 30.0)
                image[:] = np.rint(130.0 + contrast * (image.astype(float) - 130.0))
            elif getattr(carla, "low_visibility", False):
                image[:] = 255
            elif trace.camera_bad:
                image[:] = 255 if case.get("glare_k") else 10
            health = monitor.update(image)
            # Exercise the D3 export decoder with synthetic class scores only.
            logits = np.zeros((1, 5 + len(CLASSES)), dtype=np.float32)
            logits[0, :5] = (0.5, 0.5, 0.3, 0.3, 0.95)
            label = case["label"]
            if driver is not None:
                subject = driver.actor or driver.road_cue
                if subject is not None:
                    label = DRIVE_LABELS[subject.kind]
            logits[0, 5 + CLASSES.index(label)] = 0.95
            _, scores = YOLOX.decode_export((logits,))
            bad = health.degraded
            blocked = trace.radar_blocked or 0 <= radar_off <= i
            seen = not blocked and 5 <= distance <= 150 and case.get("detection") != "missed"
            if case.get("detection") == "single_false_track":
                seen = seen and i == 2
            angle = 15 if case.get("detection") == "swap" and i >= 2 else getattr(carla, "bearing", 2)
            if driver is not None:
                seen = seen and not driver.collision
            radar = RadarDetection(
                max(0.1, distance),
                closing,
                driver.bearing_deg if driver is not None else angle,
                in_ego_path=truth["in_path"],
            )
            tracker.step(at, (radar,) if seen else ())
            friction = braking_friction(case, speed, heavy_rain=heavy)
            threats = tracker.alerts(speed, friction=friction)
            if blocked or not seen:
                threats = ()
            if driver and driver.road_cue and not bad and not threats:
                cue = driver.road_cue
                if cue.kind == "pothole" and not heavy and speed <= 40:
                    threats = (
                        Threat(
                            Kind.POTHOLE,
                            90,
                            round(100 * cue.heading(driver.lateral)),
                            round(cue.gap * 10),
                            round(driver.speed * 100),
                            min(65535, round(1000 * cue.gap / driver.speed)),
                        ),
                    )
            if case["label"] in ("pothole", "speed_breaker"):
                threats = ()
                if (
                    not bad
                    and trace.hazard in (Kind.POTHOLE, Kind.LANE)
                    and distance >= 5
                    and float(scores.max()) > 0.8
                ):
                    threats = (Threat(trace.hazard, 90, 100, round(distance * 10), 0, 0),)
            state = State(int(bad) + 2 * int(blocked)) if mount.enabled else State.CRITICAL_FAULT
            if driver is not None and driver.collision:
                state = State.CRITICAL_FAULT
            if state == State.CRITICAL_FAULT:
                threats = ()
            weather = Weather.RAIN if heavy else Weather.CLEAR
            if getattr(carla, "fog", False):
                weather |= Weather.FOG
            if carla and bad:
                weather |= Weather.OPTICAL_OBSCURATION
            if lighting and driver:
                if driver.inputs.dense_fog:
                    weather |= Weather.FOG
                if bad:
                    weather |= Weather.OPTICAL_OBSCURATION
            packet = HazardPacket(
                i + 1,
                at + 1000,
                state,
                weather,
                threats,
                session_id=42,
                observed_us=at,
            )
            delivery = link.transmit(packet, ble_only=ble_only, framing_bytes=28)
            if delivery:
                if udp and delivery.bearer == Bearer.WIFI:
                    delivery = loopback(delivery)
                radio = delivery.bearer
            now_us = delivery.at_us if delivery else at + 5000
            auth = 42 if delivery and receiver.accept(delivery, now_us) else 0
            wire = delivery.wire if delivery else bytes(64)
            # Two quantized TMP112 channels. Normal SIL traces move by one
            # ADC step per second. Fault traces hold a single code indefinitely.
            base_c = 41.5 if 0 <= hot <= i else 38.0
            left_c = 38.0 if stuck_left else base_c + ((i // 40) % 2) / 16
            right_c = base_c + (((i + 20) // 40) % 2) / 16
            flags = int(bad) + 2 * int(blocked) + 4 * int(not mount.enabled or link.inhibited)
            flags += 8 * int(radio == Bearer.BLE) + 16 * int(heavy) + 64 * int(i == stall)
            lux = lighting.lux if lighting else 60.0
            c.stdin.write(
                f"{now_us} {auth} 3 {flags} 1 1 0 {speed} {left_c} {right_c} {lux} {wire.hex()}\n"
            )
            values = c.stdout.readline().split()
            if len(values) < 10 or int(values[6]) != bool(auth):
                raise RuntimeError("C bridge rejected stream")
            ble_only = bool(int(values[4]))
            strokes = tuple(
                (float(values[j]), float(values[j + 1]), float(values[j + 2]), float(values[j + 3]))
                for j in range(10, len(values), 4)
            )
            for stroke in strokes:
                verify_stroke(*stroke)
            nits = float(values[3])
            if bool(strokes) != bool(int(values[5])) or (
                not 5 <= nits <= 15 if strokes else nits != 0
            ):
                raise ValueError("unexpected firmware luminance")
            yield Output(
                scene,
                i,
                speed,
                State(int(values[0])).name,
                nits,
                int(values[2]),
                radio.value,
                64 if delivery else 0,
                strokes,
                relative[1] if relative else None,
                threats[0].ttc_ms if threats else None,
                tracker.advisory,
                int(values[9]),
                health.reasons,
                simulated_delivery_us=now_us-at if auth else 0,
                udp_sequence=i+1 if udp and auth and delivery and delivery.bearer == Bearer.WIFI else 0,
            )
        c.stdin.close()
        if c.wait() != 0:
            raise RuntimeError("C firmware bridge failed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", choices=sorted(scenes()), default="tractor")
    parser.add_argument("--frames", type=int, default=40)
    for name in ("stall", "hot", "radar-off"):
        parser.add_argument("--" + name, type=int, default=-1, help="zero-based injection tick")
    for name in ("udp", "live", "carla"):
        parser.add_argument("--" + name, action="store_true")
    args = parser.parse_args()
    feed = CarlaFeed() if args.carla else None

    def stream() -> Iterator[dict[str, Any]]:
        for row in run(
            args.scene,
            args.frames,
            stall=args.stall,
            hot=args.hot,
            radar_off=args.radar_off,
            udp=args.udp,
            carla=feed,
        ):
            yield asdict(row)

    if args.live:
        show_lab(stream)
    else:
        for sample in stream():
            print(json.dumps(sample, sort_keys=True))


if __name__ == "__main__":
    main()
