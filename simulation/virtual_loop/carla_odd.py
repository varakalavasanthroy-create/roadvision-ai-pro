"""Dedicated loopback CARLA world. Ground truth identifies a target, never replaces a miss."""

import argparse
import json
import math
import socket
import struct
import time
from dataclasses import asdict
from importlib import import_module
from pathlib import Path
from queue import Queue
from statistics import median as median_value
from typing import Any

import numpy as np

from pod.dual_imu_decoupler import ImuSample
from simulation.scenarios.scenario_runner import hydroplaning_speed_kmh
from simulation.virtual_loop.run_virtual_glasses_e2e import run, verify_stroke

OUT = Path(__file__).with_name("outputs")
CASES = {"fog30": "tractor", "monsoon": "wet80", "night_glare": "pedestrian"}
FRAMES = 36
BOOT = 10

# Harness-only loopback channel upstream of the pod. The on-air ICD-07
# snapshot remains exactly 64 bytes and never carries raw inertial data.
SENSOR = struct.Struct("<4sQH64d")


def decode_sensor(
    data: bytes, expected: int
) -> tuple[float, float, float, float, int, list[list[list[float]]]]:
    if len(data) != SENSOR.size:
        raise ValueError("wrong sensor datagram length")
    magic, frame, hits, speed, depth, closing, bearing, *samples = SENSOR.unpack(data)
    if magic != b"RVS1" or frame != expected:
        raise ValueError("sensor frame mismatch")
    if not all(map(math.isfinite, [speed, depth, closing, bearing, *samples])):
        raise ValueError("nonfinite telemetry")
    if (
        speed < 0
        or abs(bearing) > 180
        or (not hits and (depth, closing) != (151.0, 0.0))
        or (hits and not 5 <= depth <= 150)
    ):
        raise ValueError("inconsistent sensor telemetry")
    pairs = [[samples[j : j + 6], samples[j + 6 : j + 12]] for j in range(0, 60, 12)]
    return speed, depth, closing, bearing, hits, pairs


def handshake(client: Any) -> str:
    local = str(client.get_client_version())
    remote = str(client.get_server_version())
    if not local or local != remote:
        raise RuntimeError(f"CARLA mismatch {local} / {remote}")
    return remote


def straight(world: Any) -> Any:
    m = world.get_map()
    for p in m.get_spawn_points():
        start = m.get_waypoint(p.location)
        for q in start.next(40):
            d = q.transform.location - p.location
            if (
                start.road_id == q.road_id
                and start.lane_id == q.lane_id
                and abs(d.dot(p.get_right_vector())) < 0.25
                and abs(d.z) < 1
                and q.transform.get_forward_vector().dot(p.get_forward_vector()) > 0.999
            ):
                return p
    raise RuntimeError("dedicated world needs a straight 40 m stretch")


def sample(queue: Queue[Any], frame: int) -> Any:
    while True:
        m = queue.get(timeout=6)
        if m.frame == frame:
            return m
        if m.frame > frame:
            raise ValueError("sensor skipped simulation tick")


class Feed:
    def __init__(self, case: str, world: Any = None) -> None:
        self.fog = case == "fog30"
        self.rain = case == "monsoon"
        self.low_visibility = not self.rain
        self.telemetry = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.telemetry.bind(("127.0.0.1", 0))
        self.telemetry.settimeout(1)
        self.actor_id = "offline"
        self.world = world
        self.actors: list[Any] = []
        self.queues: list[Queue[Any]] = []
        self.motion: list[list[list[float]]] = []
        self.frame = 0
        self.bearing = 0.0
        self.gap = 32.0
        self.speed = 20.0
        self.setpoint = 20.0
        self.detection: tuple[float, float] | None = None
        self.detected = 0
        self.braking = False
        self.ready = 0
        self.start_frame = 0

    def setup(self, c: Any) -> None:
        world = self.world
        w = c.WeatherParameters(
            cloudiness=90,
            precipitation=100 if self.rain else 0,
            wetness=100 if self.rain else 0,
            fog_density=100 if self.fog else 0,
            fog_distance=0,
            fog_falloff=0,
            sun_altitude_angle=30 if self.rain or self.fog else -35,
        )
        world.set_weather(w)
        bp = world.get_blueprint_library()
        t = straight(world)

        def spawn(name: str, x: float, y: float = 0, reverse: bool = False) -> Any:
            point = t.location + t.get_forward_vector() * x + t.get_right_vector() * y
            if name.startswith("walker"):
                point.z += 1
            actor = world.spawn_actor(
                bp.find(name),
                c.Transform(point, c.Rotation(yaw=t.rotation.yaw + (180 if reverse else 0))),
            )
            self.actors.append(actor)
            return actor

        self.ego = spawn("vehicle.tesla.model3", 0)
        night = not (self.fog or self.rain)
        self.actor_id = "walker.pedestrian.0001" if night else "vehicle.carlamotors.carlacola"
        if self.fog:
            # Use a slow tractor unit for the unlit rear approach. No farm trailer geometry.
            tractor_units = sorted(
                b.id for b in bp.filter("vehicle.*") if "tractor" in b.id or "european_hgv" in b.id
            )
            if not tractor_units:
                raise RuntimeError("local CARLA catalog lacks a tractor unit")
            self.actor_id = tractor_units[0]
        self.lead = spawn(self.actor_id, 34)
        if night:
            lamp = spawn("vehicle.audi.tt", 32, -3.6, True)
            lamp.set_light_state(
                c.VehicleLightState(c.VehicleLightState.HighBeam | c.VehicleLightState.LowBeam)
            )
        for _ in range(40):
            world.tick()
        for index in range(3):
            radar = index == 2
            sensor = bp.find("sensor.other.radar" if radar else "sensor.other.imu")
            if radar:
                for name, value in {
                    "horizontal_fov": "7",
                    "vertical_fov": "4",
                    "points_per_second": "20000",
                    "range": "150",
                }.items():
                    sensor.set_attribute(name, value)
            if sensor.has_attribute("noise_seed"):
                sensor.set_attribute("noise_seed", "2944")
            location = [
                c.Location(x=0.06, z=1.6),
                c.Location(x=0.08, z=1.25),
                c.Location(x=2.5, z=0.95),
            ][index]
            device = world.spawn_actor(sensor, c.Transform(location), attach_to=self.ego)
            self.actors.append(device)
            queue: Queue[Any] = Queue()
            device.listen(queue.put)
            self.queues.append(queue)
        self.forward = t.get_forward_vector()
        # Record the sensor and firmware boot sequence while stopped, before introducing motion.
        self.start_frame = world.get_snapshot().frame + 5 * BOOT
        self.frame = self.start_frame - 5 * BOOT

    def close(self) -> None:
        self.telemetry.close()
        for obj in reversed(self.actors):
            if obj.type_id.startswith("sensor."):
                obj.stop()
            obj.destroy()

    def read(self) -> tuple[float, float, float]:
        previous = self.frame
        speed, depth, closing = self._acquire()
        values = [x for pair in self.motion for imu in pair for x in imu]
        data = SENSOR.pack(
            b"RVS1", self.frame, self.detected, speed, depth, closing, self.bearing, *values
        )
        source = self.telemetry.getsockname()
        self.telemetry.sendto(data, source)
        received, peer = self.telemetry.recvfrom(SENSOR.size + 1)
        if peer != source or received != data:
            raise ValueError("sensor datagram provenance")
        speed, depth, closing, self.bearing, self.detected, self.motion = decode_sensor(
            received, previous + 5
        )
        self.detection = (depth, closing) if self.detected else None
        return speed, depth, closing

    def _acquire(self) -> tuple[float, float, float]:
        self.motion = []
        if self.world is None:
            self.frame += 5
            if self.braking:
                self.speed -= 0.01
            self.gap -= self.speed * 0.025
            self.motion = [[[0.0, 0.0, 0.0, 0.0, 0.0, 9.81] for _ in range(2)] for _ in range(5)]
            self.detected = 1
            self.ready = time.perf_counter_ns()
            return self.speed * 3.6, self.gap, self.speed
        for _ in range(5):
            # A bounded speed rig isolates HUD cadence from transient wheel slip.
            # The warning drives a 1 m/s² scripted driver response on the next tick.
            if self.braking:
                self.setpoint -= 0.005
            if self.frame >= self.start_frame:
                self.ego.set_target_velocity(self.forward * self.setpoint)
                if self.fog:
                    self.lead.set_target_velocity(self.forward * 1.5)
            self.frame = self.world.tick()
            values = []
            for q in self.queues[:2]:
                msg = sample(q, self.frame)
                g, a = msg.gyroscope, msg.accelerometer
                # CARLA Y-right to vehicle Y-left. Angular velocity is axial.
                values.append([-g.x, g.y, -g.z, a.x, -a.y, a.z])
            self.motion.append(values)
            radar = sample(self.queues[2], self.frame)
        self.ready = time.perf_counter_ns()
        longitudinal = float(self.ego.get_velocity().dot(self.forward))
        if not math.isfinite(longitudinal) or longitudinal < -0.05:
            raise ValueError("reverse or invalid ego velocity outside this forward-only rig")
        self.speed = max(0.0, longitudinal)  # small reverse settling velocity at rest
        self.gap = (self.lead.get_location() - self.ego.get_location()).dot(self.forward)
        # ROI only. Use the measured radial velocity and depth, never the actor gap.
        hits = [
            p
            for p in radar
            if 5 < p.depth < 150
            and abs(p.depth + 2.5 - self.gap) < 6
            and abs(p.azimuth) < 0.05
            and p.velocity < -1
        ]
        self.detected = len(hits)
        self.detection = None
        if not hits:
            return self.speed * 3.6, 151.0, 0.0
        median = sorted(hits, key=lambda p: p.depth)[len(hits) // 2]
        self.bearing = math.degrees(float(median_value(p.azimuth for p in hits)))
        self.detection = float(median.depth), -float(median.velocity)
        return self.speed * 3.6, float(median.depth), -float(median.velocity)

    def imu_samples(self, now: int, i: int) -> tuple[ImuSample, ImuSample]:
        def unit(data: list[float]) -> ImuSample:
            return ImuSample(now, np.array(data[:3]), np.array(data[3:]))

        return unit(self.motion[i][0]), unit(self.motion[i][1])


def evaluate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if len(rows) != FRAMES or any(
        b["frame"] - a["frame"] != 5 for a, b in zip(rows, rows[1:], strict=False)
    ):
        raise ValueError("missing live frame")
    for row in rows:
        for stroke in row["strokes"]:
            verify_stroke(*stroke)
        if row["sensor_udp_bytes"] != SENSOR.size or np.shape(row["imu"]) != (5, 2, 6):
            raise ValueError("incomplete sensor datagram")
        if row["relative_yaw"] is None or len(row["imu"]) != 5:
            raise ValueError("missing IMU alignment")
    warnings = [r for r in rows if r["chime"] and r["strokes"]]
    observed = next((r for r in rows if r["hits"]), None)
    if (
        not observed
        or not warnings
        or not any(r["udp_sequence"] and r["wire_bytes"] == 64 for r in warnings)
    ):
        raise ValueError("missing detection, authenticated UDP or warning")
    first = warnings[0]
    latency = (first["frame"] - observed["frame"]) * 5 + first["simulated_delivery_us"] / 1000
    stall = rows[-1]
    if not (
        0 < latency <= 120
        and 0 < stall["cutoff_us"] <= 8000
        and not stall["strokes"]
        and not stall["nits"]
    ):
        raise ValueError(f"timing/blanking {latency} {stall['cutoff_us']}")
    starts = [
        b["frame"]
        for a, b in zip(rows, rows[1:], strict=False)
        if a["chime"] and not a["accent"] and b["accent"]
    ]
    if len(starts) < 2:
        raise ValueError(f"insufficient urgent cycles {starts}")
    flash = 200 * (len(starts) - 1) / (starts[-1] - starts[0])
    if not 3 <= flash <= 4:
        raise ValueError(f"flash rate {flash}")
    if rows[0]["case"] == "monsoon" and not any(r["hydroplaning_risk"] for r in rows):
        raise ValueError("wet trigger")
    return dict(
        frames=len(rows),
        sensor_udp_frames=len(rows),
        target=rows[0]["target_actor"],
        warnings=len(warnings),
        udp_frames=sum(bool(r["udp_sequence"]) for r in rows),
        foveal_pixels=0,
        sim_e2e_ms=latency,
        flash_hz=flash,
        modeled_blank_us=stall["cutoff_us"],
        peak_host_processing_ms=max(r["host_ms"] for r in rows),
        processing_over_120_ms=sum(r["host_ms"] > 120 for r in rows),
        wall_to_first_warning_ms=first["returned_ms"] - observed["ready_ms"],
        wall_first_under_limit=first["returned_ms"] - observed["ready_ms"] <= 120,
    )


def suite(port: int, offline: bool) -> dict[str, Any]:
    prefix = "carla_contract" if offline else "carla_live"
    OUT.mkdir(exist_ok=True)
    world = None
    version = "offline"
    if not offline:
        c = import_module("carla")
        deadline = time.monotonic() + 210
        while True:
            try:
                client = c.Client("127.0.0.1", port, 4)
                client.set_timeout(8.0)
                client.get_server_version()
                world = client.get_world()
                break
            except RuntimeError:
                if time.monotonic() >= deadline:
                    raise
                del client
                time.sleep(2)
        version = handshake(client)
        print("Local CARLA handshake", version, flush=True)
        client.set_timeout(25.0)
        original = world.get_settings()
        weather = world.get_weather()
        map_name = world.get_map().name
        if original.synchronous_mode or world.get_actors().filter("vehicle.*"):
            raise RuntimeError("need a dedicated idle CARLA instance")
        settings = world.get_settings()
        settings.synchronous_mode = True
        settings.fixed_delta_seconds = 0.005
        settings.no_rendering_mode = True
        world.apply_settings(settings)
    summary: dict[str, Any] = {
        "server": version,
        "radar_points_per_second": 20000 if world else None,
        "sensor_step_s": 0.005,
        "stationary_boot_frames_per_case": BOOT if world else 0,
        "clock": "CARLA fixed step + modeled wireless transport" if world else "fixture",
        "files": [prefix + "_trace.jsonl", prefix + "_summary.json"],
        "map": map_name if world else "fixture",
        "scope": "Simulation clock. Rigid brow proxy. Synthetic optical degradation. The optical fixture uses a 30 m MOR contrast law. CARLA fog density is uncalibrated. PHYSICAL_GATE_OPEN",
        "cases": {},
    }
    target = OUT / (prefix + "_summary.json")
    try:
        if world:
            # Prime the local math, transport and renderer on a disjoint fixture session.
            # Each live case starts with a new bridge, clock, tracker and receiver.
            preflight = suite(port, True)
            summary["preflight"] = preflight["status"]
        with (OUT / (prefix + "_trace.jsonl")).open("w", encoding="utf8", newline="\n") as stream:
            for name, scene in CASES.items():
                feed = Feed(name, world)
                rows = []
                origin = time.perf_counter_ns()
                try:
                    if world:
                        feed.setup(c)
                    boot = BOOT if world else 0
                    for result in run(
                        scene, boot + FRAMES, udp=True, stall=boot + FRAMES - 1, carla=feed
                    ):
                        host = (time.perf_counter_ns() - feed.ready) / 1e6
                        if result.chime and not feed.braking:
                            feed.braking = True

                        accent = sum(abs(s[1]) < 2 for s in result.strokes) == 4
                        row = dict(
                            asdict(result),
                            case=name,
                            sensor_udp_bytes=SENSOR.size,
                            target_actor=feed.actor_id,
                            frame=feed.frame - feed.start_frame,
                            imu=feed.motion,
                            hits=feed.detected,
                            radar_range_closing=feed.detection,
                            azimuth_deg=feed.bearing,
                            gap=feed.gap,
                            host_ms=host,
                            ready_ms=(feed.ready - origin) / 1e6,
                            returned_ms=(feed.ready - origin) / 1e6 + host,
                            mor_m=30 if feed.fog else None,
                            target_contrast_ratio=math.exp(math.log(0.05) * feed.gap / 30)
                            if feed.fog
                            else None,
                            accent=accent,
                            braking=feed.braking,
                            hydroplaning_risk=feed.rain
                            and result.speed >= hydroplaning_speed_kmh(32),
                        )
                        row["phase"] = "stationary_boot" if result.tick < boot else "drive"
                        if result.tick < boot:
                            if result.chime or feed.detected:
                                raise ValueError("unexpected target before motion")
                        else:
                            rows.append(row)
                        stream.write(json.dumps(row, allow_nan=False) + "\n")
                    summary["cases"][name] = evaluate(rows)
                    print(name, summary["cases"][name], flush=True)
                finally:
                    feed.close()
        if not offline:
            summary["host_first_warning_within_120_ms"] = all(
                item["wall_first_under_limit"] for item in summary["cases"].values()
            )
            if not summary["host_first_warning_within_120_ms"]:
                raise ValueError("host sensor-to-HUD first warning exceeded 120 ms")
        summary["status"] = "SIL_HARNESS_PASS" if offline else "NATIVE_SOLVER_PASS"
    except Exception as exc:
        summary.update(status="FAILED", reason=str(exc))
        raise
    finally:
        target.write_text(json.dumps(summary, indent=2) + "\n", "utf8", newline="\n")
        if world:
            world.set_weather(weather)
            world.apply_settings(original)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=23970)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    suite(args.port, args.self_test)
