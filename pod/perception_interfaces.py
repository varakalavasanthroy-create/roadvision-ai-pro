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
