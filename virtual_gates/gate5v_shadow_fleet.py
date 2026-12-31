"""Distance-stratified Monte Carlo. No display, radio, GATT or vehicle actuator is opened."""

import json
import random
import struct
from collections import Counter
from hashlib import sha256
from pathlib import Path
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


def classify(truth: bool, alarm: bool, vetoes: list[str], camera: bool) -> tuple[str, str]:
    """Classify from the observed withdrawal, never from a missing detection alone."""
    if alarm:
        return ("HIT" if truth else "FALSE_FCW"), "CONFIRMED"
    if not truth:
        return "TRUE_NEGATIVE", "NO_HAZARD"
    if vetoes:
        return "SAFETY_VETOED", vetoes[0]
    return "TRUE_MISS", "NO_CAMERA_CANDIDATE" if not camera else "UNCONFIRMED_TRACK"


def window(
    pod: PodRuntime, km: int, at: int, rng: random.Random, retry: random.Random
) -> dict[str, Any]:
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
    camera_probability = 0.94 if truth else 0.22 if "glare" in faults else 0.012
    camera = rng.random() < camera_probability
    returns = 3 if truth else rng.choices([0, 1, 2, 3], weights=[80, 12, 7, 1])[0]
    box = Detection("pedestrian", 0.98, (270, 260, 370, 380))
    visible = camera
    parser = RadarStream()
    log = []
    alarm = False
    stream_ok = True
    failover = True
    isolated = None
    impulse = False
    for i in range(6):
        if i == 3:
            # Only a sensor-driven request extends the encounter. No truth
            # input to the policy. Include sustained clutter on exactly the
            # same terms. Simulate one fresh three-frame burst at 75–125 ms.
            if not pod.fusion.request_reacquisition:
                break
            # Sensitivity assumption: half the optical dropouts persist.
            # Otherwise repeat the original conditional camera draw. Retain
            # even false radar tracks throughout the extra burst.
            visible = retry.random() >= 0.5 and retry.random() < camera_probability
        now = at + 500000 + i * 25000
        index = 6 * km + i
        raw = bytearray(radar_bytes(index))
        distance = 20 - i * 0.25 + (rng if i < 3 else retry).uniform(-0.05, 0.05)
        struct.pack_into("<f", raw, 52, distance)
        if "tlv" in faults and i == 0:
            bad = bytearray(raw)
            struct.pack_into("<I", bad, 44, 0xFFFFFFFF)
            stream_ok = not parser.feed(bytes(bad))
        if i >= returns and i < 3:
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
            (box,) if visible else (),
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
                camera_candidate=visible,
                request_reacquisition=pod.fusion.request_reacquisition,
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
        recovery["imu"] = failover and not alarm and pod.health.failed is None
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
    vetoes = []
    if drop >= 2 and all(f["state"] == "RADAR_BLOCKED" for f in log):
        vetoes.append("WET_RADOME")
    if "off" in modes:
        vetoes.append("THERMAL_LATCH")
    if isolated is not None and all(f["imu_count"] == 1 for f in log):
        vetoes.append("SINGLE_IMU")
    outcome, reason = classify(truth, alarm, vetoes, visible)
    return dict(
        outcome=outcome,
        reason=reason,
        vetoes=vetoes,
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


# This read-only reference is used *after* scoring, never for sensor generation.
BASELINE_SHA256 = "f2045a96f5ec06ab825ba6ae7869df2ef94024ac654d3ac9b2e99660523400e8"


def baseline_rows(path: Path) -> list[dict[str, Any]]:
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != BASELINE_SHA256:
        raise ValueError("expected the unmodified 03bf707 shadow replay")
    return [json.loads(line) for line in raw.splitlines()]


def compare(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    for k in ("km", "speed_mps", "truth", "events", "g", "lux", "snr_drop_db", "camera_candidate"):
        if old[k] != new[k]:
            raise ValueError(f"unpaired inputs at {new['km']}: {k}")
    for a, b in zip(old["frames"], new["frames"][:3], strict=True):
        if any(a[k] != b[k] for k in ("at_us", "range_m", "points", "imu_count")):
            raise ValueError("original radar or IMU sample changed")
    vetoes = []
    if all(f["state"] == "RADAR_BLOCKED" for f in old["frames"]) and old["snr_drop_db"] >= 2:
        vetoes.append("WET_RADOME")
    if "off" in old["temp_modes"]:
        vetoes.append("THERMAL_LATCH")
    # The old fusion path did transmit while a single IMU was isolated.
    outcome, reason = classify(old["truth"], old["fcw"], vetoes, old["camera_candidate"])
    return dict(outcome=outcome, reason=reason, fcw=old["fcw"], vetoes=vetoes)


def score(outcomes: Counter[str], reasons: Counter[str]) -> dict[str, Any]:
    eligible = outcomes["HIT"] + outcomes["TRUE_MISS"]
    positives = eligible + outcomes["SAFETY_VETOED"]
    return dict(
        outcomes=dict(outcomes),
        miss_reasons=dict(reasons),
        non_vetoed=eligible,
        recall_pct=100 * outcomes["HIT"] / max(1, eligible),
        all_positive_recall_pct=100 * outcomes["HIT"] / max(1, positives),
    )


def run(
    output: TextIO | None = None, *, seed: int = 2944, baseline: Path | None = None
) -> dict[str, Any]:
    rng = random.Random(seed)
    retry = random.Random(f"reacquire-{seed}")
    previous = baseline_rows(baseline) if baseline is not None else []
    fusion, _ = scenario()
    pod = PodRuntime(TimeSync(), fusion, YOLO, mock_head, Session(42))
    counts: Counter[str] = Counter()
    recovered: Counter[str] = Counter()
    outcomes: Counter[str] = Counter()
    reasons: Counter[str] = Counter()
    before: Counter[str] = Counter()
    old_reasons: Counter[str] = Counter()
    errors = []
    requests = early_hits = extra_hits = veto_breaches = 0
    now = 1000000
    for km in range(1, 10001):
        try:
            row = window(pod, km, now, rng, retry)
        except (ValueError, RuntimeError, ArithmeticError, IndexError) as exc:
            errors.append(dict(km=km, error=str(exc)))
            if output:
                output.write(json.dumps(dict(errors[-1], badge=BADGE)) + "\n")
            now += 100000000
            continue
        now += round(1e9 / row["speed_mps"])
        counts.update(row["events"])
        recovered.update(name for name, ok in row["recovered"].items() if ok)
        outcomes[row["outcome"]] += 1
        if row["truth"] and not row["fcw"]:
            reasons[row["reason"]] += 1
        requests += int(len(row["frames"]) > 3)
        veto_breaches += int(bool(row["vetoes"]) and row["fcw"])
        if row["outcome"] == "HIT":
            if any(f["fcw"] for f in row["frames"][:3]):
                early_hits += 1
            else:
                extra_hits += 1
        if previous:
            prior = compare(previous[km - 1], row)
            row["before"] = prior
            before[prior["outcome"]] += 1
            if row["truth"] and not prior["fcw"]:
                old_reasons[prior["reason"]] += 1
        if output:
            output.write(json.dumps(row, allow_nan=False, separators=(",", ":")) + "\n")
    false = outcomes["FALSE_FCW"]
    rate = false / 100
    after = score(outcomes, reasons)
    total = after["non_vetoed"] + outcomes["SAFETY_VETOED"]
    return result(
        dict(
            crashes=not errors and outcomes.total() == 10000,
            fcw=rate < 1 and outcomes["HIT"] > 0,
            recovery=set(counts) == set(RATES) and counts == recovered and veto_breaches == 0,
            recall=after["recall_pct"] >= 95,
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
        positive_windows=total,
        missed=total - outcomes["HIT"],
        triggered=outcomes["HIT"] + false,
        before=score(before, old_reasons) if previous else None,
        baseline_sha256=BASELINE_SHA256 if previous else None,
        reacquisitions=requests,
        first_burst_hits=early_hits,
        extra_hits=extra_hits,
        first_burst_recall_pct=100 * early_hits / max(1, after["non_vetoed"]),
        veto_breaches=veto_breaches,
        **after,
    )
