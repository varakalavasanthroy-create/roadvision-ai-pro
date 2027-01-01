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
from pod.bench.edge import R34, SHAPES, SIDE, ontology, r34_session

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
    for threshold in (0.20, 0.25, 0.50, 0.90):
        # Check both sides of the runtime's inclusive and strict thresholds.
        compare = np.greater if threshold == 0.90 else np.greater_equal
        flips = cdist(compare(a[:, :6], threshold), compare(b[:, :6], threshold), metric="hamming")
        cost[flips > 0] = np.inf
    cost[cost > 1] = np.inf
    _, order = linear_sum_assignment(cost)
    delta = np.abs(a - b[order])
    # Also check the inclusive deployment decisions using FP32 sigmoid, before top-k.
    deployed = [1 / (1 + np.exp(-pair[0][0].clip(-80, 80))) for pair in (reference, actual)]
    counts = {}
    for threshold in (0.25, 0.20):
        accepted = deployed[0] >= threshold
        if not np.array_equal(accepted, deployed[1][order] >= threshold):
            raise ValueError("device confidence decision drift")
        counts[f"{threshold:.2f}"] = int(accepted.sum())
    pairs = [(x, y[:, order]) for x, y in zip(reference, actual, strict=True)]
    maxima = [float(np.abs(x - y).max()) for x, y in pairs]
    return dict(
        reordered=int(np.count_nonzero(order != np.arange(300))),
        probability_max=float(delta[:, :6].max()),
        corner_max_px=float(delta[:, 6:].max()),
        accepted_scores=counts,
        max_abs_diff=max(maxima),
        logits_max_abs_diff=maxima[0],
        boxes_max_abs_diff=maxima[1],
        raw_allclose=all(np.allclose(x, y, rtol=1e-4, atol=1e-4) for x, y in pairs),
    )


def _folded_copy(original: Any, torch: Any) -> Any:
    from copy import deepcopy

    m = deepcopy(original)
    for module in list(m.modules()):
        layers = list(module.named_children())
        for (n1, l1), (n2, l2) in zip(layers, layers[1:], strict=False):
            if isinstance(l1, torch.nn.Conv2d) and hasattr(l2, "running_mean"):
                if not hasattr(l2, "eps"):
                    l2.eps = 1e-5
                setattr(module, n1, torch.nn.utils.fusion.fuse_conv_bn_eval(l1, l2))
                setattr(module, n2, torch.nn.Identity())
    return m


def _split_fp32(x: Any, bits: int, axes: tuple[int, ...] | None) -> tuple[Any, Any]:
    """Split a finite FP32 tensor into leading and residual terms on a common grid.

    Adding then removing a scaled maximum uses binary32 rounding to isolate
    leading bits. Keep the residual, including for small or negative values.
    Reassociation of these two operations would invalidate compensation.
    """
    scale = x.detach().abs().amax(dim=axes, keepdim=True) * float(2 ** (24 - bits))
    lead = (x + scale) - scale
    return lead, x - lead


def fp32_candidate(original: Any, torch: Any) -> Any:
    """Compensate reduction-order drift without FP64, Q/DQ or head transformations.

    Reserve ceil(log2(K)) significand bits for growth over K products.
    Compute the leading dot separately so the two small residual dots are
    summed together before they can be lost to a much larger partial sum.
    xW = x_hi W_hi + (x_lo W + x_hi W_lo). Bias is added exactly once.
    """
    model = _folded_copy(original, torch)

    class Compensated(torch.nn.Module):  # type: ignore[misc]
        def __init__(self, layer: Any) -> None:
            super().__init__()
            self.layer = layer
            self.conv = isinstance(layer, torch.nn.Conv2d)
            if self.conv and (layer.groups != 1 or layer.padding_mode != "zeros"):
                raise ValueError("unsupported R34 convolution")
            terms = int(layer.weight[0].numel())
            bits = 24 - (terms - 1).bit_length()
            if bits < 2 or layer.weight.dtype != torch.float32:
                raise ValueError("expected FP32 R34 weights and bounded reduction")
            self.input_bits = bits // 2
            self.weight_bits = bits - self.input_bits

        def dot(self, x: Any, weight: Any) -> Any:
            if self.conv:
                c = self.layer
                return torch.nn.functional.conv2d(x, weight, None, c.stride, c.padding, c.dilation)
            return torch.nn.functional.linear(x, weight)

        def forward(self, x: Any) -> Any:
            weight, bias = self.layer.weight, self.layer.bias
            high, low = _split_fp32(x, self.input_bits, None if self.conv else (-1,))
            main, residual = _split_fp32(weight, self.weight_bits, (1, 2, 3) if self.conv else (1,))
            y = self.dot(high, main) + (self.dot(low, weight) + self.dot(high, residual))
            if bias is not None:
                y = y + (bias.view(1, -1, 1, 1) if self.conv else bias)
            return y

    for module in list(model.modules()):
        for name, layer in module.named_children():
            if isinstance(layer, (torch.nn.Conv2d, torch.nn.Linear)):
                setattr(module, name, Compensated(layer))
    return model.eval()


def reference_model(original: Any, torch: Any) -> Any:
    """CPU numerical oracle. Fold BN and accumulate dots in FP64 at static batch one.

    Use a copy so neither checkpoint parameters nor the accelerator graph are rewritten.
    Extracting patches explicitly avoids provider-specific fused Conv kernels.
    """
    m = _folded_copy(original, torch)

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


def evaluation_inputs() -> list[Any]:
    """Six reviewed synthetic evaluation scenes in ontology order."""
    torch = import_module("torch")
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
    return batches


def export_six(model: Any, out: Path, *, reference: bool = False) -> Row:
    """Verify raw heads on CPU, including an independent oracle for the candidate."""
    torch = import_module("torch")
    batches = evaluation_inputs()
    path = out / "r34.onnx"
    if path.exists() or path.is_symlink():
        raise FileExistsError(path)
    model = model.cpu().float().eval()
    # Standalone offline export only. Do not change global CPU settings in the pod.
    threads = torch.get_num_threads()
    try:
        torch.set_num_threads(2)
        with torch.no_grad():
            # Preserve the independent two-thread CPU oracle. Serialize eager
            # FP32 reductions so the host core count cannot change the baseline.
            native = reference_model(model, torch)
            anchors = []
            if not reference:
                for batch in batches:
                    output = native(batch)
                    anchors.append([output.logits.numpy(), output.pred_boxes.numpy()])
                native = fp32_candidate(model, torch)
                torch.set_num_threads(1)
            wrapper = export_graph(native, False, batches[0], torch, path)
            checked = static_check(path)
            if not reference:
                from pod.perception.quantization_eval import validate_fp32_onnx

                if validate_fp32_onnx(path) != checked["sha256"]:
                    raise ValueError("FP32 graph changed during validation")
            session = r34_session(str(path))
            parity = []
            oracle_parity = []
            for index, batch in enumerate(batches):
                expected = [x.numpy() for x in wrapper(batch)]
                actual = session.run(["logits", "boxes"], {"pixels": batch.numpy()})
                parity.append(predictions_match(expected, actual))
                if not reference:
                    oracle_parity.append(predictions_match(anchors[index], actual))
    finally:
        torch.set_num_threads(threads)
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
        ort_optimizations="ORT_DISABLE_ALL",
        native_cpu_threads=2 if reference else 1,
        cpu_oracle_parity=oracle_parity,
        raw_tensor_parity_frames=sum(
            int(row["raw_allclose"] and (reference or oracle_parity[i]["raw_allclose"]))
            for i, row in enumerate(parity)
        ),
        production_approved=False,
    )
    with (out / "export.json").open("x", encoding="utf8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
    if report["raw_tensor_parity_frames"] != 6:
        raise ValueError(f"{report['mode']} raw tensor parity failed")
    return report
