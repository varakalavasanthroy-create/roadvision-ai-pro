"""Optional PyTorch detector runner. Training is offline and always starts from scratch."""

import argparse
import hashlib
import json
import math
import os
import sys
from importlib import import_module
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np

from ml.training.metrics import evaluate
from ml.training.roadvision_train_pipeline import (
    OUT,
    ROOT,
    approved,
    pins,
    safe_directory,
    verify_blob,
)
from ml.training.synthetic import CLASSES, REVIEW, SPLITS, generate, review, weather

Row = dict[str, Any]


def model_for(yolo: bool, torch: Any) -> Any:
    name = "Megvii-BaseDetection/YOLOX" if yolo else "PekingU/rtdetr_v2_r18vd"
    pin = next(r for r in pins() if r["name"] == name)
    approved(pin)
    if yolo:
        import subprocess

        folder = safe_directory(OUT / "code" / name)

        def git(*args: str) -> str:
            return subprocess.check_output(["git", "-C", str(folder), *args], text=True).strip()

        if git("rev-parse", "HEAD") != pin["revision"] or git("status", "--porcelain", "--ignored"):
            raise ValueError("YOLOX source pin or worktree changed")
        sys.path.insert(0, str(folder))
        models = import_module("yolox.models")
        if not Path(str(models.__file__)).resolve().is_relative_to(folder):
            raise ValueError("unreviewed import")
        model = models.YOLOX(models.YOLOPAFPN(0.33, 0.5), models.YOLOXHead(len(CLASSES), 0.5))
        model.head.initialize_biases(0.01)
        return model
    hf = import_module("transformers")
    config_path = OUT / "hf" / name / "config.json"
    verify_blob(config_path, pin["files"]["config.json"])
    config = hf.RTDetrV2Config.from_json_file(str(config_path))
    config.id2label = dict(enumerate(CLASSES))
    config.label2id = {v: k for k, v in config.id2label.items()}
    config.use_pretrained_backbone = False
    config.anchor_image_size = None
    config.num_denoising = 20
    # The checkpoint config freezes pretrained statistics. Our backbone starts
    # without learned weights, so train its normalization and use variance-scaled
    # convolution initialization to preserve spatial contrast into proposal ranking.
    config.freeze_backbone_batch_norms = False
    detector = hf.RTDetrV2ForObjectDetection(config)
    for layer in detector.model.backbone.modules():
        if isinstance(layer, torch.nn.Conv2d):
            torch.nn.init.kaiming_normal_(layer.weight, mode="fan_out", nonlinearity="relu")
    return detector


def predictions(outputs: Any, yolo: bool, size: int, index: int) -> list[Row]:
    if yolo:
        boxes = outputs[0, :, :4] / size
        scores = outputs[0, :, 4:5] * outputs[0, :, 5:]
    else:
        boxes = outputs.pred_boxes[0]
        scores = outputs.logits[0].sigmoid()
    prob, labels = scores.max(-1)
    result = []
    for i in prob.argsort(descending=True)[:100].tolist():
        x, y, w, h = boxes[i].tolist()
        result.append(
            dict(
                index=index,
                score=float(prob[i]),
                class_id=int(labels[i]),
                xyxy=[x - w / 2, y - h / 2, x + w / 2, y + h / 2],
            )
        )
    return result


def compare_outputs(reference: list[Any], actual: list[Any], yolo: bool) -> tuple[float, int]:
    """Set prediction may permute rows. Require a bijection of complete detection tuples."""
    if len(reference) != (1 if yolo else 2):
        raise ValueError("unexpected output count")
    for a, b in zip(reference, actual, strict=True):
        if a.shape != b.shape or not np.isfinite(a).all() or not np.isfinite(b).all():
            raise ValueError("invalid model output")
    moved = 0
    if not yolo:
        ref = np.concatenate(reference, axis=-1)[0].astype(float)
        result = np.concatenate(actual, axis=-1)[0].astype(float)
        if len(ref) != 300 or ref.shape != result.shape:
            raise ValueError("unexpected proposal shape")
        if not np.allclose(result, ref, rtol=1e-4, atol=1e-4):
            # Match jointly so independent permutations of scores and boxes cannot pass.
            assignment = import_module("scipy.optimize").linear_sum_assignment
            distances = import_module("scipy.spatial.distance").cdist(ref, result)
            _, order = assignment(distances)
            moved = int(np.count_nonzero(order != np.arange(len(order))))
            actual = [a[:, order, :] for a in actual]
    errors = []
    for expected, observed in zip(reference, actual, strict=True):
        np.testing.assert_allclose(observed, expected, rtol=1e-4, atol=1e-4)
        errors.append(float(np.max(abs(observed - expected))))
    return max(errors), moved


def export_graph(model: Any, yolo: bool, x: Any, torch: Any, path: Path) -> Any:
    onnx = import_module("onnx")

    # Bind the raw detector output before any host-side ranking.
    class Raw(torch.nn.Module):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__()
            self.detector = model

        def forward(self, pixels: Any) -> Any:
            raw = self.detector(pixels)
            return (raw,) if yolo else (raw.logits, raw.pred_boxes)

    wrapper = Raw().eval()
    names = ["boxes_objectness_classes"] if yolo else ["logits", "boxes"]
    with torch.no_grad():
        torch.onnx.export(
            wrapper,
            x,
            str(path),
            input_names=["pixels"],
            output_names=names,
            opset_version=17,
            dynamo=False,
            external_data=False,
        )
    onnx.checker.check_model(str(path))
    return wrapper


def export(
    model: Any,
    yolo: bool,
    x: Any,
    torch: Any,
    path: Path,
    extra: list[Any],
    *,
    reference_cpu: bool = False,
) -> Row:
    ort = import_module("onnxruntime")
    wrapper = export_graph(model, yolo, x, torch, path)
    with torch.no_grad():
        references = [t.detach().cpu().numpy() for t in wrapper(x)]
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    if reference_cpu:
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    session = ort.InferenceSession(
        str(path), sess_options=options, providers=["CPUExecutionProvider"]
    )
    if session.get_inputs()[0].shape != list(x.shape):
        raise ValueError("ONNX input is not fixed")
    inputs = {"pixels": x.cpu().numpy()}
    errors = [compare_outputs(references, session.run(None, inputs), yolo)]
    for sample in extra:
        with torch.no_grad():
            native = [t.detach().cpu().numpy() for t in wrapper(sample)]
        outputs = session.run(None, {"pixels": sample.cpu().numpy()})
        errors.append(compare_outputs(native, outputs, yolo))
    timings = []
    for _ in range(10):
        start = perf_counter()
        session.run(None, inputs)
        timings.append(1000 * (perf_counter() - start))
    return {
        "onnxruntime": ort.__version__,
        "onnx": artifact(path),
        "max_abs_difference": max(pair[0] for pair in errors),
        "reordered_rows_by_frame": [pair[1] for pair in errors],
        "onnx_parity_frames": 1 + len(extra),
        "onnx_cpu_median_ms": float(np.median(timings)),
        "onnx_cpu_samples_ms": timings,
    }


def artifact(path: Path) -> Row:
    with path.open("rb") as stream:
        return dict(
            path=path.relative_to(ROOT).as_posix(),
            bytes=path.stat().st_size,
            sha256=hashlib.file_digest(stream, "sha256").hexdigest(),
        )


def run(args: argparse.Namespace) -> None:
    if args.size < 192 or args.size % 32 or args.epochs < 1:
        raise ValueError("invalid size or epochs")
    os.environ["HF_HUB_OFFLINE"] = "1"
    sys.dont_write_bytecode = True
    if args.release:
        from ml.training.reviewed import load_release

        rows, images, splits, record = load_release(args.release)
    else:
        record = json.loads(REVIEW.read_text())["training"]
        rows, images = generate()
        splits = review(rows, images, record)
    torch = import_module("torch")
    torch.manual_seed(101)
    torch.set_num_threads(2)
    if args.device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("no CUDA device")
    yolo = args.train_yolox
    name = "yolox-s" if yolo else "rtdetr-v2-r18vd"
    run_root = OUT / "runs" / args.release if args.release else OUT
    if args.device == "cuda":
        run_root = run_root / "cuda"
    output = safe_directory(run_root / (name if yolo else name + "-scratch"))
    model = model_for(yolo, torch).to(args.device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0001, foreach=False)
    split_ids = [[i for i, r in enumerate(rows) if r["split"] == s] for s in SPLITS]
    train, calibration, test = split_ids
    effects = ("clear", "rain", "blur", "night", "fog", "glare")

    def pixels(i: int, effect: str = "clear", epoch: int = 0) -> Any:
        img = weather(images[i], effect, 100 * epoch + i, rows[i]["gap_m"])
        t = torch.from_numpy(img).permute(2, 0, 1).float()[None].to(args.device) / 255.0
        return torch.nn.functional.interpolate(
            t, size=(args.size, args.size), mode="bilinear", align_corners=False
        )

    def sync() -> None:
        if args.device == "cuda":
            torch.cuda.synchronize()

    history = []
    for epoch in range(args.epochs):
        model.train()
        losses = []
        order = np.random.default_rng(101 + epoch).permutation(train).tolist()
        sync()
        start = perf_counter()
        for offset in range(0, len(train), 2):
            batch = order[offset : offset + 2]
            x = torch.cat([pixels(i, effects[(i + i // 6 + epoch) % 6], epoch) for i in batch])
            labels = []
            for i in batch:
                lft, top, rgt, bot = rows[i]["xyxy"]
                labels.append(
                    [rows[i]["class_id"], (lft + rgt) / 2, (top + bot) / 2, rgt - lft, bot - top]
                )
            target = torch.tensor(labels, dtype=torch.float32, device=args.device)
            optimizer.zero_grad(set_to_none=True)
            if yolo:
                target[:, 1:] *= args.size
                loss = model(x, target[:, None, :])["total_loss"]
            else:
                loss = model(
                    pixel_values=x,
                    labels=[dict(class_labels=t[:1].long(), boxes=t[None, 1:]) for t in target],
                ).loss
            if not math.isfinite(loss.item()):
                raise ValueError("invalid loss")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
            optimizer.step()
            losses.append(loss.item())
        sync()
        history.append(
            dict(
                epoch=epoch + 1,
                loss=float(np.mean(losses)),
                images_per_second=len(train) / (perf_counter() - start),
            )
        )
        print(name, history[-1], flush=True)
    del optimizer
    model.zero_grad(set_to_none=True)
    model.eval()
    if not yolo:
        # Short scratch runs otherwise retain the untrained running moments.
        # Re-estimate on the training partition alone, with dropout disabled.
        norms = [m for m in model.modules() if isinstance(m, torch.nn.BatchNorm2d)]
        for norm in norms:
            norm.reset_running_stats()
            norm.momentum = None
            norm.train()
        with torch.no_grad():
            for j in range(0, len(train), 4):
                model(torch.cat([pixels(i) for i in train[j : j + 4]]))
        model.eval()
    weights = output / "model.safetensors"
    import_module("safetensors.torch").save_model(model, str(weights))
    metrics: Row = dict(
        model=name,
        scope="REVIEWED_TRAINING_ONLY" if args.release else "SYNTHETIC_SMOKE_ONLY",
        initialization="random",
        train_only_bn_refresh=not yolo,
        seed=101,
        shape=[1, 3, args.size, args.size],
        device=args.device,
        torch=torch.__version__,
        history=history,
        batch_size=2,
        classes=CLASSES,
        split_sha256=splits,
        dataset_sha256=record["dataset_sha256"],
        counts=list(map(len, split_ids)),
        trainable_parameters=sum(p.numel() for p in model.parameters() if p.requires_grad),
        checkpoint=artifact(weights),
        hailo="UNVERIFIED",
        physical="PHYSICAL_GATE_OPEN",
    )
    x = pixels(calibration[0])
    with torch.no_grad():
        model(x)
        sync()
        latencies = []
        for _ in range(10):
            start = perf_counter()
            model(x)
            sync()
            latencies.append((perf_counter() - start) * 1000)
        metrics.update(fp32_median_ms=float(np.median(latencies)), fp32_samples_ms=latencies)
        for key, group in [("validation", calibration), ("test", test)]:
            detections = [
                d
                for j, i in enumerate(group)
                for d in predictions(model(pixels(i)), yolo, args.size, j)
            ]
            metrics[key] = evaluate([rows[i] for i in group], detections)
    (output / "train.json").write_text(json.dumps(metrics, indent=2))
    if args.export_onnx:
        metrics.update(
            export(
                model,
                yolo,
                x,
                torch,
                output / "detector.onnx",
                [pixels(i) for i in calibration[1:]],
            )
        )
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2, allow_nan=False) + "\n")
    print(metrics["test"], metrics["fp32_median_ms"], metrics.get("onnx_cpu_median_ms"))
