"""Optional Kaggle ML runtime. Use the R18 architecture without external training weights."""

import json
import urllib.request
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np

MODEL = "PekingU/rtdetr_v2_r18vd"
REV = "5650961749fa93567c0d46fc7f43ea4f9e914107"


def build(labels: list[str], smoke: bool) -> Any:
    hf = import_module("transformers")
    if smoke:
        config = hf.RTDetrV2Config(
            backbone_config=dict(
                model_type="rt_detr_resnet",
                depths=[2] * 4,
                hidden_sizes=[64, 128, 256, 512],
                layer_type="basic",
                out_features=["stage2", "stage3", "stage4"],
                out_indices=[2, 3, 4],
            ),
            encoder_in_channels=[128, 256, 512],
            decoder_layers=3,
            num_queries=30,
            num_denoising=10,
            disable_custom_kernels=True,
        )
    else:
        with urllib.request.urlopen(
            f"https://huggingface.co/{MODEL}/resolve/{REV}/config.json", timeout=60
        ) as response:
            data = response.read()
        if (
            sha256(data).hexdigest()
            != "ed051ec77cb41c5d9d5e3af21a979b1e890599dfd68434d7636ff82ded4c1527"
        ):
            raise ValueError("unreviewed configuration")
        config = hf.RTDetrV2Config.from_dict(json.loads(data))
    config.id2label = dict(enumerate(labels))
    config.label2id = {label: i for i, label in enumerate(labels)}
    config.freeze_backbone_batch_norms = False
    model = hf.RTDetrV2ForObjectDetection(config)
    nn = import_module("torch.nn")
    for module in model.modules():
        # Small random BN scales collapse spatial features into tied top-k scores.
        if isinstance(module, nn.BatchNorm2d):
            nn.init.ones_(module.weight)
        if isinstance(module, nn.Conv2d):
            nn.init.kaiming_normal_(module.weight, mode="fan_in", nonlinearity="relu")
    return model


def export(model: Any, sample: Any, target: Path) -> float:
    torch = import_module("torch")
    nn = import_module("torch.nn")

    class Detector(nn.Module):  # type: ignore[misc, name-defined]
        def __init__(self) -> None:
            super().__init__()
            self.model = model.cpu().float().eval()

        def forward(self, image: Any) -> tuple[Any, Any]:
            predictions = self.model(pixel_values=image)
            return predictions.pred_boxes[0], predictions.logits[0].sigmoid()

    net = Detector().eval()
    x = sample[:1].cpu().float().contiguous()
    with torch.no_grad():
        expected = net(x)
        torch.onnx.export(
            net,
            x,
            str(target),
            opset_version=17,
            dynamo=False,
            external_data=False,
            input_names=["image"],
            output_names=["boxes", "scores"],
        )
    onnx = import_module("onnx")
    graph = onnx.load(target, load_external_data=False)
    for output, value in zip(graph.graph.output, expected, strict=True):
        for dim, size in zip(output.type.tensor_type.shape.dim, value.shape, strict=True):
            dim.dim_value = int(size)
    onnx.checker.check_model(graph)
    onnx.save(graph, target, save_as_external_data=False)
    ort = import_module("onnxruntime")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    session = ort.InferenceSession(str(target), opts, providers=["CPUExecutionProvider"])
    actual = session.run(None, {"image": x.numpy()})
    return parity(actual, [tensor.numpy() for tensor in expected])


def parity(actual: list[Any], expected: list[Any]) -> float:
    # TopK may reorder nearly tied proposals. Match complete detections bijectively.
    observed = np.concatenate(actual, axis=1)
    reference = np.concatenate(expected, axis=1)
    if observed.shape != reference.shape or not np.isfinite(observed).all():
        raise ValueError("invalid proposal set")
    distances = import_module("scipy.spatial.distance").cdist(reference, observed)
    _, order = import_module("scipy.optimize").linear_sum_assignment(distances)
    np.testing.assert_allclose(observed[order], reference, rtol=1e-3, atol=1e-4, equal_nan=False)
    return float(np.abs(observed[order] - reference).max())
