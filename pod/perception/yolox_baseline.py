"""ICD-05 IN-1 post-export adapters. Inputs and boxes use the same image plane."""
from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite

import numpy as np

from datasets.pipelines.ontology import CLASSES
from pod.perception.optical_health import Health
from pod.perception_interfaces import HailoRunner, OnnxRunner, Tensor

Runner = HailoRunner | OnnxRunner


@dataclass(frozen=True)
class Detection:
    label: str
    xyxy: tuple[float, float, float, float]
    confidence: float
    observation_us: int
    age_us: int
    health: Health
    ontology: str = "IN-1"


def checked_run(runner: Runner, family: str, image: Tensor) -> tuple[Tensor, ...]:
    if not isinstance(runner, (HailoRunner, OnnxRunner)) or runner.model.family != family:
        raise ValueError("runtime or reviewed model mismatch")
    outputs = runner.run(image)
    if not outputs or any(not a.size or not np.isfinite(a).all() for a in outputs):
        raise ValueError("invalid export outputs")
    return outputs


@dataclass(frozen=True)
class Detector:
    runner: Runner
    calibrate: Callable[[str, float], float]

    @property
    def family(self) -> str:
        raise NotImplementedError

    def decode(self, outputs: tuple[Tensor, ...]) -> tuple[Tensor, Tensor]:
        return self.decode_export(outputs)

    @staticmethod
    def decode_export(outputs: tuple[Tensor, ...]) -> tuple[Tensor, Tensor]:
        # Decoded export ABI: N x (normalized cx, cy, w, h, objectness, class probabilities).
        rows, = outputs
        if (rows.ndim != 2 or rows.shape[1] != 5 + len(CLASSES)
                or np.any((rows[:, 4:] < 0) | (rows[:, 4:] > 1))):
            raise ValueError("invalid baseline export")
        return rows[:, :4], rows[:, 4:5] * rows[:, 5:]

    def predict(self, image: Tensor, observed_us: int, now_us: int,
                health: Health) -> tuple[Detection, ...]:
        age = now_us - observed_us
        if observed_us < 0 or not 0 <= age <= 150_000 or health.degraded or health.reasons:
            return ()
        boxes, scores = self.decode(checked_run(self.runner, self.family, image))
        if (boxes.ndim != 2 or boxes.shape[1] != 4 or scores.shape != (len(boxes), len(CLASSES))
                or np.any((scores < 0) | (scores > 1))):
            raise ValueError("invalid class probability or box dimensions")
        result = []
        for box, row in zip(boxes, scores, strict=True):
            idx = int(row.argmax())
            label = CLASSES[idx]
            confidence = self.calibrate(label, float(row[idx]))
            x, y, w, h = map(float, box)
            rect = (x - w/2, y - h/2, x + w/2, y + h/2)
            if not (isfinite(confidence) and 0 <= confidence <= 1 and min(w, h) > 0
                    and min(rect) >= 0 and max(rect) <= 1):
                raise ValueError("invalid calibration or image extent")
            result.append(Detection(label, rect, confidence, observed_us, age, health))
        return tuple(result)


class YOLOX(Detector):
    @property
    def family(self) -> str:
        return "YOLOX"
