"""Offline tests. No local policy or checkpoint is changed."""

from argparse import Namespace
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ml.training import a400, r34_data
from ml.training.synthetic import Row, digest


def options(tmp_path: Path) -> Namespace:
    registry = tmp_path / "registry.json"
    registry.write_bytes(b"{}")
    return a400.parse(
        [
            "--profile",
            a400.NAME,
            "--data",
            str(tmp_path / "fleet"),
            "--registry",
            str(registry),
            "--pin",
            digest(b"{}"),
            "--weights",
            str(tmp_path / "weights"),
            "--out",
            str(tmp_path / "result"),
        ]
    )


def test_a400_profile_and_windows_workers() -> None:
    cfg = a400.Profile()
    assert cfg.batch_size == 4 and cfg.grad_accum_steps == 8 and cfg.effective_batch == 32
    assert (cfg.num_workers, cfg.pin_memory, cfg.amp, cfg.imgsz) == (2, True, "bf16", 640)
    assert cfg.gradient_checkpointing
    assert not a400.parse(
        ["--profile", a400.NAME, "--no-gradient-checkpointing"]
    ).gradient_checkpointing
    with pytest.raises(ValueError):
        replace(cfg, batch_size=8, grad_accum_steps=4)
    with pytest.raises(ValueError):
        replace(cfg, pin_memory=False)
    with pytest.raises(ValueError):
        replace(cfg, imgsz=320)


@pytest.mark.parametrize("dry_run", [True, False])
def test_no_grant_no_cuda_or_output(tmp_path: Path, dry_run: bool) -> None:
    with pytest.raises(ValueError, match="D4 requires"):
        a400.run(a400.parse(["--profile", a400.NAME, "--dry-run"]))
    args = options(tmp_path)
    args.dry_run = dry_run
    with pytest.raises(ValueError, match="unapproved fleet"):
        a400.run(args)
    assert not args.out.exists()


def test_kaggle_alone_never_grants_local_training(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    args = options(tmp_path)
    records: Row = {
        str(i): dict(
            synthetic_replay=dict(mixed_training="c" * 64), pretraining=dict(private_kaggle=True)
        )
        for i in range(3)
    }
    monkeypatch.setattr(a400, "original_review", lambda *_: records)
    monkeypatch.setattr(r34_data, "grants", lambda *_: records)
    with pytest.raises(ValueError, match="local CUDA"):
        a400.preflight(args)
    for g in records.values():
        g["local_cuda_training"] = True
    with pytest.raises(ValueError, match="local CUDA"):
        a400.preflight(args)
    for g in records.values():
        g["pretraining"]["local_cuda"] = True
    assert a400.preflight(args) == "c" * 64


@pytest.mark.parametrize("bf16", [True, False])
def test_a400_native_amp_and_vram_cap(bf16: bool) -> None:
    limits = []

    def supported(*, including_emulation: bool) -> bool:
        assert not including_emulation
        return bf16

    cuda = SimpleNamespace(
        is_available=lambda: True,
        get_device_name=lambda _: "NVIDIA RTX A400",
        set_device=lambda _: None,
        mem_get_info=lambda _: (3840 * a400.MIB, 4096 * a400.MIB),
        set_per_process_memory_fraction=lambda v, i: limits.append((v, i)),
        is_bf16_supported=supported,
        reset_peak_memory_stats=lambda _: None,
    )
    amp, limit = a400.configure(cuda)
    assert amp == ("bf16" if bf16 else "fp16")
    assert limits == [(3328 / 4096, 0)] and limit == 3328 * a400.MIB
    cuda.mem_get_info = lambda _: (3000 * a400.MIB, 4096 * a400.MIB)
    with pytest.raises(ValueError, match="available"):
        a400.configure(cuda)
    cuda.get_device_name = lambda _: "NVIDIA RTX A4000"
    with pytest.raises(ValueError, match="device"):
        a400.configure(cuda)


@pytest.mark.parametrize("count", [3, 112, 113, 801])
def test_full_windows_preserve_fleet_and_replay_ratio(count: int) -> None:
    real: list[Row] = [
        dict(source="proprietary_fleet", split="train", index=i) for i in range(count)
    ]
    replay: list[Row] = [
        dict(source="CARLA-synthetic", condition=c, split="train") for c in ("fog", "glare")
    ]
    rows = a400.batches(real, replay, 0, a400.Profile())
    assert len(rows) % 32 == 0
    assert sum("index" in r for r in rows) * 10 == len(rows) * 7
    assert {r["index"] for r in rows if "index" in r} == set(range(count))


def test_accumulation_and_no_optimizer_step_on_partial_batches() -> None:
    events: list[str] = []

    class Tensor:
        def to(self, *args: Any, **kw: Any) -> "Tensor":
            return self

        def item(self) -> float:
            return 2.0

        def __truediv__(self, n: int) -> "Tensor":
            assert n == 8
            return self

        def backward(self) -> None:
            events.append("backward")

    def loader(rows: list[Row], **kw: Any) -> list[tuple[Tensor, list[Row]]]:
        assert kw["pin_memory"] and kw["batch_size"] == 4 and kw["num_workers"] == 2
        return [(Tensor(), []) for _ in range(len(rows) // 4)]

    class Model:
        def train(self) -> None:
            pass

        def parameters(self) -> list[Any]:
            return []

        def __call__(self, x: Tensor, labels: list[Row]) -> SimpleNamespace:
            return SimpleNamespace(loss=Tensor())

    from contextlib import nullcontext

    scaler = SimpleNamespace(
        scale=lambda x: x,
        unscale_=lambda _: None,
        step=lambda _: events.append("step"),
        update=lambda: None,
    )
    torch = SimpleNamespace(
        bfloat16="bf16",
        isfinite=lambda x: True,
        autocast=lambda *a, **kw: nullcontext(),
        utils=SimpleNamespace(data=SimpleNamespace(DataLoader=loader)),
        nn=SimpleNamespace(utils=SimpleNamespace(clip_grad_norm_=lambda *a, **kw: None)),
    )
    opt = SimpleNamespace(zero_grad=lambda **kw: None)
    cfg = a400.Profile(gradient_checkpointing=False)
    with pytest.raises(ValueError, match="incomplete"):
        a400.training_epoch(torch, Model(), opt, scaler, [{}] * 31, cfg, "bf16")
    assert not events
    assert a400.training_epoch(torch, Model(), opt, scaler, [{}] * 64, cfg, "bf16") == 2
    assert events == (["backward"] * 8 + ["step"]) * 2
