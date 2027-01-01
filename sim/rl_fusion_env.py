"""Synthetic advisory proposals. Labels supervise reward and scoring only, never the controller."""

import argparse
import asyncio
import json
import multiprocessing as mp
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from random import Random
from time import perf_counter_ns
from typing import Any

import numpy as np

from pod.bench.companion import peripheral
from pod.bench.fusion import Fusion
from pod.bench.loop import closed_loop, scenario
from pod.bench.rl_policy import Evidence, Proposal, load, shield
from protocol.hazard_packet import Kind

TRAIN_SEED = 2944
TEST_SEED = 8161
EPISODES = 1000


def episode(rng: Random) -> tuple[bool, list[Evidence]]:
    """Three camera ticks. Confirmation can only arrive on tick three."""
    genuine = rng.random() < 0.55
    lux = rng.uniform(50001, 95000) if rng.random() < 0.42 else rng.uniform(300, 40000)
    glare = lux > 50000
    mapped = rng.random() < (0.55 if genuine else 0.05)
    match = rng.random() < (0.978 if genuine else 0.08)
    score = rng.betavariate(6, 1.5) if genuine else rng.betavariate(2, 3)
    return genuine, [
        Evidence(
            float(np.clip(0.5 + 0.5 * score + rng.gauss(0, 0.025), 0.5, 1)),
            glare,
            match and tick == 2,
            mapped,
            tick + 1,
        )
        for tick in range(3)
    ]


def reward(genuine: bool, e: Evidence, retain: bool) -> float:
    if genuine:
        return 1 if retain else -5
    if not retain:
        return 1
    return -20 if e.glare and not e.radar_confirmed else -1


def train(torch: Any) -> Any:
    """Offline Double-DQN on transitions collected with a uniform behavior policy."""
    torch.manual_seed(TRAIN_SEED)
    rng = Random(TRAIN_SEED)
    online = torch.nn.Sequential(
        torch.nn.Linear(5, 24),
        torch.nn.ReLU(),
        torch.nn.Linear(24, 16),
        torch.nn.ReLU(),
        torch.nn.Linear(16, 2),
    )
    target = deepcopy(online).eval()
    optimizer = torch.optim.Adam(online.parameters(), lr=0.004)
    transitions = []
    for _ in range(4000):
        truth, path = episode(rng)
        for t, e in enumerate(path):
            a = rng.randrange(2)
            transitions.append(
                [
                    *e.vector(),
                    a,
                    reward(truth, e, bool(a)),
                    *path[min(t + 1, 2)].vector(),
                    float(t < 2),
                ]
            )
    replay = torch.tensor(transitions, dtype=torch.float32)
    for step in range(1200):
        batch = replay[torch.randint(len(replay), (128,))]
        prediction = online(batch[:, :5]).gather(1, batch[:, 5:6].long())
        with torch.no_grad():
            future = batch[:, 7:12]
            selected = online(future).argmax(1, keepdim=True)
            value = batch[:, 6:7] + 0.85 * batch[:, 12:] * target(future).gather(1, selected)
        loss = torch.nn.functional.mse_loss(prediction, value)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(online.parameters(), 5.0)
        optimizer.step()
        if (step + 1) % 50 == 0:
            target.load_state_dict(online.state_dict())
    return online.eval()


def verify_episodes(propose: Proposal) -> dict[str, Any]:
    """Compare raw proposals separately from the deterministic, shielded wire packets."""
    rng = Random(TEST_SEED)
    counts: Counter[str] = Counter()
    elapsed = []
    base, frames = scenario()
    for _ in range(EPISODES):
        genuine, path = episode(rng)
        final = path[-1]
        start = perf_counter_ns()
        retain = propose(final)
        elapsed.append(perf_counter_ns() - start)
        label = "genuine" if genuine else "glare_false" if final.glare else "other_false"
        counts[label] += 1
        counts["retained_" + label] += int(retain)
        if not final.radar_confirmed and shield(
            Kind.POTHOLE, eligible=True, evidence=final, policy=propose
        ):
            counts["violations"] += 1

        # Pair an identical radar FCW and an optional surface proposal.
        baseline = Fusion(base.calibration, base.tracker.mount, 42)
        controller = Fusion(base.calibration, base.tracker.mount, 42, policy=propose)
        for i, e in enumerate(path):
            s = frames[i]
            reading = replace(
                s,
                objects=(s.objects[0], replace(s.objects[1], score=e.confidence)),
                radar=replace(
                    s.radar, points=s.radar.points if final.radar_confirmed else s.radar.points[:1]
                ),
                fix=replace(s.fix, near=("pothole",) if e.mapped else ()),
                light="glare" if e.glare else "day",
                lux=60000 if e.glare else 1000,
                obscured=e.glare,
                profile="highway",
            )
            ref = baseline.step(reading, s.at_us + 500)[0]
            actual = controller.step(reading, s.at_us + 500)[0]
            expected = tuple(t for t in ref.threats if t.kind == Kind.FCW)
            locked = tuple(t for t in actual.threats if t.kind == Kind.FCW)
            counts["fcw_before"] += len(expected)
            counts["fcw_after"] += len(locked)
            counts["violations"] += int(
                expected != locked
                or any(t not in ref.threats for t in actual.threats)
                or peripheral(ref) != peripheral(actual)
                or (i < 2 and bool(actual.threats))
                or (e.glare and any(t.kind == Kind.POTHOLE for t in actual.threats))
            )
            for which, packet in (("before", ref), ("after", actual)):
                counts[f"{which}_{label}"] += sum(t.kind == Kind.POTHOLE for t in packet.threats)
    sil = asyncio.run(closed_loop(policy=propose))
    return dict(
        episodes=EPISODES,
        seed=TEST_SEED,
        counts=dict(counts),
        genuine_retention=counts["retained_genuine"] / counts["genuine"],
        glare_false_reduction=1 - counts["retained_glare_false"] / counts["glare_false"],
        eligible_retention=counts["after_genuine"] / counts["before_genuine"],
        shield_violations=counts["violations"],
        foveal_px=sil["foveal_pixels"],
        cutoff_us=sil["modeled_watchdog_cutoff_us"],
        latency_p95_ms=float(np.percentile(elapsed, 95) / 1e6),
        latency_max_ms=max(elapsed) / 1e6,
    )


def _parity_cases() -> list[Evidence]:
    return [Evidence(0.55 + 0.08 * i, bool(i % 2), i >= 3, bool(i % 3)) for i in range(6)]


def _train_export(path: Path) -> tuple[str, list[list[list[float]]]]:
    """Keep the trainer's thread pools, allocator and RNG out of the pod process."""
    torch = import_module("torch")
    torch.set_num_threads(1)
    model = train(torch)
    torch.onnx.export(
        model,
        torch.zeros(1, 5),
        str(path),
        input_names=["state"],
        output_names=["q"],
        opset_version=17,
        dynamo=False,
        external_data=False,
    )
    with torch.no_grad():
        scores = [
            model(torch.tensor([e.vector()], dtype=torch.float32)).tolist()
            for e in _parity_cases()
        ]
    return sha256(path.read_bytes()).hexdigest(), scores


def run(out: Path) -> dict[str, Any]:
    """Join the offline trainer before measuring the same exported CPU policy."""
    out.mkdir(parents=True, exist_ok=False)
    path = out / "advisory.onnx"
    with ProcessPoolExecutor(max_workers=1, mp_context=mp.get_context("spawn")) as pool:
        digest, scores = pool.submit(_train_export, path).result()
    ort = import_module("onnxruntime")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError("policy changed after export")
    policy = load(path, digest)
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    session = ort.InferenceSession(raw, sess_options=options, providers=["CPUExecutionProvider"])
    parity = 0
    for e, expected in zip(_parity_cases(), scores, strict=True):
        x = np.asarray([e.vector()], dtype=np.float32)
        q = np.asarray(expected, dtype=np.float32)
        (actual,) = session.run(None, {"state": x})
        np.testing.assert_allclose(actual, q, atol=1e-5, rtol=1e-5)
        parity += int(policy(e) == bool(q.argmax()))
    # Use the same temporary Windows scheduling hint as the SIL packet writer.
    # The wall-clock samples still include preemption and all policy calls.
    from pod.bench.scheduling import bench_writer

    with bench_writer():
        result = verify_episodes(policy)
    c = result["counts"]
    passed = bool(
        result["genuine_retention"] >= 0.95
        and result["eligible_retention"] >= 0.95
        and result["glare_false_reduction"] >= 0.8
        and result["shield_violations"] == 0
        and c["fcw_after"] == c["fcw_before"] == EPISODES
        and result["foveal_px"] == 0
        and 0 < result["cutoff_us"] <= 8000
        and parity == 6
        and len(raw) < 100000
        and result["latency_p95_ms"] < 0.2
    )
    result.update(
        passed=passed,
        bytes=len(raw),
        sha256=digest,
        parity=parity,
        training_seed=TRAIN_SEED,
        scope="SIL_ONLY",
        physical="PHYSICAL_GATE_OPEN",
    )
    (out / "evaluation.json").write_text(
        json.dumps(result, indent=2, allow_nan=False), encoding="utf8"
    )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    result = run(p.parse_args().out)
    print(json.dumps(result))
    raise SystemExit(int(not result["passed"]))
