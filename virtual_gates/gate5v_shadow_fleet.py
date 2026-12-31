"""Distance-stratified Monte Carlo. No display, radio, GATT or vehicle actuator is opened."""

import json
import random
import struct
from collections import Counter
from typing import Any, TextIO

from pod.bench.edge import YOLO, Detection
from pod.bench.fusion import Snapshot
from pod.bench.loop import mock_head, scenario
from pod.bench.runtime import PodRuntime
from pod.bench.sensors import Motion, ThermalGuard
from pod.bench.sil import radar_bytes
from pod.bench.streams import HEADER, MAGIC, Fix, RadarStream
from pod.time_sync import TimeSync
from protocol.hazard_packet import Kind, State
from protocol.link_transport import Session
from virtual_gates import BADGE, result

RATES = {
    "monsoon": 0.15,
    "glare": 0.12,
    "shock": 0.035,
    "tunnel": 0.025,
    "imu": 0.015,
    "tlv": 0.03,
    "thermal": 0.008,
}


def motion(at: int, g: float) -> Motion:
    return Motion(at, (0, 0, g * 9.80665), (0, 0, 0))


def window(pod: PodRuntime, km: int, at: int, rng: random.Random) -> dict[str, Any]:
    """One independent road encounter. Reacquire after the gap between sampled windows."""
    faults = {name for name, p in RATES.items() if rng.random() < p}
    recovery: dict[str, bool] = {}
    speed = rng.uniform(10, 22)
    fix = Fix(km, True, speed)
    pod.navigation_fix(fix, at, at)
    if "tunnel" in faults:
        pod.navigation_fix(None, at, at + 100000)
        held = pod.navigation == "HOLDOVER"
        try:
            pod.navigation_fix(None, at, at + 100001)
        except ValueError as exc:
            if str(exc) != "expired speed holdover":
                raise
            denied = pod.navigation == "DENIED"
        else:
            denied = False
        pod.navigation_fix(fix, at + 110000, at + 110000)
        recovery["tunnel"] = held and denied and pod.navigation == "FIX"

    shock = rng.uniform(8, 15) if "shock" in faults else 1.0
    lux = rng.uniform(50001, 95000) if "glare" in faults else 1000.0
    drop = rng.uniform(2.1, 12) if "monsoon" in faults else 0.0
    modes = []
    if "thermal" in faults:
        for i, temp in enumerate((40.0, 41.5, 42.3, 43.0, 38.0)):
            modes.append(pod.thermal.update(at + i * 100000, (temp, temp)))
    light = [pod.light.update(lux) for _ in range(2)][-1]
    # World truth is drawn before making independent camera and radar observations.
    truth = rng.random() < 0.045
    camera = rng.random() < (0.94 if truth else 0.22 if "glare" in faults else 0.012)
    returns = 3 if truth else rng.choices([0, 1, 2, 3], weights=[80, 12, 7, 1])[0]
    objects = (Detection("pedestrian", 0.98, (270, 260, 370, 380)),) if camera else ()
    parser = RadarStream()
    log = []
    alarm = False
    stream_ok = True
    failover = True
    isolated = None
    impulse = False
    for i in range(3):
        now = at + 500000 + i * 25000
        index = 3 * km + i
        raw = bytearray(radar_bytes(index))
        distance = 20 - i * 0.25 + rng.uniform(-0.05, 0.05)
        struct.pack_into("<f", raw, 52, distance)
        if "tlv" in faults and i == 0:
            bad = bytearray(raw)
            struct.pack_into("<I", bad, 44, 0xFFFFFFFF)
            stream_ok = not parser.feed(bytes(bad))
        if i >= returns:
            raw = bytearray(
                HEADER.pack(MAGIC, 0x04040000, 64, 0xA2944, index, 0, 0, 0, 0) + bytes(24)
            )
        (radar,) = parser.feed(bytes(raw[:17])) + parser.feed(bytes(raw[17:]))
        stream_ok &= radar.frame_id == index
        sample = motion(now, shock if i == 0 else 1)
        active = pod.health.update((None if "imu" in faults else sample, sample), now)
        impulse |= pod.health.impulse
        if "imu" in faults:
            isolated = pod.health.failed
            failover &= isolated == 1 and active == (sample,)
        snap = Snapshot(
            now,
            radar,
            now,
            objects,
            active,
            now,
            fix,
            light,
            "monsoon" if drop else "highway",
            (20, 20 - drop),
            failed_imu=pod.health.failed,
            thermal=pod.thermal.state,
        )
        packet, _ = pod.fusion.step(snap, now + 500)
        fcw = any(t.kind == Kind.FCW for t in packet.threats)
        alarm |= fcw
        log.append(
            dict(
                at_us=now,
                points=len(radar.points),
                range_m=radar.points[0].range_m if radar.points else None,
                state=packet.state.name,
                fcw=fcw,
                imu_count=len(active),
                seq=packet.seq,
            )
        )
    if "tlv" in faults:
        recovery["tlv"] = stream_ok and parser.rejected == 1
    if "shock" in faults:
        recovery["shock"] = impulse and not pod.health.above_threshold
    if "imu" in faults:
        for i in range(8):
            sample = motion(now + (i + 1) * 5000, 1)
            pod.health.update((sample, sample), sample.edge_us)
        recovery["imu"] = failover and pod.health.failed is None
    if "monsoon" in faults:
        latch = pod.fusion.wet
        dry = [latch.update(now + j * 25000, 0) for j in range(1, 9)]
        recovery["monsoon"] = (
            not alarm
            and all(row["state"] == State.RADAR_BLOCKED.name for row in log)
            and dry == [True] * 7 + [False]
        )
    if "glare" in faults:
        for _ in range(4):
            restored = pod.light.update(1000)
        recovery["glare"] = light == "glare" and restored == "day" and not (alarm and returns < 3)
    if "thermal" in faults:
        # Latching is the safe outcome. A new independent trial requires a simulated cold reset.
        recovery["thermal"] = (
            not alarm
            and modes == ["normal", "dim", "audio", "off", "off"]
            and pod.thermal.state == "off"
        )
        pod.thermal = ThermalGuard()
    return dict(
        km=km,
        badge=BADGE,
        speed_mps=speed,
        events=sorted(faults),
        recovered=recovery,
        temp_modes=modes,
        g=shock,
        lux=lux,
        rain_mm_h=50 if drop else 0,
        snr_drop_db=drop,
        isolated_imu=isolated,
        gnss=pod.navigation,
        rejected=parser.rejected,
        truth=truth,
        camera_candidate=camera,
        fcw=alarm,
        frames=log,
    )


def run(output: TextIO | None = None, *, seed: int = 2944) -> dict[str, Any]:
    rng = random.Random(seed)
    fusion, _ = scenario()
    pod = PodRuntime(TimeSync(), fusion, YOLO, mock_head, Session(42))
    counts: Counter[str] = Counter()
    recovered: Counter[str] = Counter()
    errors = []
    false = missed = truth = triggered = 0
    now = 1000000
    for km in range(1, 10001):
        try:
            row = window(pod, km, now, rng)
        except (ValueError, RuntimeError, ArithmeticError, IndexError) as exc:
            errors.append(dict(km=km, error=str(exc)))
            if output:
                output.write(json.dumps(dict(errors[-1], badge=BADGE)) + "\n")
            now += 100000000
            continue
        now += round(1e9 / row["speed_mps"])
        counts.update(row["events"])
        recovered.update(name for name, ok in row["recovered"].items() if ok)
        truth += row["truth"]
        triggered += row["fcw"]
        false += int(row["fcw"] and not row["truth"])
        missed += int(not row["fcw"] and row["truth"])
        if output:
            output.write(json.dumps(row, allow_nan=False, separators=(",", ":")) + "\n")
    rate = false / 100
    return result(
        dict(
            crashes=not errors,
            fcw=rate < 1 and triggered > false,
            recovery=set(counts) == set(RATES) and counts == recovered,
        ),
        km=10000,
        seed=seed,
        hud_enabled=False,
        crashes=len(errors),
        errors=errors[:10],
        events=dict(counts),
        recovered=dict(recovered),
        recovery_pct=100 * recovered.total() / max(1, counts.total()),
        false_fcw=false,
        false_per_100km=rate,
        positive_windows=truth,
        missed=missed,
        triggered=triggered,
    )
