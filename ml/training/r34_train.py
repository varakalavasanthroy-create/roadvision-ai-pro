"""Two private T4s. Only reviewed, redacted fleet frames and pinned synthetic replay."""

import argparse
import json
import os
from importlib import import_module
from pathlib import Path
from typing import Any

from ml.training import glare, r34
from ml.training.metrics import overlap
from ml.training.r34_data import benchmark, fleet, grants, mix
from ml.training.synthetic import CLASSES, Row
from pod.bench.edge import R34, SIDE, decode
from scripts.hardware.indian_data import example


def batch(torch: Any, rows: list[Row], device: Any) -> tuple[Any, list[Row]]:
    inputs = []
    labels = []
    for row in rows:
        rgb, targets = example(row)
        inputs.append(torch.from_numpy(rgb).permute(2, 0, 1))
        classes = [int(b[0]) for b in targets]
        boxes = [[(left + r) / 2, (t + b) / 2, r - left, b - t] for _, left, t, r, b in targets]
        labels.append(
            dict(
                class_labels=torch.tensor(classes, dtype=torch.long, device=device),
                boxes=torch.tensor(boxes, device=device, dtype=torch.float32).reshape(-1, 4),
            )
        )
    return torch.stack(inputs).to(device).float() / 255, labels


def infer(torch: Any, model: Any, rows: list[Row], device: int) -> list[list[list[float]]]:
    result = []
    model.eval()
    with torch.inference_mode():
        for i in range(0, len(rows), 4):
            x, _ = batch(torch, rows[i : i + 4], device)
            outputs = model(x)
            arrays = outputs.logits.cpu().numpy(), outputs.pred_boxes.cpu().numpy()
            for j in range(len(x)):
                boxes = decode(R34, [a[j : j + 1] for a in arrays])
                result.append(
                    [
                        [*(v / SIDE for v in b.xyxy), b.score, float(CLASSES.index(b.label))]
                        for b in boxes
                    ]
                )
    return result


def recall(rows: list[Row], outputs: list[list[list[float]]], *, threshold: float = 0.25) -> Row:
    """One-to-one matches at the selected confidence and IoU .50. Count each false detection."""
    totals = [0] * len(CLASSES)
    hits = totals.copy()
    extras = 0
    for row, detections in zip(rows, outputs, strict=True):
        _, targets = example(row)
        for k, *_ in targets:
            totals[int(k)] += 1
        for x, y, r, b, score, k in detections:
            if score < threshold:
                continue
            iou, index = max(
                ((overlap([x, y, r, b], t[1:]), i) for i, t in enumerate(targets) if t[0] == k),
                default=(0.0, -1),
            )
            if iou >= 0.5:
                hits[int(k)] += 1
                targets.pop(index)
            else:
                extras += 1
    return dict(classes=CLASSES, targets=totals, hits=hits, extras=extras)


def retained(stats: Row) -> bool:
    return bool(stats["pedestrian_frames"] == 120 and 105 <= stats["pedestrian_hits"] <= 120)


def train(a: argparse.Namespace) -> None:
    torch = import_module("torch")
    dist = torch.distributed
    rank = int(os.environ["LOCAL_RANK"])
    if (
        int(os.environ["WORLD_SIZE"]) != 2
        or rank not in (0, 1)
        or torch.cuda.device_count() != 2
        or not all("T4" in torch.cuda.get_device_name(i) for i in range(2))
        or a.epochs < 1
    ):
        raise ValueError("launch torchrun on private T4 x2")
    torch.cuda.set_device(rank)
    torch.manual_seed(34)
    dist.init_process_group("nccl")
    try:
        if rank == 0:
            a.out.mkdir(mode=0o700, parents=True, exist_ok=False)
            report = glare.prepare(a.out / "replay", [120, 5, 120])
            (a.out / "inventory.json").write_text(json.dumps(report), encoding="utf8")
        dist.barrier()
        report = json.loads((a.out / "inventory.json").read_bytes())
        replay = glare.select(a.out / "replay", report, "glare")
        sha = report["index_sha256"]
        training_replay = [
            dict(row, source="CARLA-synthetic", split="train") for row in replay["train"]
        ]
        seen = {r["sha"] for part in replay.values() for r in part}
        real = fleet(a.data, a.registry, a.pin, sha, seen)
        physics_sha = None
        if a.physics:
            from ml.training.physics_replay import prepare

            training_replay, physics_sha = prepare(training_replay, a.out / f"weather-{rank}")
            reviewed = grants(a.data, a.registry, a.pin, sha)
            if any(
                g["synthetic_replay"].get("physics_sha256") != physics_sha
                for g in reviewed.values()
            ):
                raise ValueError("independent weather replay review missing")
        model = r34.detector(a.weights).to(rank)
        ddp = torch.nn.parallel.DistributedDataParallel(
            model, device_ids=[rank], find_unused_parameters=True
        )
        opt = torch.optim.AdamW(model.parameters(), lr=1e-5, weight_decay=1e-4)
        scaler = torch.amp.GradScaler("cuda")
        history = []
        for epoch in range(a.epochs):
            grants(a.data, a.registry, a.pin, sha)
            ddp.train()
            rows = mix(real["train"], training_replay, epoch)
            losses = []
            for start in range(rank * 10, len(rows), 20):
                opt.zero_grad(set_to_none=True)
                for offset in range(start, start + 10, 2):
                    x, y = batch(torch, rows[offset : offset + 2], rank)
                    with torch.autocast("cuda", dtype=torch.float16):
                        loss = ddp(x, labels=y).loss
                    if not torch.isfinite(loss):
                        raise ValueError("non-finite training loss")
                    scaler.scale(loss / 5).backward()
                    losses.append(loss.detach().float())
                scaler.unscale_(opt)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(opt)
                scaler.update()
            mean = torch.stack(losses).mean()
            dist.all_reduce(mean)
            history.append(
                dict(
                    epoch=epoch + 1,
                    loss=mean.item() / 2,
                    real=len(rows) * 7 // 10,
                    synthetic=len(rows) * 3 // 10,
                )
            )
            if rank == 0:
                print(history[-1], flush=True)
        dist.barrier()
    finally:
        dist.destroy_process_group()
    if rank != 0:
        return
    del ddp, opt, scaler
    records = grants(a.data, a.registry, a.pin, sha)
    holdout = replay["evaluation"]
    diagnostics = glare.diagnostics(holdout, infer(torch, model, holdout, rank))
    summary: Row = dict(
        history=history,
        replay_sha256=sha,
        physics_sha256=physics_sha,
        registry_sha256=a.pin,
        retention=diagnostics,
        passed_retention=retained(diagnostics),
        release="PHYSICAL_GATE_OPEN",
        benchmark="EVAL_ONLY_PENDING",
        primary=r34.PRIMARY,
    )
    result = a.out / "training.json"
    if not retained(diagnostics):
        result.write_text(json.dumps(summary, allow_nan=False))
        raise RuntimeError("retention below 105/120, no checkpoint or export")
    tests = real["evaluation"]
    summary["fleet"] = recall(tests, infer(torch, model, tests, rank))
    if a.benchmark:
        evaluation = benchmark(a.benchmark, records, seen)
        summary["benchmark"] = dict(
            scope="EVAL_ONLY", **recall(evaluation, infer(torch, model, evaluation, rank))
        )
    grants(a.data, a.registry, a.pin, sha)
    summary["export"] = r34.export_six(model, a.out)
    import_module("safetensors.torch").save_model(model, str(a.out / "candidate.safetensors"))
    result.write_text(json.dumps(summary, indent=2, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "registry", "weights", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--pin", required=True)
    p.add_argument("--epochs", type=int, default=12)
    p.add_argument("--physics", action="store_true")
    p.add_argument("--benchmark", type=Path)
    train(p.parse_args())
