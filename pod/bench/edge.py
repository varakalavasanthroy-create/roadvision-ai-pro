"""Native RGB -> static RoadVision detector heads. No image reconstruction or range inference."""

import hashlib
import json
import struct
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import import_module, metadata
from pathlib import Path
from time import monotonic_ns
from typing import Any

import numpy as np
import yaml
from numpy.typing import NDArray

from datasets.commercial.public_detection import _fields, _screen, exclusions
from ml.training.synthetic import CLASSES, ROOT
from pod.bench.platform_io import linux_driver

Rgb = NDArray[np.uint8]
Tensor = NDArray[np.float32]
Engine = Callable[[Tensor], Sequence[Tensor]]
SIDE = 640
YOLO = "yolox-s"
RT = "rtdetr-r18vd"
R34 = "rtdetr-r34vd"
R34_ORT = "1.23.2"
NAMES = {YOLO: ["boxes_objectness_classes"], RT: ["logits", "boxes"]}
SHAPES = {YOLO: [(1, 8400, 11)], RT: [(1, 300, 6), (1, 300, 4)]}
NAMES[R34] = NAMES[RT].copy()
SHAPES[R34] = SHAPES[RT].copy()


def ontology() -> dict[str, tuple[str, ...]]:
    data = yaml.safe_load((ROOT / "datasets/pipelines/indian_ontology_v1.yaml").read_text())
    groups = (
        ("tractor_trolley", "stalled_truck"),
        ("two_three_wheeler",),
        ("pedestrian",),
        ("cattle_dog",),
        ("pothole",),
        ("speed_breaker",),
    )
    if data["version"] != "IN-1" or {k for group in groups for k in group} | {
        "temp_barrier"
    } != set(data["classes"]):
        raise ValueError("review changed ontology")
    return dict(zip(CLASSES, groups, strict=True))


@dataclass(frozen=True)
class Detection:
    label: str
    score: float
    xyxy: tuple[float, float, float, float]

    def contains(self, pixel: tuple[float, float]) -> bool:
        x, y = pixel
        a, b, c, d = self.xyxy
        return a <= x <= c and b <= y <= d

    def overlaps(self, other: "Detection") -> bool:
        a, b, c, d = self.xyxy
        e, f, g, h = other.xyxy
        area = max(0, min(c, g) - max(a, e)) * max(0, min(d, h) - max(b, f))
        return self.label == other.label and area > 0.6 * (
            (c - a) * (d - b) + (g - e) * (h - f) - area
        )


def decode(model: str, outputs: Sequence[Tensor], threshold: float = 0.25) -> list[Detection]:
    if (
        not 0 < threshold <= 1
        or model not in SHAPES
        or [x.shape for x in outputs] != SHAPES[model]
        or any(x.dtype != np.float32 or not np.isfinite(x).all() for x in outputs)
    ):
        raise ValueError("require finite float32 static six-class heads")
    if model == YOLO:
        raw = outputs[0][0]
        boxes = raw[:, :4]
        if np.any((raw[:, 4:] < 0) | (raw[:, 4:] > 1)):
            raise ValueError("invalid probabilities")
        probs = raw[:, 4:5] * raw[:, 5:]
    else:
        logits = outputs[0][0]
        probs = 1 / (1 + np.exp(-logits.clip(-80, 80)))
        boxes = outputs[1][0] * SIDE
    order = np.argsort(-probs.ravel(), kind="stable")
    result: list[Detection] = []
    for index in order[: 1500 if model == YOLO else 300]:
        i, k = divmod(int(index), len(CLASSES))
        score = float(probs[i, k])
        if score < threshold:
            break
        x, y, w, h = map(float, boxes[i])
        xy = (
            max(0.0, x - w / 2),
            max(0.0, y - h / 2),
            min(float(SIDE), x + w / 2),
            min(float(SIDE), y + h / 2),
        )
        if xy[0] >= xy[2] or xy[1] >= xy[3]:
            continue
        det = Detection(CLASSES[k], score, xy)
        if model == YOLO and any(det.overlaps(old) for old in result):
            continue
        result.append(det)
        if len(result) == 100:
            break
    return result


def detect(
    rgb: Rgb, model: str, engine: Engine, *, scratch: Tensor | None = None, threshold: float = 0.25
) -> list[Detection]:
    """A synchronous worker may lend its private tensor until this call returns."""
    if rgb.shape != (SIDE, SIDE, 3) or rgb.dtype != np.uint8:
        raise ValueError("calibrated 640 square RGB required")
    shape = (1, 3, SIDE, SIDE)
    pixels = np.empty(shape, np.float32) if scratch is None else scratch
    if (
        pixels.shape != shape
        or pixels.dtype != np.float32
        or not pixels.flags.c_contiguous
        or not pixels.flags.writeable
        or not pixels.flags.owndata
        or np.shares_memory(rgb, pixels)
    ):
        raise ValueError("dedicated inference tensor required")
    try:
        np.copyto(pixels[0], rgb.transpose(2, 0, 1))
        pixels /= np.float32(255)
        return decode(model, engine(pixels), threshold)
    finally:
        pixels.fill(0)


def allowed_path(path: Path) -> None:
    _screen([str(path), str(path.resolve())], exclusions())
    if path.is_symlink() or not path.is_file():
        raise ValueError("regular artifact required")


def synthetic_export(path: Path, sha256: str, model: str) -> str:
    """Match the pinned notebook contract. This does not grant commercial rights."""
    from ml.training.glare import ARMS, MODE
    from scripts.build_glare_notebook import REF
    from scripts.build_road_notebook import SYNTHETIC_REVISION

    allowed_path(path)
    metrics = path.with_name("metrics.json")
    allowed_path(metrics)
    data = metrics.read_bytes()
    report = json.loads(data, object_pairs_hook=_fields)
    _screen(report, exclusions())
    if not isinstance(report, dict):
        raise ValueError("missing export metadata")
    export = report.get("onnx")
    pair = (
        model in (YOLO, RT)
        and report.get("scope") == "SYNTHETIC"
        and report.get("model") == model
        and report.get("source_revision") == SYNTHETIC_REVISION
        and report.get("registry_sha256") == ""
    )
    glare = (
        report.get("scope") == MODE
        and report.get("model") in ARMS
        and model == YOLO
        and report.get("architecture") == "YOLOX-S"
        and report.get("source_revision") == REF
        and "registry_sha256" not in report
    )
    if (
        not (pair or glare)
        or report.get("classes") != list(CLASSES)
        or report.get("initialization") != "scratch"
        or report.get("size") != SIDE
        or report.get("baseline_loaded", False) is not False
        or report.get("public_images", 0) != 0
        or not isinstance(export, dict)
        or export.get("sha256") != sha256
        or export.get("file") != path.name
        or path.suffix != ".onnx"
        or export.get("bytes") != path.stat().st_size
        or export.get("input") != [1, 3, SIDE, SIDE]
        or export.get("outputs") != NAMES[model]
        or export.get("opset") != 17
    ):
        raise ValueError("require matching synthetic notebook export")
    return hashlib.sha256(data).hexdigest()


def checked(path: Path, sha256: str) -> bytes:
    allowed_path(path)
    raw = path.read_bytes()
    if not raw or hashlib.sha256(raw).hexdigest() != sha256:
        raise ValueError("model hash mismatch")
    ontology()
    return raw


def r34_session(graph: str | bytes) -> Any:
    """Keep the tested FP32 reduction boundaries in export, audit and fallback."""
    ort = import_module("onnxruntime")
    if ort.__version__ != R34_ORT:
        raise ValueError(f"R34 requires ONNX Runtime {R34_ORT}. Requalify other CPU kernels.")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
    return ort.InferenceSession(graph, sess_options=options, providers=["CPUExecutionProvider"])


def onnx(path: Path, sha256: str, model: str) -> Engine:
    ort = import_module("onnxruntime")
    graph = checked(path, sha256)
    session = (
        r34_session(graph)
        if model == R34
        else ort.InferenceSession(graph, providers=["CPUExecutionProvider"])
    )
    (entry,) = session.get_inputs()
    if (
        entry.shape != [1, 3, SIDE, SIDE]
        or entry.type != "tensor(float)"
        or [r.name for r in session.get_outputs()] != NAMES[model]
    ):
        raise ValueError("incorrect static export")

    def run(batch: Tensor) -> Sequence[Tensor]:
        return list(session.run(NAMES[model], {entry.name: batch}))

    return run


@contextmanager
def hef(path: Path, sha256: str, model: str, heads: list[str]) -> Iterator[Engine]:
    """Raw decoded heads only, explicitly ordered using the reviewed compiler mapping."""
    if metadata.version("hailort") != "4.23.0":
        raise ValueError("require HailoRT 4.23.0")
    h = import_module("hailo_platform")
    artifact = h.HEF(checked(path, sha256))
    (entry,) = artifact.get_input_vstream_infos()
    shapes = {v.name: tuple(v.shape) for v in artifact.get_output_vstream_infos()}
    if (
        tuple(entry.shape) != (SIDE, SIDE, 3)
        or set(shapes) != set(heads)
        or len(heads) != len(shapes)
        or model not in SHAPES
        or len(heads) != len(SHAPES[model])
        or any(shapes[k] not in (s[1:], s) for k, s in zip(heads, SHAPES[model], strict=True))
    ):
        raise ValueError("unsupported HEF packing or output mapping")
    with h.VDevice() as device:
        cfg = h.ConfigureParams.create_from_hef(artifact, interface=h.HailoStreamInterface.PCIe)
        (group,) = device.configure(artifact, cfg)
        inputs = h.InputVStreamParams.make_from_network_group(
            group, quantized=False, format_type=h.FormatType.FLOAT32
        )
        outputs = h.OutputVStreamParams.make_from_network_group(
            group, quantized=False, format_type=h.FormatType.FLOAT32
        )
        with h.InferVStreams(group, inputs, outputs) as pipe, group.activate(group.create_params()):

            def run(batch: Tensor) -> Sequence[Tensor]:
                result = pipe.infer({entry.name: np.ascontiguousarray(batch.transpose(0, 2, 3, 1))})
                if any(result[k].shape != (1, *shapes[k]) for k in heads):
                    raise ValueError("HEF returned an unexpected batch")
                return [result[k].reshape(s) for k, s in zip(heads, SHAPES[model], strict=True)]

            yield run


def exposure(path: str, mode: str, hdr: bool) -> None:
    """Use standard V4L2 controls only. Reject clamped values or unsupported WDR."""
    ioctl = linux_driver("fcntl").ioctl

    absolute = {"night": 160, "glare": 5, "dusk": 80, "day": 20}[mode]
    with open(path, "r+b", buffering=0) as camera:
        for number, value in ([(21, 1)] if hdr else []) + [(1, 1), (2, absolute)]:
            request = struct.pack("<Ii", 0x009A0900 + number, value)
            ioctl(camera, 0xC008561C, request)
            if ioctl(camera, 0xC008561B, request) != request:
                raise OSError("UVC control readback failed")


def capture(camera: Any, cv: Any) -> tuple[int, Rgb]:
    ok, bgr = camera.read()
    stamp = monotonic_ns() // 1000
    if not ok or bgr is None or bgr.dtype != np.uint8 or bgr.ndim != 3 or bgr.shape[2] != 3:
        if isinstance(bgr, np.ndarray):
            bgr.fill(0)
        raise OSError("invalid UVC frame")
    # Same centered letterbox as the reviewed road notebook. Calibrate in this space.
    try:
        height, width = bgr.shape[:2]
        scale = SIDE / max(height, width)
        w, h = max(1, round(width * scale)), max(1, round(height * scale))
        x, y = (SIDE - w) // 2, (SIDE - h) // 2
        rgb = np.full((SIDE, SIDE, 3), 114, dtype=np.uint8)
        rgb[y : y + h, x : x + w] = cv.resize(bgr, (w, h))[:, :, ::-1]
        return stamp, rgb
    finally:
        bgr.fill(0)


@contextmanager
def uvc(path: str, mode: str, hdr: bool = True) -> Iterator[Callable[[], tuple[int, Rgb]]]:
    cv = linux_driver("cv2")
    camera = cv.VideoCapture(path, cv.CAP_V4L2)
    try:
        if not camera.isOpened():
            raise OSError("UVC device unavailable")
        exposure(path, mode, hdr)
        yield lambda: capture(camera, cv)
    finally:
        camera.release()
