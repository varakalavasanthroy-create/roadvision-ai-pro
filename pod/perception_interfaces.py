"""Inference runners for reviewed model artifacts and explicit tensor contracts."""
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Protocol, cast

import numpy as np
from numpy.typing import NDArray

Tensor = NDArray[np.float32]
APPROVED_MODELS = frozenset({
    "RT-DETR", "YOLOX", "UFLD", "Depth-Anything-V2-Small",
    *(f"RF-DETR-{size}" for size in ("nano", "small", "medium", "large")),
})


class Runtime(Protocol):
    def run(self, image: Tensor) -> tuple[Tensor, ...]: ...


@dataclass(frozen=True)
class ReviewedModel:
    family: str
    artifact: Path
    input_name: str
    input_shape: tuple[int, ...]
    rights_review: str
    checkpoint: str | None = None

    def __post_init__(self) -> None:
        if (self.family not in APPROVED_MODELS or not self.rights_review.strip()
                or not self.input_name or not self.input_shape or min(self.input_shape) <= 0
                or not self.artifact.is_file()):
            raise ValueError("model requires an existing, rights-reviewed artifact and ABI")

    def validate(self, image: Tensor) -> None:
        if (image.dtype != np.float32 or image.shape != self.input_shape
                or not np.isfinite(image).all()):
            raise ValueError("inference tensor does not match reviewed float32 model ABI")


class OnnxSession(Protocol):
    def run(self, outputs: list[str] | None, inputs: dict[str, Tensor]) -> list[Tensor]: ...


class OnnxRunner:
    def __init__(self, model: ReviewedModel, session: OnnxSession | None = None) -> None:
        self.model = model
        if model.artifact.suffix.lower() != ".onnx":
            raise ValueError("expected ONNX artifact")
        if session is None:
            ort = import_module("onnxruntime")
            session = cast(OnnxSession, ort.InferenceSession(
                str(model.artifact), providers=["CPUExecutionProvider"]
            ))
        self.session = session

    def run(self, image: Tensor) -> tuple[Tensor, ...]:
        self.model.validate(image)
        return tuple(self.session.run(None, {self.model.input_name: image}))


class HailoPipeline(Protocol):
    def infer(self, inputs: dict[str, Tensor]) -> dict[str, Tensor]: ...


class HailoRunner:
    """Consume a configured and active HailoRT InferVStreams pipeline."""
    def __init__(self, model: ReviewedModel, pipeline: HailoPipeline,
                 output_names: tuple[str, ...]) -> None:
        if model.artifact.suffix.lower() != ".hef" or not output_names or (
            len(output_names) != len(set(output_names))
        ):
            raise ValueError("expected HEF artifact and unique ordered output names")
        self.model, self.pipeline, self.output_names = model, pipeline, output_names

    def run(self, image: Tensor) -> tuple[Tensor, ...]:
        self.model.validate(image)
        outputs = self.pipeline.infer({self.model.input_name: image})
        return tuple(outputs[name] for name in self.output_names)


# Annotation semantics only. They do not change IN-1 weights, labels or data rights.
SURFACE = {
    "D40": "pothole",
    "D20": "alligator_crack",
    "alligator_crack": "alligator_crack",
    "speed_breaker": "speed_breaker",
    "pothole": "pothole",
}


@dataclass(frozen=True)
class ThermalCamera:
    width: int
    height: int
    hfov_deg: float
    rate_hz: float

    def validate(self, speed_kmh: float) -> None:
        if not 0 <= speed_kmh <= 540 or not (
            0 < self.hfov_deg < 180
            and 0 < self.rate_hz <= 60
            and self.width > 0
            and self.height > 0
        ):
            raise ValueError("invalid thermal camera")
        if speed_kmh > 40 and not (
            (self.width, self.height) == (640, 512)
            and 24 <= self.hfov_deg <= 32
            and self.rate_hz >= 30
        ):
            raise ValueError("outside highway thermal observation envelope")


def wet_depth_advisory(
    model: ReviewedModel, inverse_depth: float, *, blocked: bool, metric_scale_m: float | None
) -> float | None:
    """Offline estimate only. Relative depth has no metric scale or FCW authority."""
    if model.family != "Depth-Anything-V2-Small":
        raise ValueError("unsupported relative depth")
    if not blocked or metric_scale_m is None:
        return None
    if not (
        np.isfinite(metric_scale_m)
        and metric_scale_m > 0
        and np.isfinite(inverse_depth)
        and inverse_depth > 0
    ):
        raise ValueError("invalid independent scale or depth")
    estimate = metric_scale_m / inverse_depth
    if not np.isfinite(estimate) or estimate <= 0:
        raise ValueError("unrepresentable depth")
    return estimate


def uncertainty_score(
    correct: NDArray[np.bool_], uncertain: NDArray[np.bool_], abstained: NDArray[np.bool_]
) -> float:
    """Pixel agreement on synthetic fixtures. Uncertain pixels require abstention."""
    if (
        not correct.size
        or correct.ndim != 2
        or any(
            a.shape != correct.shape or a.dtype != np.bool_ for a in (correct, uncertain, abstained)
        )
    ):
        raise ValueError("aligned binary masks required")
    return float(np.mean(np.where(uncertain, abstained, correct & ~abstained)))


@dataclass(frozen=True)
class WindshieldTrial:
    glare_lux: float
    jitter_ms: float
    positives: int
    matched: int

    def recall(self) -> float:
        if (
            not np.isfinite([self.glare_lux, self.jitter_ms]).all()
            or min(self.glare_lux, self.jitter_ms) < 0
            or type(self.positives) is not int
            or type(self.matched) is not int
            or self.positives <= 0
            or not 0 <= self.matched <= self.positives
        ):
            raise ValueError("invalid glare trial")
        return self.matched / self.positives
