"""CPU only. Synthetic gradient checks and evaluation-only Pandar128 frame."""

import argparse
import hashlib
import json
import sys
import time
from importlib import import_module
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, NoReturn

import numpy as np

# Run 10C optional CPU environment. Keep CLI help and unrelated modes usable without a GPU stack.


def namespace(name: str, path: Path) -> ModuleType:
    mod = ModuleType(name)
    mod.__path__ = [str(path)]
    sys.modules[name] = mod
    return mod


def lane(root: Path, name: str, out: Path) -> Any:
    torch = import_module("torch")
    if name == "ufld":
        sys.path.insert(0, str(root / "Ultra-Fast-Lane-Detection"))
        parsingNet = import_module("model.model").parsingNet

        return parsingNet(pretrained=False, backbone="18")
    if name == "lanedet":
        # Load CPU modules without package-level CUDA ops.
        base = root / "lanedet/lanedet"
        for sub in ("", "models", "models.backbones", "models.heads"):
            namespace("lanedet" + ("." + sub if sub else ""), base / sub.replace(".", "/"))
        resnet18 = import_module("lanedet.models.backbones.resnet").resnet18
        LaneCls = import_module("lanedet.models.heads.lane_cls").LaneCls

        class Net(import_module("torch.nn").Module):  # type: ignore[misc]
            def __init__(self) -> None:
                super().__init__()
                self.encoder = resnet18(pretrained=False, in_channels=[64, 128, 256, 512])
                self.head = LaneCls((37, 10, 4), SimpleNamespace(featuremap_out_channel=512))

            def forward(self, x: Any) -> Any:
                return self.head(self.encoder(x))["cls"]

        return Net()
    sys.path.insert(0, str(root / "LaneATT"))

    # The upstream NMS extension requires CUDA. Export raw pre-NMS proposals.
    def unsupported(*args: object, **kwargs: object) -> NoReturn:
        raise RuntimeError("CUDA NMS unavailable")

    shim = ModuleType("nms")
    vars(shim)["nms"] = unsupported
    sys.modules["nms"] = shim

    class Raw(import_module("lib.models").LaneATT):  # type: ignore[misc]
        def nms(self, proposals: Any, *args: object) -> Any:
            return proposals

    freq = out / "anchor_fixture.pt"
    torch.save(torch.arange(2784).remainder(23), freq)
    return Raw(
        backbone="resnet18",
        pretrained_backbone=False,
        img_h=288,
        img_w=800,
        anchor_feat_channels=8,
        anchors_freq_path=freq,
        topk_anchors=64,
    )


def tracker() -> None:
    sv = import_module("supervision")
    trackers = import_module("trackers")

    for impl in (trackers.ByteTrackTracker, trackers.BoTSORTTracker, trackers.McByteTracker):
        engine = impl(**({} if impl == trackers.ByteTrackTracker else {"enable_cmc": False}))
        ids = []
        start = time.perf_counter()
        for i in range(100):
            d = sv.Detections(
                xyxy=np.array([[i, 20, i + 50, 80]], dtype=np.float32),
                confidence=np.array([0.95]),
                class_id=np.array([0]),
            )
            result = engine.update(d)
            ids.append(int(result.tracker_id[0]))
        elapsed = time.perf_counter() - start
        assert len(set(ids[2:])) == 1 and min(ids[2:]) >= 0
        print(impl.__name__, len(ids), ids[:4], 100 / elapsed, flush=True)


def depth(root: Path) -> Any:
    AutoModelForDepthEstimation = import_module("transformers").AutoModelForDepthEstimation

    path = root / "depthsmall"
    if (
        hashlib.sha256((path / "model.safetensors").read_bytes()).hexdigest()
        != "3152477ce0d8d6978d76b995120de97cb5b928701fd0f817769f59e249a16b70"
    ):
        raise ValueError("unexpected checkpoint")

    class Relative(import_module("torch.nn").Module):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__()
            self.net = AutoModelForDepthEstimation.from_pretrained(
                path, local_files_only=True, use_safetensors=True, attn_implementation="eager"
            )

        def forward(self, x: Any) -> Any:
            return self.net(pixel_values=x).predicted_depth

    return Relative()


def run(root: Path, out: Path, name: str) -> None:
    torch = import_module("torch")
    torch.set_num_threads(2)
    torch.manual_seed(10)
    if name == "tracking":
        tracker()
        return
    onnx = import_module("onnx")
    ort = import_module("onnxruntime")
    nn = torch.nn
    F = import_module("torch.nn.functional")
    out.mkdir(exist_ok=True, parents=True)
    stats: dict[str, object] = {"name": name}
    if name == "depth":
        model = depth(root)
        size = (224, 392)
    else:
        model = lane(root, name, out)
        size = (288, 800)
        sample = torch.zeros((1, 3, *size))
        labels = torch.full((1, 10, 4), 36, dtype=torch.long)
        for row in range(10):
            for channel, index in ((1, 16 - row), (2, 20 + row)):
                labels[0, row, channel] = index
                sample[:, :, row * 28 : (row + 1) * 28, index * 22 : index * 22 + 5] = 1
        optimizer = torch.optim.SGD(model.parameters(), lr=0.0001)
        y = model(sample)
        if name == "laneatt":
            # Binary foreground smoke target for the nearest bottom anchor.
            logits = y[:, :, :2].transpose(1, 2)
            labels = torch.zeros_like(y[:, :, 0], dtype=torch.long)
            idx = (model.anchors[:, 5] - 154).abs().argmin()
            labels[0, idx] = 1
        else:
            logits = y
        loss = F.cross_entropy(logits, labels)
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
        optimizer.step()
        stats["synthetic_ce"] = loss.item()
    model.eval()
    # No gradient or optimizer sees the held-out German road frame.
    frame = root / "frame.npy"
    if (
        hashlib.sha256(frame.read_bytes()).hexdigest()
        != "0273f26d0f767f9b588ba33203e89a34f21ac37d87f5a6037eaa668ad357fbf4"
    ):
        raise ValueError("expected pinned evaluation frame")
    image = (
        torch.from_numpy(np.load(frame, allow_pickle=False)).permute(2, 0, 1)[None].float() / 255
    )
    x = F.interpolate(image, size=size, mode="bilinear", align_corners=False)
    x = (x - torch.tensor([0.485, 0.456, 0.406])[None, :, None, None]) / torch.tensor(
        [0.229, 0.224, 0.225]
    )[None, :, None, None]
    path = out / (name + ".onnx")
    with torch.no_grad():
        expected = model(x).numpy()
        torch.onnx.export(
            model, x, path, opset_version=17, input_names=["image"], output_names=[name]
        )
    onnx.checker.check_model(str(path))
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    session = ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])
    inputs = {"image": x.numpy()}
    result = session.run(None, inputs)[0]
    np.testing.assert_allclose(expected, result, rtol=0.001, atol=0.001, equal_nan=False)
    start = time.perf_counter()
    for _ in range(20):
        session.run(None, inputs)
    elapsed = time.perf_counter() - start
    stats.update(
        ms=elapsed * 50,
        fps=20 / elapsed,
        shape=list(result.shape),
        max_abs=float(np.abs(result - expected).max()),
    )
    print(json.dumps(stats))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("name", choices=["ufld", "lanedet", "laneatt", "depth", "tracking"])
    args = parser.parse_args()
    run(args.root.resolve(), args.out.resolve(), args.name)
