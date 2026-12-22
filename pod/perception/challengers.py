"""DETR reviewed export ABI: normalized N x 4 cxcywh and N x 8 class probabilities."""
from dataclasses import dataclass

from pod.perception.yolox_baseline import Detector
from pod.perception_interfaces import Tensor


class DETR(Detector):
    def decode(self, outputs: tuple[Tensor, ...]) -> tuple[Tensor, Tensor]:
        boxes, scores = outputs
        return boxes, scores


@dataclass(frozen=True)
class RTDETR(DETR):
    def __post_init__(self) -> None:
        if self.runner.model.checkpoint != "PekingU/rtdetr_v2_r18vd":
            raise ValueError("unapproved checkpoint")

    @property
    def family(self) -> str:
        return "RT-DETR"


@dataclass(frozen=True)
class RFDETR(DETR):
    size: str

    def __post_init__(self) -> None:
        if self.size not in {"nano", "small", "medium", "large"}:
            raise ValueError("unapproved challenger size")

    @property
    def family(self) -> str:
        return f"RF-DETR-{self.size}"
