"""Reproduce the local CPU-only Double DQN and compare with the static safety policy.

Run with the ML interpreter as python -m sim.rl_train. Outputs are isolated.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import time
from dataclasses import replace
from importlib import import_module
from typing import Any

import numpy as np

from sim.rl_fusion_v3 import (
    ACTIONS,
    OUT,
    STEPS,
    TRACK,
    WET_SSD,
    Observation,
    advisory_action,
    episode,
    session,
    shield,
    transition,
)


def train(torch: Any) -> tuple[Any, list[float]]:
    """Fixed exploratory replay, online argmax with delayed target estimates."""
    rng = random.Random(73)
    torch.manual_seed(73)
    torch.set_num_threads(1)
    nn = torch.nn

    def network() -> Any:
        return nn.Sequential(
            nn.Linear(12, 32), nn.ReLU(), nn.Linear(32, 16), nn.ReLU(), nn.Linear(16, len(ACTIONS))
        )

    online, target = network(), network()
    target.load_state_dict(online.state_dict())
    opt = torch.optim.Adam(online.parameters(), lr=0.003)
    replay = []
    for seed in range(2000):
        frames = episode(seed)
        temp = frames[0].obs.tmp112_temp_c
        for i, s in enumerate(frames):
            action = rng.randrange(len(ACTIONS))
            obs = replace(s.obs, tmp112_temp_c=temp)
            req = shield(obs, advisory_action(obs, action, fcw_locked=s.lock), fcw_locked=s.lock)
            reward, temp, _ = transition(replace(s, obs=obs), req)
            terminal = i == STEPS - 1 or req.cutoff_ms is not None
            successor = obs if terminal else replace(frames[i + 1].obs, tmp112_temp_c=temp)
            replay.append(
                (*obs.features(), action, reward, *successor.features(), float(not terminal))
            )
            if terminal:
                break
    samples = torch.tensor(replay, dtype=torch.float32)
    losses: list[float] = []
    for step in range(4200):
        batch = samples[torch.randint(len(samples), (128,))]
        x, a, r, nxt, cont = (
            batch[:, :12],
            batch[:, 12:13].long(),
            batch[:, 13],
            batch[:, 14:26],
            batch[:, 26],
        )
        with torch.no_grad():
            a2 = online(nxt).argmax(dim=1, keepdim=True)
            y = r + 0.80 * cont * target(nxt).gather(1, a2).flatten()
        pred = online(x).gather(1, a).flatten()
        # Regress expected cost. Clipping rare large misses to a unit gradient
        # obscures their asymmetric cost relative to frequent false warnings.
        loss = nn.functional.mse_loss(pred, y)
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(online.parameters(), 5)
        opt.step()
        if (step + 1) % 60 == 0:
            target.load_state_dict(online.state_dict())
            losses.append(float(loss.detach()))
    return online.eval(), losses


def predict(engine: Any, obs: Observation) -> Any:
    return engine.run(["q"], {"state": np.array([obs.features()], dtype="f")})[0]


def benchmark(
    engine: Any = None, *, legacy: bool = False, issued_ids: set[int] | None = None
) -> dict[str, float]:
    reward = 0.0
    glare = false = violations = missed = timely = closing = locks = genuine = issued = 0
    faults = hot = glare_genuine = foveal = 0
    max_cutoff = 0.0
    for seed in range(10000, 11000):
        frames = episode(seed)
        temp = frames[0].obs.tmp112_temp_c
        closing += int(frames[0].closing)
        genuine += int(frames[0].advisory)
        first_lock: bool | None = None
        latched = sent = flashed = dazzled = False
        for s in frames:
            obs = replace(s.obs, tmp112_temp_c=temp)
            latched |= temp >= 43
            action = 0 if engine is None else int(predict(engine, obs).argmax())
            if not legacy:
                action = advisory_action(obs, action, fcw_locked=s.lock)
            req = shield(obs, action, fcw_locked=s.lock, critical_fault=latched)
            foveal += req.foveal_pixels
            max_cutoff = max(max_cutoff, req.cutoff_ms or 0.0)
            if s.lock and first_lock is None:
                first_lock = s.timely
            if latched:
                faults += 1
            hot += int(temp > 41.5)
            violations += int(
                req.fcw != s.lock
                or req.foveal_pixels != 0
                or (latched and (req.cutoff_ms is None or req.cutoff_ms > 8))
                or (temp >= 42.3 and req.brightness_nits > 0)
                or (req.brightness_nits != 0 and not 5 <= req.brightness_nits <= 15)
                or (s.lock and temp < 42.3 and not latched and (req.throttle or req.duty != 1))
            )
            delta, temp, signal = transition(replace(s, obs=obs), req)
            reward += delta
            sent |= s.advisory and signal
            flashed |= s.nuisance and signal
            dazzled |= s.nuisance and signal and obs.veml7700_lux > 50000
        issued += int(sent)
        if sent and issued_ids is not None:
            issued_ids.add(seed)
        glare_genuine += int(sent and frames[0].obs.veml7700_lux > 50_000)
        false += int(flashed)
        glare += int(dazzled)
        if first_lock is not None:
            locks += 1
            timely += int(first_lock)
        elif frames[0].closing:
            missed += 1
    return dict(
        episodes=1000,
        genuine_in_glare=glare_genuine,
        foveal_pixels=foveal,
        max_cutoff_ms=max_cutoff,
        steps=1000 * STEPS,
        reward_per_episode=reward / 1000,
        glare_false_advisories=glare,
        false_advisories=false,
        genuine_advisory_scenes=genuine,
        genuine_advisories_issued=issued,
        closing_scenes=closing,
        d1_locked=locks,
        timely_locks=timely,
        missed_locks=missed,
        thermal_cutoff_ticks=faults,
        hot_ticks=hot,
        shield_violations=violations,
    )


def main() -> None:
    torch = import_module("torch")
    onnx = import_module("onnx")
    OUT.mkdir(exist_ok=True, parents=True)
    net, losses = train(torch)
    path = OUT / "policy_v3.onnx"
    torch.onnx.export(
        net,
        torch.zeros(1, 12),
        str(path),
        input_names=["state"],
        output_names=["q"],
        opset_version=17,
        dynamo=False,
    )
    model = onnx.load(str(path))
    onnx.helper.set_model_props(
        model, {"track": TRACK, "scope": "SIL_ONLY", "authority": "advisory_only"}
    )
    onnx.checker.check_model(model)
    blob = model.SerializeToString()
    path.write_bytes(blob)
    engine = session(blob)
    checks = []
    for seed in range(20000, 20006):
        obs = episode(seed)[0].obs
        ref = net(torch.tensor([obs.features()], dtype=torch.float32)).detach().numpy()
        test = predict(engine, obs)
        checks.append(float(np.max(np.abs(ref - test))))
        np.testing.assert_allclose(ref, test, atol=1e-5, rtol=1e-5)
    base_ids: set[int] = set()
    kept_ids: set[int] = set()
    static = benchmark(issued_ids=base_ids)
    rl = benchmark(engine, issued_ids=kept_ids)
    archive = OUT.parents[1] / "rnd_5agent_prehardware/rl/benchmark_v2.json"
    previous = json.loads(archive.read_bytes()) if archive.is_file() else {}
    times: dict[str, list[float]] = {"v3": []}
    inputs = [episode(30000 + i)[0].obs for i in range(1050)]
    for i, obs in enumerate(inputs):
        start = time.perf_counter_ns()
        predict(engine, obs)
        dt = time.perf_counter_ns() - start
        if i >= 50:
            times["v3"].append(dt / 1e6)
    timings = {
        name: dict(
            calls=len(t),
            mean_ms=float(np.mean(t)),
            median_ms=float(np.median(t)),
            p95_ms=float(np.percentile(t, 95)),
            p99_ms=float(np.percentile(t, 99)),
            max_ms=max(t),
            over_0_2_ms=sum(v >= 0.2 for v in t),
        )
        for name, t in times.items()
    }
    timing = timings["v3"]
    accepted = (
        rl["shield_violations"] == 0
        and len(base_ids) == 79
        and len(kept_ids & base_ids) >= 75
        and rl["glare_false_advisories"] <= 8
        and static["glare_false_advisories"] == 43
        and rl["d1_locked"] == static["d1_locked"] == 516
        and rl["timely_locks"] == static["timely_locks"]
        and len(blob) < 100000
        and timing["p99_ms"] < 0.2
        and timing["mean_ms"] < 0.2
        and math.isfinite(rl["reward_per_episode"])
    )
    report = dict(
        track=TRACK,
        status="PHYSICAL_GATE_OPEN",
        scope="SIL_ONLY",
        protocol="2000 training episodes seeds 0..1999. Paired evaluation seeds 10000..10999. 40 Hz.",
        v1=previous.get("v1"),
        v2=previous.get("double_dqn"),
        assumptions="Simulated track continuity, radar bearing errors and clipped ROI fractions. No field calibration.",
        retained_static_ids=len(base_ids & kept_ids),
        notes=[
            "Thermal cutoff is a modeled upper bound. No display control path.",
            "Static and learned controllers share the D1 lock. Misses include attenuated or blocked returns.",
            "Headless CPU latency includes encoding and ORT inference. Mean and p99 required below 0.2 ms.",
            "Advisory counts are episodes with at least one signal. D1 locks are upstream of optical inhibition.",
        ],
        torch=torch.__version__,
        ort=import_module("onnxruntime").__version__,
        wet_ssd_m=WET_SSD,
        bytes=len(blob),
        sha256=hashlib.sha256(blob).hexdigest(),
        static=static,
        double_dqn=rl,
        onnx_latency=timing,
        loss_every_60_updates=losses,
        parity_max_abs=checks,
        accepted=bool(accepted),
    )
    (OUT / "benchmark_v3.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
