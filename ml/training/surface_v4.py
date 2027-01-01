"""Offline, synthetic-only D40/D20 auxiliary head. No external inputs or weights."""

import argparse
import json
import os
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw

CODES = ("D40", "D20")
RGB = NDArray[np.uint8]


def sun_glare(rgb: RGB, *, seed: int) -> RGB:
    """Low solar disk and radial veiling light. Synthetic domain randomization only."""
    if rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[-1] != 3 or rgb.size == 0:
        raise ValueError("expected RGB8")
    h, w = rgb.shape[:2]
    rng = np.random.default_rng(seed)
    y, x = np.ogrid[:h, :w]
    r2 = (x / w - rng.uniform(0.2, 0.8)) ** 2 + (y / h - rng.uniform(0.36, 0.58)) ** 2
    bloom = (np.exp(-r2 / 0.004) + 0.55 * np.exp(-r2 / 0.13))[..., None]
    output: RGB = np.clip(rgb * 0.86 + bloom * [255, 232, 170], 0, 255).astype(np.uint8)
    return output


def sample(seed: int, side: int) -> tuple[RGB, int, list[float]]:
    """Render one surface patch, with an exact normalized cxcywh box or background."""
    if side < 64:
        raise ValueError("surface crops need at least 64 pixels")
    rng = np.random.default_rng(seed)
    label = seed % 3  # negative class is represented by an empty target
    image = Image.fromarray(np.clip(rng.normal(115, 10, (side, side)), 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(image)
    w = int(rng.uniform(0.22, 0.48) * side)
    h = int(w * rng.uniform(0.4, 0.65))
    x = int(rng.uniform(0.05, 0.93 - w / side) * side)
    y = int(rng.uniform(0.44, 0.98 - h / side) * side)
    box: list[float] = []
    if label < 2:
        box = [(x + w / 2) / side, (y + h / 2) / side, w / side, h / side]
        bounds = (x, y, x + w - 1, y + h - 1)
        if label == 0:
            draw.ellipse(bounds, fill=36, outline=159, width=max(1, w // 18))
        else:
            for _ in range(8):
                px = int(rng.integers(x, x + w))
                py = int(rng.integers(y, y + h))
                draw.line(
                    [(x, py), (px, y), (x + w - 1, py), (px, y + h - 1), (x, py)],
                    fill=47,
                    width=max(1, w // 80),
                )
    if seed % 5 == 0:
        for x_drop, y_drop in rng.integers(0, side, size=(side, 2)):
            xx, yy = int(x_drop), int(y_drop)
            draw.line([(xx, yy), (xx - 2, yy + side // 24)], fill=156)
    rgb = np.asarray(image.convert("RGB"))
    return (sun_glare(rgb, seed=seed) if seed % 4 == 0 else rgb), label, box


def target(code: str, box: list[float]) -> int:
    """Validate a reviewed, canonical box independent of its source. No file ingest."""
    if len(box) != 4 or not np.isfinite(box).all():
        raise ValueError("expected normalized cx,cy,w,h")
    x, y, w, h = box
    if not (0 <= x - w / 2 < x + w / 2 <= 1 and 0 <= y - h / 2 < y + h / 2 <= 1):
        raise ValueError("empty or unbounded label")
    return CODES.index(code)


def batch(
    torch: Any, start: int, size: int, side: int, device: str
) -> tuple[Any, list[dict[str, Any]]]:
    images, labels = [], []
    for idx in range(start, start + size):
        rgb, cls, box = sample(idx, side)
        images.append(rgb)
        ids = [target(CODES[cls], box)] if box else []
        labels.append(
            {
                "class_labels": torch.tensor(ids, dtype=torch.long, device=device),
                "boxes": torch.tensor(box, dtype=torch.float32, device=device).reshape(-1, 4),
            }
        )
    x = torch.as_tensor(np.stack(images), device=device).permute(0, 3, 1, 2).float() / 255
    return x, labels


def detector(hf: Any) -> Any:
    # Random initialization using the R34VD topology in the repo's pinned PekingU config.
    backbone = hf.RTDetrResNetConfig(
        depths=[3, 4, 6, 3],
        hidden_sizes=[64, 128, 256, 512],
        layer_type="basic",
        out_indices=[2, 3, 4],
    )
    cfg = hf.RTDetrV2Config(
        backbone_config=backbone,
        encoder_in_channels=[128, 256, 512],
        decoder_layers=4,
        num_labels=2,
        id2label=dict(enumerate(CODES)),
        label2id={c: i for i, c in enumerate(CODES)},
        use_pretrained_backbone=False,
        disable_custom_kernels=True,
    )
    return hf.RTDetrV2ForObjectDetection(cfg)


def run(smoke: bool, out: Path) -> None:
    torch = import_module("torch")
    world, rank = int(os.getenv("WORLD_SIZE", "1")), int(os.getenv("LOCAL_RANK", "0"))
    if not smoke and (not torch.cuda.is_available() or torch.cuda.device_count() < world):
        raise RuntimeError("CUDA required for the 40 epoch R34VD run")
    if world > 1:
        if smoke or world != 2 or torch.cuda.get_device_name(rank).find("T4") == -1:
            raise RuntimeError("Distributed launcher requires exactly two T4 workers")
        torch.cuda.set_device(rank)
        torch.distributed.init_process_group("nccl")
    device = "cpu" if smoke else f"cuda:{rank}"
    torch.manual_seed(2026)
    if smoke:
        torch.set_num_threads(1)
    # The CPU check tests the same batches, labels and regression targets with a compact head.
    if smoke:
        nn = torch.nn
        model = nn.Sequential(
            nn.Conv2d(3, 8, 3, stride=2),
            nn.ReLU(),
            nn.AdaptiveAvgPool2d(4),
            nn.Flatten(),
            nn.Linear(128, 7),
        )
    else:
        model = detector(import_module("transformers")).to(device)
        if world > 1:
            model = torch.nn.parallel.DistributedDataParallel(
                model, device_ids=[rank], find_unused_parameters=True
            )
    epochs, steps, size, side = (2, 8, 6, 96) if smoke else (40, 768 // world, 2, 640)
    opt = torch.optim.AdamW(model.parameters(), lr=0.002 if smoke else 1e-4)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs)
    losses = []
    for epoch in range(epochs):
        total = torch.zeros((), device=device)
        for step in range(steps):
            start = ((epoch * steps + step) * world + rank) * size
            x, labels = batch(torch, start, size, side, device)
            opt.zero_grad(set_to_none=True)
            if smoke:
                y = model(x)
                indices = [i for i, row in enumerate(labels) if len(row["boxes"])]
                classes = torch.tensor(
                    [int(row["class_labels"][0]) if len(row["boxes"]) else 2 for row in labels]
                )
                boxes = torch.cat([labels[i]["boxes"] for i in indices])
                loss = torch.nn.functional.cross_entropy(y[:, :3], classes)
                loss = loss + torch.nn.functional.smooth_l1_loss(y[indices, 3:].sigmoid(), boxes)
            else:
                loss = model(pixel_values=x, labels=labels).loss
            if not torch.isfinite(loss):
                raise ValueError("nonfinite training loss")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            total += loss.detach()
        schedule.step()
        if world > 1:
            torch.distributed.all_reduce(total)
        losses.append(float(total) / (steps * world))
        if rank == 0:
            print(epoch + 1, losses[-1], flush=True)
    if rank == 0:
        out.mkdir(parents=True, exist_ok=True)
        if not smoke:
            weights = model.module if world > 1 else model
            weights.save_pretrained(out / "synthetic_surface", safe_serialization=True)
        results = {
            "scope": "VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)",
            "torch": str(torch.__version__),
            "training": "compact CPU smoke" if smoke else "RT-DETRv2 R34VD from scratch",
            "labels": CODES,
            "inputs": "procedurally rendered RGB only",
            "external_samples": 0,
            "seed": 2026,
            "workers": world,
            "epochs": epochs,
            "frames": epochs * steps * world * size,
            "mean_train_losses": losses,
            "real_accuracy": None,
            "deployment_approved": False,
        }
        (out / "perception.json").write_text(
            json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf8"
        )
    if world > 1:
        torch.distributed.destroy_process_group()


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--cpu-smoke", action="store_true")
    args.add_argument("--out", type=Path, default=Path("build/surface_v4"))
    options = args.parse_args()
    run(options.cpu_smoke, options.out)
