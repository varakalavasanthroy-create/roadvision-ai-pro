"""Run from repository root with python -m scripts.kaggle.kaggle_train_rtdetr."""

import argparse
import io
import json
import os
import subprocess
import sys
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np

from datasets.pipelines.ontology import load_ontology
from scripts.kaggle.detector import MODEL, REV, build, export
from scripts.kaggle.lineage import ROOT, Frame, Split, source, verify

SMOKE = "SMOKE_TEST_ONLY"
REAL = "REAL_D4_APPROVED_DATASET"
CHALLENGERS = ["YOLOX-S", *(f"RF-DETR-{s}" for s in ("nano", "small", "medium", "large"))]


def approval(model: Path, splits: dict[str, Split], recipe: Path | None) -> dict[str, Any]:
    for split in splits.values():
        source(split.origin)
    return dict(
        rights_record="",
        sha256=sha256(model.read_bytes()).hexdigest(),
        dataset_lineage=[splits["train"].origin] if splits else [],
        calibration_source=splits["calibration"].origin if splits else None,
        recipe_sha256=sha256(recipe.read_bytes()).hexdigest() if recipe else "",
        calibration_sha256={f.path.name: f.digest for f in splits["calibration"].frames}
        if splits
        else {},
    )


def pixels(frame: Frame, torch: Any) -> Any:
    data = frame.path.read_bytes()
    if sha256(data).hexdigest() != frame.digest:
        raise ValueError("image changed")
    with import_module("PIL.Image").open(io.BytesIO(data)) as image:
        if image.size != (frame.width, frame.height):
            raise ValueError("image size mismatch")
        return (
            torch.from_numpy(np.array(image.convert("RGB").resize((640, 640))))
            .permute(2, 0, 1)
            .float()
            / 255
        )


def augment(x: Any, torch: Any) -> Any:
    # Photometric only. Approximate fog, rain streaks or headlamp glare.
    choice = int(torch.randint(4, ()).item())
    if choice == 0:
        return x * 0.65 + 0.35
    if choice == 1:
        noise = (torch.rand(1, 1, 80, 640) < 0.012).float()
        return (x * 0.8 + 0.35 * torch.nn.functional.interpolate(noise, (640, 640))[0]).clamp(0, 1)
    if choice == 2:
        cx, cy = torch.rand(2) * 640
        axis = torch.arange(640)
        return (x + torch.exp(-((axis - cx) ** 2 + (axis[:, None] - cy) ** 2) / 5000)).clamp(0, 1)
    return x


def train(
    splits: dict[str, Split], epochs: int, rank: int, labels: list[str], out: Path
) -> dict[str, Any]:
    torch = import_module("torch")
    torch.manual_seed(10)
    torch.set_num_threads(2)
    real = bool(splits)
    device = f"cuda:{rank}" if real else "cpu"
    if real:
        if int(os.environ.get("WORLD_SIZE", "0")) != 2 or torch.cuda.device_count() != 2:
            raise RuntimeError("launch two GPU workers with torchrun")
        torch.cuda.set_device(rank)
        torch.distributed.init_process_group("nccl")
    model = build(labels, not real).to(device)
    net = model
    if real:
        net = torch.nn.parallel.DistributedDataParallel(
            model, device_ids=[rank], find_unused_parameters=True
        )
        torch.manual_seed(10 + rank)
    opt = torch.optim.AdamW(net.parameters(), lr=1e-4)
    scaler = torch.amp.GradScaler("cuda", enabled=real)
    steps = 0
    for epoch in range(epochs):
        indices = [0, 1]
        if real:
            frames = splits["train"].frames
            sampler = torch.utils.data.DistributedSampler(frames, seed=10)
            sampler.set_epoch(epoch)
            indices = list(sampler)
        for i in range(0, len(indices), 2):
            if real:
                batch = [frames[j] for j in indices[i : i + 2]]
                x = torch.stack([augment(pixels(f, torch), torch) for f in batch]).to(device)
                targets = [
                    dict(
                        class_labels=torch.tensor(f.classes, device=device, dtype=torch.long),
                        boxes=torch.tensor(f.boxes, device=device, dtype=torch.float32).reshape(
                            -1, 4
                        ),
                    )
                    for f in batch
                ]
            else:
                x = torch.rand(2, 3, 128, 128)
                x[:, :, 48:80, 48:80] = 1
                targets = [
                    dict(
                        class_labels=torch.tensor([1]), boxes=torch.tensor([[0.5, 0.5, 0.25, 0.25]])
                    )
                    for _ in range(2)
                ]
            opt.zero_grad(set_to_none=True)
            with torch.autocast("cuda", dtype=torch.float16, enabled=real):
                loss = net(pixel_values=x, labels=targets).loss
            if not torch.isfinite(loss):
                raise ValueError("nonfinite loss")
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(net.parameters(), 0.1, error_if_nonfinite=not real)
            scale = scaler.get_scale()
            scaler.step(opt)
            scaler.update()
            steps += int(scaler.get_scale() >= scale)
    if real:
        torch.distributed.barrier()
        torch.distributed.destroy_process_group()
    if not steps:
        raise RuntimeError("no optimizer step")
    if rank:
        return {}
    sample = pixels(splits["evaluation"].frames[0], torch)[None] if real else x
    target = out / "detector.onnx"
    if real:
        torch.save(model.state_dict(), out / "rtdetr_state.pt")
    delta = export(model, sample, target)
    return dict(
        steps_per_worker=steps,
        rank0_final_loss=float(loss.detach()),
        onnx_max_abs=delta,
        input_shape=list(sample[:1].shape),
        precision="fp16 AMP" if real else "CPU float32",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True, choices=[SMOKE, REAL])
    parser.add_argument("--out", type=Path, required=True)
    for name in ("dataset", "registry", "recipe", "zoo"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--challenger", choices=CHALLENGERS)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    labels = list(load_ontology())
    splits = {}
    if args.mode == REAL:
        if not args.dataset or not args.registry or args.epochs < 1:
            parser.error("real mode requires dataset, independent registry and positive epochs")
        splits = verify(args.dataset, args.registry)
    elif args.dataset or args.registry or args.recipe or args.challenger or args.epochs != 1:
        parser.error("smoke is a single synthetic step only")
    if not args.dry_run and not args.zoo:
        parser.error("provide pinned --zoo")
    rank = int(os.environ.get("LOCAL_RANK", "0"))
    if rank == 0:
        args.out.mkdir(parents=True, exist_ok=False)
    summary = dict(
        mode=args.mode,
        model=MODEL,
        revision=REV,
        initialization="random",
        labels=labels,
        split_sha256={k: s.artifact for k, s in splits.items()},
        dry_run=args.dry_run,
        deployment_approved=False,
    )
    if not args.dry_run:
        stats = train(splits, args.epochs, rank, labels, args.out)
        if rank:
            return
        target = args.out / "detector.onnx"
        subprocess.run(
            [
                sys.executable,
                ROOT / "tools/run10c/hailo8l.py",
                "--check-inputs",
                "--zoo",
                args.zoo,
                target,
            ],
            check=True,
        )
        template = approval(target, splits, args.recipe)
        (args.out / "hailo8l_approval_template.json").write_text(json.dumps(template, indent=2))
        summary.update(stats, sha256=template["sha256"], hailo_inputs_checked=True)
    if rank == 0:
        if args.challenger:
            job = dict(
                family=args.challenger,
                labels=labels,
                train_sha256=splits["train"].artifact,
                dataset_lineage=[splits["train"].origin],
                status="REQUEST_ONLY",
            )
            (args.out / "challenger_request.json").write_text(json.dumps(job, indent=2))
        (args.out / "run10d_kaggle_summary.json").write_text(json.dumps(summary, indent=2))
        print(json.dumps(summary))


if __name__ == "__main__":
    main()
