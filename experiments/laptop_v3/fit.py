"""Archival v3 recipe. Its immutable feature mix has no D4 grant."""

import argparse
import hashlib
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "build/full_virtual_prehardware_v3"
P = ROOT / "build/rnd_5agent_prehardware"
MIX_SHA256 = "242fa2c33fd76acecdf8134b08e8c5c952dde1eeecaf7c170502643042531a83"
MODEL = OUTPUT / "r34_mixed_v3.onnx"


def read(f):
    return json.loads(f.read_bytes())


def sha(f):
    with f.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def save(filename, **fields):
    (OUTPUT / filename).write_text(json.dumps(fields, indent=2, allow_nan=False))


def require_reviewed_mix():
    # This historical feature cache includes unapproved sources. Neither a local
    # digest nor an offline CUDA device can grant a D4 license for its contents.
    raise PermissionError(
        "D4 blocked: the pinned laptop v3 mix has no training grant. "
        "Use ml.training.a400 with a separately approved fleet and checkpoint."
    )


def main():
    require_reviewed_mix()
    import numpy as np
    import onnx
    import torch
    from onnx import numpy_helper
    from scipy.optimize import linear_sum_assignment
    from torch.nn.functional import binary_cross_entropy_with_logits as bce
    from torch.nn.functional import silu
    from torchvision.ops import box_iou

    a = argparse.ArgumentParser()
    a.add_argument("--epochs", type=int, default=6)
    a.add_argument("--cpu", action="store_true")
    args = a.parse_args()
    dev = "cpu" if args.cpu else "cuda"
    out = OUTPUT / f"{dev}{args.epochs}_retrain"
    torch.manual_seed(3405)
    torch.set_num_threads(2)
    mix = read(OUTPUT / "mix.json")
    if (
        sha(OUTPUT / "mix.json") != MIX_SHA256
        or mix.get("cloud_upload") is not False
        or sha(P / "trained34.onnx") != mix["model"]
    ):
        raise ValueError("R&D manifest or checkpoint mismatch")
    if not all(re.fullmatch("[0-9a-f]{64}", record["key"]) for record in mix["train"]):
        raise ValueError("invalid feature key")
    if [r["synthetic"] for r in mix["train"]] != [False] * 420 + [True] * 180:
        raise ValueError("expected 420 local train rows followed by 180 synthetic rows")

    out.mkdir(exist_ok=False)

    def load(r):
        with np.load(OUTPUT / "features" / (r["key"] + ".npz")) as f:
            h, z, b, t = (torch.from_numpy(f[k]).float() for k in ["h", "logits", "boxes", "truth"])
        assert (
            t.ndim == 2
            and t.shape[1] == 5
            and torch.isfinite(t).all()
            and (t[:, 3:] > t[:, 1:3]).all()
        )
        c = t[:, 0].long()
        boxes = torch.cat([b[:, :2] - b[:, 2:] * 0.5, b[:, :2] + b[:, 2:] * 0.5], 1).clamp(0, 1)
        iou = box_iou(boxes, t[:, 1:]).nan_to_num()
        row, col = linear_sum_assignment(-(iou + 0.14 * z[:, c].sigmoid()).numpy())
        y = torch.zeros_like(z)
        w = torch.zeros_like(z)
        # Partial-label protection. No background gradients for absent classes.
        w[:, c] = 0.8
        for i, j in zip(row, col, strict=True):
            if iou[i, j] < 0.30:
                continue
            y[i, c[j]] = 1
            w[i, c[j]] = 12 if int(c[j]) in [1, 2] else 5
        order = (z.sigmoid().amax(-1) + 2 * y.amax(-1)).topk(48).indices
        return h[order], z[order], y[order], w[order]

    h, z, y, w = [
        torch.stack(k).to(dev) for k in zip(*(load(r) for r in mix["train"]), strict=True)
    ]
    head = np.load(OUTPUT / "head.npz")
    keys = ["w0", "b0", "w2", "b2"]
    params = [torch.nn.Parameter(torch.tensor(head[k], device=dev)) for k in keys]
    ema = [k.detach().clone() for k in params]

    def apply(p):
        return silu(h @ p[0] + p[1]) @ p[2] + p[3]

    with torch.no_grad():
        prior = apply(ema)
    opt = torch.optim.AdamW(
        [{"params": params[:2], "lr": 1e-5}, {"params": params[2:], "lr": 1e-4}], weight_decay=0.001
    )
    weights = torch.tensor([r["weight"] for r in mix["train"] if not r["synthetic"]])

    def objective(ix, p):
        delta = silu(h[ix] @ p[0] + p[1]) @ p[2] + p[3] - prior[ix]
        logits = z[ix] + delta[:, :, :6]
        v = (
            w[ix] * (logits.sigmoid() - y[ix]).square() * bce(logits, y[ix], reduction="none")
        ).sum() / len(logits)
        return v + 0.4 * delta.square().mean() + 0.3 * delta[:, :, 2].clamp(max=0).square().mean()

    history = []
    for epoch in range(args.epochs):
        for p in params[:2]:
            p.requires_grad_(epoch > 0)
        it = torch.multinomial(weights, 420, replacement=True).view(-1, 7)
        sy = torch.randperm(180).view(-1, 3) + 420
        for i, ix in enumerate(torch.cat([it, sy], 1)):
            opt.zero_grad(set_to_none=True)
            loss = objective(ix, params)
            assert torch.isfinite(loss)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            for g, start in zip(opt.param_groups, [1e-5, 1e-4], strict=True):
                g["lr"] = start * (1 + math.cos(math.pi * (epoch + i / 60) / args.epochs)) / 2
            opt.step()
            with torch.no_grad():
                for a, b in zip(ema, params, strict=True):
                    a.lerp_(b, 0.06)
        with torch.no_grad():
            history.append(float(objective(slice(None), ema)))
        print(epoch + 1, history[-1], flush=True)
    m = onnx.load(P / "trained34.onnx")
    arrays = {k: t.cpu().numpy() for k, t in zip(keys, ema, strict=True)}
    np.savez(out / "adapter.npz", **arrays)
    for k, v in arrays.items():
        node = next(x for x in m.graph.initializer if x.name == str(head[k + "_key"]))
        np.testing.assert_array_equal(numpy_helper.to_array(node), head[k])
        node.CopyFrom(numpy_helper.from_array(v, node.name))
    onnx.helper.set_model_props(
        m, dict(track=mix["track"], scope="LOCAL_ONLY", release="false", parent=mix["model"])
    )
    onnx.checker.check_model(m)
    path = out / MODEL.name
    onnx.save(m, path)
    save(
        (out / "fit.json").relative_to(OUTPUT),
        track=mix["track"],
        name=path.name,
        sha256=sha(path),
        parent=mix["model"],
        device=dev,
        seed=3405,
        epochs=args.epochs,
        steps=60 * args.epochs,
        real=420,
        synthetic=180,
        train="Frozen backbone/decoder. Final projection then both adapter layers. EMA, cosine LR, 7:3 batches, 2.5x pedestrian/two-wheeler sampling.",
        anchors=y.sum((0, 1)).tolist(),
        loss=history,
        manifest=sha(OUTPUT / "mix.json"),
        postprocess="threshold .25; per-class NMS .50, pedestrian .65 to preserve adjacent walkers",
    )
    print("exported", path)


if __name__ == "__main__":
    main()
