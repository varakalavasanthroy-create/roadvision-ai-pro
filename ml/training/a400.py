"""Single-card R34 training. Even a disposable CUDA probe requires reviewed inputs.

python -m ml.training.a400 --profile rtx_a400_4gb --dry-run --data FLEET \
    --registry REVIEW --pin SHA256 --weights PINNED_R34 --out NEW_DIRECTORY

The registry must also authorize local_cuda_training and pretraining.local_cuda
on all three grants. Kaggle processing permission alone is insufficient.
"""

import argparse
import json
import re
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass
from functools import partial
from importlib import import_module
from itertools import islice
from pathlib import Path
from typing import Any

from datasets.commercial.public_detection import original_review
from ml.training import glare, r34, r34_data, r34_train
from ml.training.reviewed import plain
from ml.training.synthetic import Row
from pod.bench.edge import SIDE

NAME = "rtx_a400_4gb"
MIB = 1024**2


@dataclass(frozen=True)
class Profile:
    batch_size: int = 4
    grad_accum_steps: int = 8
    amp: str = "bf16"
    imgsz: int = SIDE
    num_workers: int = 2
    pin_memory: bool = True
    gradient_checkpointing: bool = True

    @property
    def effective_batch(self) -> int:
        return self.batch_size * self.grad_accum_steps

    def __post_init__(self) -> None:
        if (
            (self.batch_size, self.grad_accum_steps, self.amp, self.imgsz, self.num_workers)
            != (4, 8, "bf16", 640, 2)
            or self.pin_memory is not True
            or type(self.gradient_checkpointing) is not bool
        ):
            raise ValueError("invalid RTX A400 memory profile")


def preflight(args: argparse.Namespace) -> str:
    if not all((args.data, args.registry, args.pin, args.weights, args.out)):
        raise ValueError("D4 requires fleet, independent registry, pin, pinned weights and output")
    records = original_review(plain(args.registry), args.pin)
    sha = next(iter(records.values())).get("synthetic_replay", {}).get("mixed_training")
    if not isinstance(sha, str) or not re.fullmatch("[a-f0-9]{64}", sha):
        raise ValueError("D4 requires a reviewed replay digest")
    records = r34_data.grants(args.data, args.registry, args.pin, sha)
    if len(records) != 3 or any(
        item.get("local_cuda_training") is not True
        or item["pretraining"].get("local_cuda") is not True
        for item in records.values()
    ):
        raise ValueError("D4 local CUDA fleet and checkpoint grants required")
    return sha


def configure(cuda: Any) -> tuple[str, int]:
    if not cuda.is_available() or not re.search(r"\bRTX A400\b", cuda.get_device_name(0)):
        raise ValueError("expected an RTX A400 on CUDA device 0")
    cuda.set_device(0)
    free, total = cuda.mem_get_info(0)
    # Reserve 512 MiB for display, context and non-allocator libraries. Never
    # silently shrink batches or borrow a larger test card's extra capacity.
    limit = min(free, 4096 * MIB) - 512 * MIB
    if not 3584 * MIB <= total <= 4096 * MIB or limit < 3072 * MIB:
        raise ValueError("expected 4 GB RTX A400 with at least 3.5 GiB available")
    cuda.set_per_process_memory_fraction(limit / total, 0)
    cuda.reset_peak_memory_stats(0)
    return ("bf16" if cuda.is_bf16_supported(including_emulation=False) else "fp16", limit)


def collate(rows: list[Row]) -> tuple[Any, list[Row]]:
    # A top-level callable is picklable by Windows DataLoader workers.
    return r34_train.batch(import_module("torch"), rows, "cpu")


@contextmanager
def checkpoint_backbone(model: Any, enabled: bool) -> Iterator[None]:
    """Checkpoint the four ResNet stages only, with frozen upstream BN statistics."""
    with ExitStack() as stack:
        if enabled:
            checkpoint = import_module("torch.utils.checkpoint").checkpoint
            stages = model.model.backbone.model.encoder.stages
            if len(stages) != 4:
                raise ValueError("unexpected R34 backbone")
            for stage in stages:
                # Mutable batch statistics must never be updated twice on recomputation.
                if any(hasattr(m, "num_batches_tracked") for m in stage.modules()):
                    raise ValueError("expected frozen R34 backbone normalization")
                original = stage.forward
                stack.callback(setattr, stage, "forward", original)
                stage.forward = partial(checkpoint, original, use_reentrant=False)
        yield


def training_epoch(
    torch: Any, model: Any, opt: Any, scaler: Any, rows: list[Row], cfg: Profile, amp: str
) -> float:
    if not rows or len(rows) % cfg.effective_batch:
        raise ValueError("incomplete accumulation window")
    model.train()
    loader = torch.utils.data.DataLoader(
        rows,
        batch_size=cfg.batch_size,
        num_workers=cfg.num_workers,
        pin_memory=cfg.pin_memory,
        collate_fn=collate,
        prefetch_factor=1,
    )
    opt.zero_grad(set_to_none=True)
    total = 0.0
    dtype = torch.bfloat16 if amp == "bf16" else torch.float16
    with checkpoint_backbone(model, cfg.gradient_checkpointing):
        for i, (images, targets) in enumerate(loader, 1):
            x = images.to(0, non_blocking=True)
            labels = [{k: v.to(0, non_blocking=True) for k, v in row.items()} for row in targets]
            with torch.autocast("cuda", dtype=dtype):
                loss = model(x, labels=labels).loss
            if not torch.isfinite(loss):
                raise ValueError("non-finite training loss")
            total += loss.item()
            scaler.scale(loss / cfg.grad_accum_steps).backward()
            if i % cfg.grad_accum_steps == 0:
                scaler.unscale_(opt)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
                scaler.step(opt)
                scaler.update()
                opt.zero_grad(set_to_none=True)
    return total / len(loader)


def batches(real: list[Row], replay: list[Row], epoch: int, cfg: Profile) -> list[Row]:
    """Repeat complete 14+6 groups to the next common boundary without dropping fleet rows."""
    from itertools import cycle
    from math import lcm

    rows = r34_data.mix(real, replay, epoch)
    boundary = lcm(20, cfg.effective_batch)
    return rows + list(islice(cycle(rows), -len(rows) % boundary))


def run(args: argparse.Namespace) -> Row:
    cfg = Profile(gradient_checkpointing=args.gradient_checkpointing)
    if args.epochs < 1:
        raise ValueError("positive epoch count required")
    sha = preflight(args)
    r34.verified(args.weights)
    torch = import_module("torch")
    amp, limit = configure(torch.cuda)
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = glare.prepare(args.out / "replay", [120, 5, 120])
    if report["index_sha256"] != sha:
        raise ValueError("unreviewed replay inventory")
    replay = glare.select(args.out / "replay", report, "glare")
    seen = {r["sha"] for part in replay.values() for r in part}
    fleet = r34_data.fleet(args.data, args.registry, args.pin, sha, seen)
    synthetic = [dict(r, source="CARLA-synthetic", split="train") for r in replay["train"]]
    torch.manual_seed(34)
    model = r34.detector(args.weights).to(0)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-5, weight_decay=1e-4, foreach=False)
    scaler = torch.amp.GradScaler("cuda", enabled=amp == "fp16")
    result: Row = dict(
        profile=NAME,
        config=asdict(cfg),
        effective_batch=cfg.effective_batch,
        actual_amp=amp,
        allocator_budget_bytes=limit,
        registry_sha256=args.pin,
        replay_sha256=sha,
        dry_run=args.dry_run,
        history=[],
        release="PHYSICAL_GATE_OPEN",
    )
    for epoch in range(1 if args.dry_run else args.epochs):
        preflight(args)
        rows = batches(fleet["train"], synthetic, epoch, cfg)
        if args.dry_run:
            # Exercise a full AdamW step including moment allocation. Discard the model.
            rows = sorted(rows, key=lambda r: len(r["targets"]), reverse=True)[
                : cfg.effective_batch
            ]
        loss = training_epoch(torch, model, opt, scaler, rows, cfg, amp)
        torch.cuda.empty_cache()
        validation = (
            replay["evaluation"][: cfg.batch_size] if args.dry_run else replay["evaluation"]
        )
        predictions = r34_train.infer(torch, model, validation, 0)
        if not args.dry_run:
            result["retention"] = glare.diagnostics(validation, predictions)
        torch.cuda.synchronize()
        result["history"].append(
            dict(
                epoch=epoch + 1,
                loss=loss,
                steps=len(rows) // cfg.effective_batch,
                peak_allocated_bytes=torch.cuda.max_memory_allocated(),
                peak_reserved_bytes=torch.cuda.max_memory_reserved(),
            )
        )
        torch.cuda.empty_cache()
    del opt, scaler
    if not args.dry_run:
        preflight(args)
        if not r34_train.retained(result["retention"]):
            raise ValueError("retention below 105/120, no checkpoint or export")
        holdout = fleet["evaluation"]
        result["fleet"] = r34_train.recall(holdout, r34_train.infer(torch, model, holdout, 0))
        result["export"] = r34.export_six(model, args.out)
        import_module("safetensors.torch").save_model(
            model, str(args.out / "candidate.safetensors")
        )
    (args.out / "training.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    return result


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile", choices=(NAME,), required=True)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--gradient-checkpointing", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--epochs", type=int, default=12)
    for name in ("data", "registry", "weights", "out"):
        p.add_argument("--" + name, type=Path)
    p.add_argument("--pin")
    return p.parse_args(argv)


if __name__ == "__main__":
    try:
        print(json.dumps(run(parse()), allow_nan=False))
    except (ValueError, OSError, MemoryError) as exc:
        raise SystemExit(f"A400 preflight or run stopped: {exc}") from exc
