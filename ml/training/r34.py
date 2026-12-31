"""Pinned RT-DETRv2-R34VD transfer and static graph preflight. No dataset grants here."""

import json
from importlib import import_module
from pathlib import Path
from runpy import run_path
from typing import Any
from urllib.request import urlopen

import numpy as np
from PIL import Image

from ml.training.detector import export_graph
from ml.training.synthetic import CLASSES, REVIEW, ROOT, Row, digest, generate, review
from pod.bench.edge import R34, SHAPES, SIDE, ontology

PRIMARY = "PekingU/rtdetr_v2_r34vd"
REV = "5d60d8fb5eb2a3ee5575bf200ecbce4e2cfa420c"
LICENSE = "Apache-2.0"
CARD = f"https://huggingface.co/{PRIMARY}/blob/{REV}/README.md"
FILES = {
    "README.md": "3051f9be49a3581160e86b0e361ca0b839eb844f93b5283569d49ef1460506b1",
    "config.json": "9315791fc96f2e1014d98c44485c1aeaea282f6093f29dc2fb249af3fd57ef75",
    "preprocessor_config.json": "cd38cd59999e7a95d68e487fbe5132df3d4e5c32a0836add57e6126ba0c4eaf1",
    "model.safetensors": "d67528a6c4bbaece03d65feefbba94052894aa6520aa1f65c083cd0f7b92d612",
}


def verified(directory: Path, *, fetch: bool = False) -> None:
    """A clean local directory avoids adapter auto-discovery or alternate checkpoints."""
    if fetch:
        directory.mkdir(mode=0o700, parents=True, exist_ok=False)
        for name, sha in FILES.items():
            with urlopen(
                f"https://huggingface.co/{PRIMARY}/resolve/{REV}/{name}", timeout=90
            ) as src:
                data = src.read(126_000_000)
            if digest(data) != sha:
                raise ValueError("untrusted download")
            with (directory / name).open("xb") as stream:
                stream.write(data)
    if directory.is_symlink() or set(p.name for p in directory.iterdir()) != set(FILES):
        raise ValueError("expected only the pinned R34 files")
    for name, sha in FILES.items():
        path = directory / name
        if path.is_symlink() or not path.is_file() or digest(path.read_bytes()) != sha:
            raise ValueError(f"invalid R34 SHA-256 for {name}")
    if "\nlicense: apache-2.0\n" not in (directory / "README.md").read_text(encoding="utf8"):
        raise ValueError("missing weight license")


def detector(directory: Path) -> Any:
    """Transfer the COCO backbone, queries and regression. No fake road-surface classes."""
    verified(directory)
    ontology()
    hf = import_module("transformers")
    source, info = hf.RTDetrV2ForObjectDetection.from_pretrained(
        directory, local_files_only=True, use_safetensors=True, output_loading_info=True
    )
    if any(info.values()) or source.config.backbone_config.depths != [3, 4, 6, 3]:
        raise ValueError("incomplete R34 weights")
    cfg = hf.RTDetrV2Config.from_json_file(str(directory / "config.json"))
    cfg.id2label = dict(enumerate(CLASSES))
    cfg.label2id = {v: k for k, v in cfg.id2label.items()}
    cfg.use_pretrained_backbone = False
    model = hf.RTDetrV2ForObjectDetection(cfg)
    # Only class-dependent rows differ. Animal and vehicle groups use the
    # centroid of the relevant source rows. Initialize the two novel logits to a 1% prior.
    dst = model.state_dict()
    for name, weight in source.state_dict().items():
        target = dst[name]
        if weight.shape == target.shape:
            dst[name] = weight
        else:
            if not any(key in name for key in ("class_embed", "enc_score_head")):
                raise ValueError("unexpected transfer tensor")
            for i, indices in enumerate(([2, 5, 7], [1, 3], [0], [16, 19])):
                target[i].copy_(weight[indices].mean(0))
            if "denoising_class_embed" in name:
                target[-1].copy_(weight[-1])
            else:
                target[4:].fill_(-4.59511985 if name.endswith("bias") else 0)
    model.load_state_dict(dst, strict=True)
    return model


def static_check(path: Path) -> Row:
    """Model Zoo 2.20 input contract plus exact detector axes and output ordering."""
    harness = run_path(str(ROOT / "tools/run10c/hailo8l.py"))
    result = harness["inspect"](path)
    graph = import_module("onnx").load(path, load_external_data=False).graph
    for tensor, shape in zip(
        [*graph.input, *graph.output], [(1, 3, SIDE, SIDE), *SHAPES[R34]], strict=True
    ):
        kind = tensor.type.tensor_type
        if kind.elem_type != 1 or tuple(d.dim_value for d in kind.shape.dim) != shape:
            raise ValueError("static RGB float32 batch one and two static heads required")
    if [x.name for x in graph.output] != ["logits", "boxes"]:
        raise ValueError("unexpected detector output order")
    return dict(**result, zoo=harness["ZOO"], model_zoo="2.20.0", hef="BLOCKED_SDK_UNAVAILABLE")


def predictions_match(reference: list[Any], actual: list[Any]) -> Row:
    """Compare all queries in application units, before any confidence filtering."""
    linear_sum_assignment = import_module("scipy.optimize").linear_sum_assignment
    cdist = import_module("scipy.spatial.distance").cdist

    def rows(pair: list[Any]) -> Any:
        if [x.shape for x in pair] != SHAPES[R34] or any(not np.isfinite(x).all() for x in pair):
            raise ValueError("non-finite or wrong six-class heads")
        logits, boxes = (x[0].astype(np.float64) for x in pair)
        scores = 1 / (1 + np.exp(-logits.clip(-80, 80)))
        centre, half = boxes[:, :2] * SIDE, boxes[:, 2:] * (SIDE / 2)
        return np.concatenate([scores, centre - half, centre + half], axis=1)

    a, b = rows(reference), rows(actual)
    # A single assignment for all six probabilities AND all four corners.
    limits = np.array([1e-4] * 6 + [0.5] * 4)
    cost = cdist(a / limits, b / limits, metric="chebyshev")
    for threshold in (0.25, 0.50, 0.90):
        # Check both sides of the runtime's inclusive and strict thresholds.
        compare = np.greater if threshold == 0.90 else np.greater_equal
        flips = cdist(compare(a[:, :6], threshold), compare(b[:, :6], threshold), metric="hamming")
        cost[flips > 0] = np.inf
    cost[cost > 1] = np.inf
    _, order = linear_sum_assignment(cost)
    delta = np.abs(a - b[order])
    return dict(
        reordered=int(np.count_nonzero(order != np.arange(300))),
        probability_max=float(delta[:, :6].max()),
        corner_max_px=float(delta[:, 6:].max()),
        raw_allclose=all(
            np.allclose(x, y[:, order], rtol=1e-4, atol=1e-4)
            for x, y in zip(reference, actual, strict=True)
        ),
    )


def reference_model(original: Any, torch: Any) -> Any:
    """CPU numerical oracle. Fold BN and accumulate dots in FP64 at static batch one.

    Use a copy so neither checkpoint parameters nor the accelerator graph are rewritten.
    Extracting patches explicitly avoids provider-specific fused Conv kernels.
    """
    from copy import deepcopy

    m = deepcopy(original)

    class Accurate(torch.nn.Module):  # type: ignore[misc]
        def __init__(self, c: Any) -> None:
            super().__init__()
            if (
                c.dilation != (1, 1)
                or c.groups != 1
                or any(a != b for a, b in (c.kernel_size, c.padding, c.stride))
                or c.padding_mode != "zeros"
            ):
                raise ValueError("unsupported reference convolution")
            self.weights = c.weight
            self.bias = c.bias
            self.s = c.stride[0]
            self.p = c.padding[0]
            self.k = c.kernel_size[0]

        def forward(self, x: Any) -> Any:
            if self.p:
                x = torch.nn.functional.pad(x, (self.p,) * 4)
            h = (int(x.shape[2]) - self.k) // self.s + 1
            w = (int(x.shape[3]) - self.k) // self.s + 1
            tiles = [
                x[:, :, i : i + self.s * h : self.s, j : j + self.s * w : self.s]
                for i in range(self.k)
                for j in range(self.k)
            ]
            X = torch.cat(tiles, 1).reshape(1, -1, h * w)
            K = self.weights.permute(0, 2, 3, 1).flatten(1)
            y = (K.double() @ X.double()).float().reshape(1, -1, h, w)
            if self.bias is not None:
                y = y + self.bias.view(1, -1, 1, 1)
            return y

    class Linear(torch.nn.Module):  # type: ignore[misc]
        def __init__(self, layer: Any) -> None:
            super().__init__()
            self.lin = layer.double()

        def forward(self, x: Any) -> Any:
            return self.lin(x.double()).float()

    for module in list(m.modules()):
        layers = list(module.named_children())
        for (n1, l1), (n2, l2) in zip(layers, layers[1:], strict=False):
            if isinstance(l1, torch.nn.Conv2d) and hasattr(l2, "running_mean"):
                if not hasattr(l2, "eps"):
                    l2.eps = 1e-5
                setattr(module, n1, torch.nn.utils.fusion.fuse_conv_bn_eval(l1, l2))
                setattr(module, n2, torch.nn.Identity())
    for module in list(m.modules()):
        for name, layer in module.named_children():
            if isinstance(layer, torch.nn.Conv2d):
                setattr(module, name, Accurate(layer))
            if isinstance(layer, torch.nn.Linear):
                setattr(module, name, Linear(layer))

    class Fixed(torch.nn.Module):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__()
            self.core = m

        def forward(self, x: Any) -> Any:
            result = self.core(x)
            result.logits = result.logits.reshape(1, 300, 6)
            result.pred_boxes = result.pred_boxes.reshape(1, 300, 4)
            return result

    return Fixed().eval()


def export_six(model: Any, out: Path, *, reference: bool = False) -> Row:
    """Six reviewed synthetic evaluation scenes, one per class. No gradients."""
    torch = import_module("torch")
    ort = import_module("onnxruntime")
    rows, images = generate()
    review(rows, images, json.loads(REVIEW.read_bytes())["training"])
    batches: list[Any] = []
    for row, rgb in zip(rows, images, strict=True):
        if row["split"] != "evaluation":
            continue
        if row["class_id"] != len(batches):
            raise ValueError("fixture order")
        pixels = np.array(Image.fromarray(rgb).resize((SIDE, SIDE), Image.Resampling.BILINEAR))
        batches.append(
            torch.from_numpy(pixels).permute(2, 0, 1).unsqueeze(0).float().contiguous() / 255
        )
    if len(batches) != 6:
        raise ValueError("missing fixture")
    path = out / "r34.onnx"
    if path.exists() or path.is_symlink():
        raise FileExistsError(path)
    model = model.cpu().float().eval()
    if reference:
        model = reference_model(model, torch)
    wrapper = export_graph(model, False, batches[0], torch, path)
    checked = static_check(path)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    if reference:
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
    session = ort.InferenceSession(
        str(path), sess_options=options, providers=["CPUExecutionProvider"]
    )
    parity = []
    with torch.no_grad():
        for batch in batches:
            native = [x.numpy() for x in wrapper(batch)]
            parity.append(predictions_match(native, session.run(None, {"pixels": batch.numpy()})))
    report: Row = dict(
        mode="REFERENCE_ONLY" if reference else "ACCELERATOR_CANDIDATE",
        primary=PRIMARY,
        revision=REV,
        license=LICENSE,
        card=CARD,
        source_sha256=FILES,
        classes=CLASSES,
        static_check=checked,
        deployment="PHYSICAL_GATE_OPEN",
        prediction_parity=parity,
        raw_tensor_parity_frames=sum(int(row["raw_allclose"]) for row in parity),
        production_approved=False,
    )
    with (out / "export.json").open("x", encoding="utf8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
    if reference and report["raw_tensor_parity_frames"] != 6:
        raise ValueError("raw reference parity failed")
    return report
