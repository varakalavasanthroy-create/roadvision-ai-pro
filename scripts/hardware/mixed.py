"""Private D4 mixed training. No fallback, downloads, auto-promotion or dataset approvals."""

import argparse
import json
import os
import tempfile
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from ml.training import glare
from ml.training.detector import export
from ml.training.metrics import overlap
from ml.training.roadvision_train_pipeline import pins, preflight, verify_blob
from ml.training.synthetic import CLASSES, ROOT, Row, digest
from pod.bench.edge import RT, decode, ontology
from scripts.hardware.indian_data import example, replay_review, reviewed

CONFIG = ROOT / "config/mixed_real_synth.yaml"


def config() -> Row:
    cfg: Row = yaml.safe_load(CONFIG.read_bytes())
    if (
        cfg["model"] != "PekingU/rtdetr_v2_r18vd"
        or [cfg[k] for k in ("size", "real_per_gpu", "replay_per_gpu", "world_size")]
        != [640, 3, 1, 2]
        or not 0 < cfg["frozen_epochs"] < cfg["epochs"]
    ):
        raise ValueError("invalid mixed settings")
    ontology()
    return cfg


def schedule(real: list[Row], replay: list[Row], seed: int, rank: int) -> list[list[Row]]:
    """Each rank sees a disjoint triple per step. Shuffle before dropping the final incomplete batch."""
    if len(real) < 6 or rank not in (0, 1):
        raise ValueError("at least six reviewed training frames required")
    pool = {k: [r for r in replay if r.get("condition") == k] for k in ("fog", "glare")}
    if not all(pool.values()):
        raise ValueError("require both replay strata")
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(real))
    batches = []
    for step in range(len(order) // 6):
        start = step * 6 + rank * 3
        weather = ("fog", "glare")[(step + rank + seed) % 2]
        group = pool[weather]
        extra = group[int(rng.integers(len(group)))]
        batches.append([real[int(i)] for i in order[start : start + 3]] + [extra])
    return batches


def balance(real: list[Row]) -> list[float]:
    counts = np.bincount([int(b[0]) for r in real for b in r["targets"]], minlength=len(CLASSES))
    if len(counts) != 6 or min(counts) == 0:
        raise ValueError("need six real classes")
    weights = 1 / np.sqrt(counts)
    return [float(w) for w in weights / weights.mean()]


def load_detector(folder: Path) -> Any:
    """Load only the pinned local safetensors. Replace category-dependent layers only."""
    cfg = config()
    ref = next(p for p in pins() if p["name"] == cfg["model"])
    hf = import_module("transformers")
    for f in ("config.json", "model.safetensors"):
        verify_blob(folder / f, ref["files"][f])
    conf = hf.RTDetrV2Config.from_json_file(str(folder / "config.json"))
    conf.use_pretrained_backbone = False
    conf.anchor_image_size = None
    conf.id2label = dict(enumerate(CLASSES))
    conf.label2id = {c: i for i, c in enumerate(CLASSES)}
    conf.num_denoising = 20
    net = hf.RTDetrV2ForObjectDetection(conf)
    weights = import_module("safetensors.torch").load_file(
        str(folder / "model.safetensors"), device="cpu"
    )
    original = net.state_dict()
    # Safetensors stores shared decoder heads once. Populate their aliases.
    for key in original:
        if key not in weights:
            alias = (
                key.removeprefix("model.decoder.")
                if key.startswith("model.decoder.")
                else "model.decoder." + key
            )
            if alias in weights:
                weights[key] = weights[alias]
    replaced = {
        k for k in original if any(token in k for token in ("class_embed.", "enc_score_head."))
    }
    if (
        not replaced
        or set(weights) - set(original)
        or any(
            k not in weights or v.shape != weights[k].shape
            for k, v in original.items()
            if k not in replaced
        )
    ):
        raise ValueError("unreviewed backbone or decoder layout")
    diff = net.load_state_dict(
        {k: v for k, v in weights.items() if k not in replaced}, strict=False
    )
    if set(diff.missing_keys) != replaced or diff.unexpected_keys:
        raise ValueError("unmatched transfer weights")
    return net


def batch(rows: list[Row], torch: Any, device: Any) -> tuple[Any, list[Row]]:
    rgb = []
    labels = []
    for r in rows:
        im, boxes = example(r)
        rgb.append(im)
        b = torch.tensor(boxes, dtype=torch.float32, device=device).reshape(-1, 5)
        wh = b[:, 3:5] - b[:, 1:3]
        labels.append(
            {"class_labels": b[:, 0].long(), "boxes": torch.cat((b[:, 1:3] + wh / 2, wh), 1)}
        )
    return torch.from_numpy(np.stack(rgb)).permute(0, 3, 1, 2).contiguous().to(
        device
    ).float() / 255, labels


def objective(out: Any, labels: list[Row], matcher: Any, weights: Any, torch: Any) -> Any:
    """Keep native localization, auxiliary and denoising losses. Reweight matched positives."""
    # Transformers prefixes denoising queries in training. These already have
    # assigned labels and must never compete for the 300 detection matches.
    if out.logits.shape[1] < 300 or out.pred_boxes.shape[:2] != out.logits.shape[:2]:
        raise ValueError("unexpected RT-DETR training queries")
    logits = out.logits[:, -300:].float()
    boxes = out.pred_boxes[:, -300:].float()
    indices = matcher({"logits": logits, "pred_boxes": boxes}, labels)
    scores = torch.cat([logits[i, src] for i, (src, _) in enumerate(indices)])
    truth = torch.cat(
        [row["class_labels"][dst] for row, (_, dst) in zip(labels, indices, strict=True)]
    )
    if not truth.numel():
        return out.loss
    # Normalize by match count so a single-class batch retains its weighting.
    ce = torch.nn.functional.cross_entropy(scores, truth, reduction="none")
    return out.loss + (ce * weights[truth]).mean()


def evaluate(rows: list[Row], net: Any, torch: Any) -> Row:
    """One-to-one matching on held-out examples. Report empty-frame false alarms separately."""
    count = np.zeros((6, 3), dtype=int)
    empty = alerts = 0
    for row in rows:
        pixels, _ = batch([row], torch, "cpu")
        with torch.no_grad():
            pred = net(pixels)
        boxes = decode(RT, [pred.logits.numpy(), pred.pred_boxes.numpy()])
        _, truth = example(row)
        if not truth:
            empty += 1
            alerts += int(bool(boxes))
        for c, *_ in truth:
            count[int(c), 1] += 1
        available = set(range(len(truth)))
        for obj in boxes:
            k = CLASSES.index(obj.label)
            count[k, 2] += 1
            best = max(
                (
                    (overlap([x / 640 for x in obj.xyxy], truth[j][1:]), j)
                    for j in available
                    if truth[j][0] == k
                ),
                default=(0.0, -1),
            )
            if best[0] >= 0.5:
                available.remove(best[1])
                count[k, 0] += 1
    return dict(
        confidence=0.25,
        iou=0.5,
        frames=len(rows),
        empty=empty,
        empty_alerts=alerts,
        by_class={
            name: dict(
                hits=int(h),
                targets=int(t),
                predictions=int(p),
                recall=float(h / t) if t else None,
                precision=float(h / p) if p else None,
            )
            for name, (h, t, p) in zip(CLASSES, count, strict=True)
        },
    )


def train(root: Path, registry: Path, folder: Path, pin: str, *, check_only: bool) -> None:
    preflight()
    dest = ROOT / "build/mixed-private"
    if dest.exists() or dest.is_symlink():
        raise ValueError("preserve existing run")
    data = reviewed(root, registry, pin, purpose="mixed_training")
    balance(data["train"])
    cfg = config()

    def replay(cache: Path) -> Row:
        audit = glare.prepare(cache, [cfg["replay_per_class"], 5, 30])
        replay_review(registry, pin, "mixed_training", audit["index_sha256"])
        return audit

    if check_only:
        with tempfile.TemporaryDirectory() as temp:
            replay(Path(temp).resolve() / "replay")
        load_detector(folder)
        print({s: len(rows) for s, rows in data.items()})
        return
    torch = import_module("torch")
    rank = int(os.environ["LOCAL_RANK"])
    if (
        int(os.environ["WORLD_SIZE"]) != 2
        or torch.cuda.device_count() != 2
        or not all("T4" in torch.cuda.get_device_name(i) for i in (0, 1))
    ):
        raise RuntimeError("require torchrun on two T4 GPUs")
    torch.cuda.set_device(rank)
    device = torch.device("cuda", rank)
    torch.manual_seed(cfg["seed"])
    dist = torch.distributed
    dist.init_process_group("nccl")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp).resolve() / "replay"
            audit = replay(cache)
            synth = glare.select(cache, audit, "glare")
            net = load_detector(folder).to(device)
            weights = torch.tensor(balance(data["train"]), device=device)
            matcher = (
                import_module("transformers.loss.loss_rt_detr")
                .RTDetrHungarianMatcher(net.config)
                .to(device)
            )
            # All parameters remain registered in DDP through both phases.
            model = torch.nn.parallel.DistributedDataParallel(
                net, device_ids=[rank], find_unused_parameters=True
            )
            optimizer = torch.optim.AdamW(
                model.parameters(), lr=cfg["learning_rate"], weight_decay=1e-4
            )
            scaler = torch.amp.GradScaler("cuda")
            history = []
            for epoch in range(cfg["epochs"]):
                model.train()
                frozen = epoch < cfg["frozen_epochs"]
                net.model.backbone.requires_grad_(not frozen)
                if frozen:
                    net.model.backbone.eval()
                steps = schedule(data["train"], synth["train"], cfg["seed"] + epoch, rank)
                total = torch.zeros((), device=device)
                for rows in steps:
                    x, targets = batch(rows, torch, device)
                    optimizer.zero_grad(set_to_none=True)
                    with torch.autocast("cuda", dtype=torch.float16):
                        output = model(pixel_values=x, labels=targets)
                    loss = objective(output, targets, matcher, weights, torch)
                    if not torch.isfinite(loss):
                        raise ValueError("nonfinite training loss")
                    scaler.scale(loss).backward()
                    scaler.unscale_(optimizer)
                    torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                    scaler.step(optimizer)
                    scaler.update()
                    total += loss.detach()
                dist.all_reduce(total)
                history.append(
                    dict(
                        epoch=epoch + 1,
                        frozen=frozen,
                        real=6 * len(steps),
                        replay=2 * len(steps),
                        loss=total.item() / (2 * len(steps)),
                    )
                )
                if rank == 0:
                    print(history[-1], flush=True)
            dist.barrier()
            dist.destroy_process_group()
            if rank == 0:
                net.cpu().eval()
                dest.mkdir(parents=True, exist_ok=False)
                torch.save(net.state_dict(), dest / "mixed.pt")
                rgb, _ = batch([data["evaluation"][0]], torch, "cpu")
                adverse = [r for r in synth["evaluation"] if r["condition"] == "glare"]
                other, _ = batch([adverse[0]], torch, "cpu")
                static = export(net, False, rgb, torch, dest / "detector.onnx", [other])
                result = dict(
                    mode="D4_MIXED",
                    status="EXPERIMENTAL_ONLY",
                    release="PHYSICAL_GATE_OPEN",
                    hef="BLOCKED_SDK_UNAVAILABLE",
                    classes=CLASSES,
                    registry_sha256=pin,
                    replay_sha256=audit["index_sha256"],
                    history=history,
                    graph=static,
                    real_india=evaluate(data["evaluation"], net, torch),
                    synthetic_glare=evaluate(adverse, net, torch),
                    config=cfg,
                    weights_sha256=digest((folder / "model.safetensors").read_bytes()),
                )
                (dest / "metrics.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    finally:
        if dist.is_initialized():
            dist.destroy_process_group()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--registry", type=Path, required=True)
    p.add_argument("--pin", required=True)
    p.add_argument("--weights", type=Path, required=True)
    p.add_argument("--check-only", action="store_true")
    a = p.parse_args()
    train(a.data, a.registry, a.weights, a.pin, check_only=a.check_only)


if __name__ == "__main__":
    main()
