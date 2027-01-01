"""Offline weather stress metrics and cue policy. No runtime image enhancement."""

import hashlib
import json
from collections.abc import Callable, Iterator
from math import isfinite
from pathlib import Path
from types import MappingProxyType

import numpy as np
from numpy.typing import NDArray

from ml.training.surface_v4 import CODES, RGB
from ml.training.surface_v4 import sun_glare as sun_glare
from pod.perception.cues import RelativeDepth, relative_depth
from pod.perception.yolox_baseline import Runner
from pod.perception_interfaces import Tensor

Mask = NDArray[np.bool_]

# SHA-256 pins for independently cleared EVAL_ONLY *metadata* only. None reviewed.
_EVAL_DIGESTS: MappingProxyType[str, str] = MappingProxyType({})


def load_evaluation(source_id: str, path: Path) -> Iterator[tuple[str, float, float, bool]]:
    """Accept only pinned, anonymized per-frame glare/jitter benchmark results."""
    expected = _EVAL_DIGESTS.get(source_id)
    if not expected:
        raise PermissionError("independent evaluation rights and digest missing")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("evaluation manifest changed")
    for line in raw.splitlines():
        row = json.loads(line)
        if not isinstance(row, dict) or set(row) != {
            "split",
            "glare_fraction",
            "jitter_px",
            "matched",
        }:
            raise ValueError("only anonymous stress metrics allowed")
        glare, jitter, matched = row["glare_fraction"], row["jitter_px"], row["matched"]
        if (
            row["split"] != "EVAL_ONLY"
            or type(matched) is not bool
            or not 0 <= glare <= 1
            or not isfinite(jitter)
            or jitter < 0
        ):
            raise ValueError("invalid stress result")
        yield source_id, glare, jitter, matched


def surface_warning(code: str, speed_kmh: float, *, heavy_rain: bool, fcw: bool) -> str | None:
    """An auxiliary road-surface alert must yield to FCW and the speed/rain veto."""
    if code not in CODES or not isfinite(speed_kmh) or not 0 <= speed_kmh <= 45:
        return None
    return "LOW_PRIORITY" if heavy_rain is False and fcw is False else None


def relative_depth_cue(array: Tensor, *, blocked: bool) -> RelativeDepth | None:
    """Ordinal near/far cue only. A blocked radar cannot be restored by monocular depth."""
    if not blocked or array.ndim != 2 or not array.size or not np.isfinite(array).all():
        return None
    levels, inverse = np.unique(array, return_inverse=True)
    if levels.size < 2:
        return None
    ranks = inverse.reshape(array.shape) / (levels.size - 1)
    return RelativeDepth(ranks.astype(np.float32))


def offline_pseudo_depth(runner: Runner, frame: Tensor, *, blocked: bool) -> RelativeDepth | None:
    """Use only the existing reviewed Small-model adapter. Never supply metric FCW range."""
    if not blocked:
        return None
    return relative_depth_cue(relative_depth(runner, frame).rank_map, blocked=True)


def uncertainty_recall(truth: Mask, predicted: Mask, uncertain: Mask) -> dict[str, float | None]:
    """Stratify positive-pixel recall. Ambiguous positives remain in the denominator."""
    if (
        truth.ndim != 2
        or not truth.size
        or any(m.dtype != np.bool_ or m.shape != truth.shape for m in (truth, predicted, uncertain))
    ):
        raise ValueError("expected aligned boolean planes")
    groups = {"all": truth, "clear": truth & ~uncertain, "uncertain": truth & uncertain}
    return {
        name: float(predicted[mask].mean()) if mask.any() else None for name, mask in groups.items()
    }


def glare_stress(rgb: RGB, detected: Callable[[RGB], bool], *, seed: int) -> dict[str, bool]:
    """Paired target-retention test, keeping scene content constant across glare and jitter."""
    glare = sun_glare(rgb, seed=seed)
    jittered = np.pad(glare, ((0, 0), (2, 0), (0, 0)), mode="edge")[:, : rgb.shape[1]]
    return {
        "reference": detected(rgb),
        "glare": detected(glare),
        "glare_jitter": detected(jittered),
    }


def recycle_rain_pairs(
    rainy: RGB,
    candidates: list[RGB],
    quality: Callable[[RGB], float],
    consistent: Callable[[RGB, RGB], bool],
) -> tuple[RGB, RGB] | None:
    """Offline unpaired pseudo-target selection inspired by Chen et al. (CVPR 2026).

    The caller supplies reviewed restoration candidates, a frozen IQA scorer and
    an independent semantic check. Recycle only strict improvements above the
    batch median. This does not implement or install the authors' VLM weights.
    """
    if rainy.dtype != np.uint8 or rainy.ndim != 3 or rainy.shape[2] != 3 or not rainy.size:
        raise ValueError("expected RGB8 input")
    scores = []
    valid = []
    for candidate in candidates:
        if candidate.shape != rainy.shape or candidate.dtype != rainy.dtype:
            raise ValueError("misaligned pseudo-target")
        if consistent(rainy, candidate):
            score = quality(candidate)
            if isfinite(score):
                valid.append(candidate)
                scores.append(score)
    baseline = quality(rainy)
    if not scores or not isfinite(baseline):
        return None
    best = int(np.argmax(scores))
    if scores[best] <= baseline or scores[best] < np.median(scores):
        return None
    return rainy.copy(), valid[best].copy()
