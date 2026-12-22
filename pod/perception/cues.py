from dataclasses import dataclass
from typing import ClassVar, Literal

from pod.perception.yolox_baseline import Runner, checked_run
from pod.perception_interfaces import Tensor


def lane_points(runner: Runner, image: Tensor, marking: str) -> Tensor | None:
    if marking != "clear":
        return None
    points, = checked_run(runner, "UFLD", image)
    if points.ndim != 2 or points.shape[1] != 2 or points.min() < 0 or points.max() > 1:
        raise ValueError("invalid normalized lane samples")
    return points


@dataclass(frozen=True)
class RelativeDepth:
    rank_map: Tensor
    relative_cue_only: ClassVar[Literal[True]] = True


def relative_depth(runner: Runner, image: Tensor) -> RelativeDepth:
    ranks, = checked_run(runner, "Depth-Anything-V2-Small", image)
    if ranks.ndim != 2:
        raise ValueError("expected a relative rank plane")
    return RelativeDepth(ranks)


def require_dms_signal(source: str, signal: str) -> None:
    if (source, signal) != ("brow_imu", "head_motion_research"):
        raise ValueError("unobservable driver signal")
