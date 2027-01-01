"""Local-only 250-frame replay. Inputs and generated evidence stay under the ignored build directory."""

import asyncio
import ctypes
import hashlib
import json
import os
import zipfile
from collections import Counter
from dataclasses import replace
from pathlib import Path
from time import perf_counter_ns

import cv2
import numpy as np

from pod.bench.companion import PX_PER_DEG
from pod.bench.edge import R34
from pod.bench.loop import (
    Companion,
    Loopback,
    PacketBuffer,
    Session,
    repeat_packets,
    scenario,
    send,
)
from pod.bench.process_loop import SafetyRuntime, run_safety
from pod.bench.vision_worker import VisionWorker
from sim.rl_fusion_v3 import Observation, ShieldedPolicy

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "build/full_virtual_prehardware_v3"
UNIFIED = ROOT / "build/rnd_all_zips_prehardware/unified_6class"
MODEL = OUTPUT / "r34_mixed_v3.onnx"
cv2.setNumThreads(1)


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save(name, **fields):
    (OUTPUT / name).write_text(
        json.dumps(
            dict(track=read(OUTPUT / "fit.json")["track"], **fields),
            indent=2,
            allow_nan=False,
        )
    )


def affinity(sender):
    if os.name != "nt" or (os.cpu_count() or 1) < 8:
        return
    k = ctypes.windll.kernel32
    mask = 0x3C if sender else ((1 << os.cpu_count()) - 1) & ~0x3C
    if sender:
        # Above-normal for this short-lived sender only, never real-time class.
        k.SetPriorityClass(ctypes.c_void_p(-1), 0x8000)
    if mask > 0 and mask.bit_length() <= 64:
        k.SetProcessAffinityMask(ctypes.c_void_p(-1), ctypes.c_size_t(mask))


def images():
    return read(OUTPUT / "replay_manifest.json")["rows"]


def frame(row, i):
    if row["source"] == "mumbai":
        with zipfile.ZipFile(OUTPUT.parents[2] / "datasets/datamumbai.zip") as z:
            b = z.read(row["member"])
    else:
        base = (UNIFIED / "images/val").resolve()
        path = (base / row["file_name"]).resolve()
        if not path.is_relative_to(base):
            raise ValueError("frame outside local replay scope")
        b = path.read_bytes()
    if hashlib.sha256(b).hexdigest() != row["sha256"]:
        raise ValueError("replay frame digest mismatch")
    rgb = cv2.resize(
        cv2.imdecode(
            np.frombuffer(b, dtype=np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION
        ),
        (640, 640),
    )[:, :, ::-1].copy()
    if i >= 225:
        y, x = np.ogrid[:640, :640]
        plume = sum(
            350 * np.exp(-((x - 405 - 20 * side - i % 35) ** 2 + (y - 318) ** 2) / 200)
            for side in (-1, 1)
        )
        rgb = (rgb * 0.28 + plume[:, :, None]).clip(0, 255).astype(np.uint8)
    return rgb


class Load:
    def __init__(self, rows):
        self.rows = rows

    def prepare(self):
        affinity(False)
        self.frames = [frame(r, i) for i, r in enumerate(self.rows)]

    def __call__(self, i):
        return self.frames[i].copy()


def stats(a):
    return dict(
        count=len(a),
        mean=float(np.mean(a)),
        p95=float(np.percentile(a, 95)),
        p99=float(np.percentile(a, 99)),
        maximum=float(max(a)),
        over10=int(sum(x > 10 for x in a)),
    )


def central(buf):
    y, x = np.nonzero(np.unpackbits(np.frombuffer(buf, np.uint8)).reshape(480, 640))
    return int((np.hypot(x - 320, y - 240) <= 5 * PX_PER_DEG).sum())


async def trial(worker):
    fusion, samples = scenario()
    safety = SafetyRuntime(fusion, worker)
    buffers = []
    session = Session(42)
    receiver = Companion(session, buffers.append)
    transport = Loopback(receiver, 0)
    slot = PacketBuffer()
    times = []
    delays = []
    radio = []
    state = Counter()
    locks = []
    ticks = []
    expirations = 0
    max_age = 0
    policy = ShieldedPolicy()

    def acquire(i, t):
        # Independent synthetic radar stream. Do not attach labels from unpaired images.
        s = samples[0]
        pt = s.radar.points[0]
        rad = replace(
            s.radar, frame_id=i + 1, points=(replace(pt, forward_m=25.0 - (i % 64) * 0.25),)
        )
        ticks.append(t)
        return replace(
            s,
            at_us=t,
            radar=rad,
            imu=tuple(replace(m, edge_us=m.edge_us + t - s.at_us) for m in s.imu),
            fix_us=t - 25000 * (i % 4),
            light="glare" if i >= 320 else "day",
            reference=(20, 16 if i in (190, 191) else 20),
        )

    async def tx(p, due):
        nonlocal expirations, max_age
        t = perf_counter_ns()
        transport.now = t // 1000 + 6000
        previous = receiver.receiver.packet
        if previous is not None:
            max_age = max(max_age, transport.now - previous.observed_us)
            if receiver.receiver.stale(transport.now):
                expirations += 1
                receiver.tick(transport.now)
        await send(transport, session, p, slot)
        end = perf_counter_ns()
        assert len(slot.wire) == 64
        times.append((end - t) / 1e6)
        delays.append((end - due * 1000) / 1e6 + 6.0)
        radio.append(receiver.accepted)
        state[p.state.name] += 1

    def camera(i, t):
        worker.offer_reference(t, i)
        # Record only the decision. The advisory experiment has no TX authority.
        locks.append(bool(safety.latest and safety.latest.threats))

    def shadow(i, locked):
        obs = Observation(
            2.0,
            20.0,
            0.0,
            0.3 if i >= 200 else 0.9,
            55000.0 if i >= 200 else 500.0,
            20.0,
            43.0 if i == 249 else 38.0,
            False,
            0.1,
        )
        return policy.decide(obs, fcw_locked=locked)

    from pod.bench.process_loop import bench_window

    before = list(worker.stats)
    with bench_window():
        await run_safety(safety, 250, acquire, tx, camera)
    if len(ticks) != 400 or len(times) != 250 or not worker.process.is_alive():
        raise RuntimeError("incomplete replay")
    # Run shadow inference outside the safety writer's deadline window.
    calls = [shadow(i, locked) for i, locked in enumerate(locks)]
    return dict(
        host=stats(times),
        service_with_ble=stats([x + 6 for x in times]),
        schedule_with_ble=stats(delays),
        watchdog_expirations=expirations,
        max_observation_age_ms=max_age / 1000,
        accepted=sum(radio),
        central=sum(central(buf) for buf in buffers),
        lit=sum(any(buf) for buf in buffers),
        states=state,
        n_inferred=worker.stats[0] - before[0],
        detections=worker.stats[1] - before[1],
        radar_ticks=len(ticks),
        stale=safety.stale,
        fresh=safety.fresh,
        invalid=safety.invalid,
        cutoff_ms=calls[-1].cutoff_ms,
        shadow_sources=Counter(x.source for x in calls),
    )


def main():
    rows = images()
    # Read all 250 before starting deadlines. No image caching on disk.
    digests = [hashlib.sha256(frame(r, i).tobytes()).hexdigest() for i, r in enumerate(rows)]
    if len(rows) != 250 or digests != read(OUTPUT / "replay_sources.json")["frames"]:
        raise ValueError("unverified replay sequence")
    expected = read(OUTPUT / "fit.json")["sha256"]
    worker = VisionWorker(MODEL, expected, R34, gpu=True, load_frame=Load(rows))
    worker.start(timeout=600)
    affinity(True)
    runs = []
    try:
        isolated = asyncio.run(repeat_packets(1000))
        print(isolated)
        for i in range(3):
            result = asyncio.run(trial(worker))
            print(i, result, flush=True)
            runs.append(result)
            save("reference_trials.json", isolated=isolated, trials=runs)
    finally:
        worker.close()
    assert worker.process.exitcode == 0 and worker.stats[0] > 0
    save(
        "reference_replay.json",
        isolated=isolated,
        trials=runs,
        crashes=0,
        pid=os.getpid(),
        worker=worker.process.pid,
        overwrites=worker.frames.overwrites,
        busy=worker.frames.busy,
        images=250,
        unified=200,
        mumbai=50,
        simulated_glare=25,
        sender="25 Hz TX, 40 Hz simulated radar, 6 ms modeled BLE; service and schedule separate",
        mode="latest-only. Each source offered per trial, worker drops older frames. DQN shadow only.",
    )

    if any(
        trial["schedule_with_ble"]["maximum"] >= 10
        or trial["watchdog_expirations"]
        or trial["accepted"] != 250
        or trial["invalid"]
        or trial["central"]
        or not trial["fresh"]
        or not trial["lit"]
        for trial in runs
    ):
        raise SystemExit("Replay hold. Inspect reference_replay.json for timing and visibility.")


if __name__ == "__main__":
    main()
