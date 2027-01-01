"""Quality monitor operating on original, non-generative sensor images."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from sim.physics.atmosphere import nonnegative

Gray = NDArray[np.uint8]


def fuse_features(
    vision: NDArray[np.float32],
    radar: NDArray[np.float32],
    *,
    camera_health: float,
    radar_health: float,
) -> tuple[NDArray[np.float32], NDArray[np.float32]]:
    """Fuse registered, calibrated camera/radar class logits by spatial confidence.

    Inspired by Bijelic et al. (CVPR 2020). This analytical uncertainty gate uses
    normalized class entropy, not the paper's trained fusion layers. A blind
    modality gets no vote. Zero total weight means abstain, never clear the road.
    Independent radar locks and the safety supervisor remain authoritative.
    """
    if (
        vision.shape != radar.shape
        or vision.ndim != 3
        or vision.size == 0
        or vision.shape[-1] < 2
        or not 0 <= camera_health <= 1
        or not 0 <= radar_health <= 1
    ):
        raise ValueError("expected aligned HWC logits and bounded health")
    if not np.isfinite(vision).all() or not np.isfinite(radar).all():
        raise ValueError("non-finite sensor logits")
    logits = np.stack([vision, radar], axis=2).astype(np.float64)
    exp = np.exp(logits - logits.max(axis=-1, keepdims=True))
    probabilities = exp / exp.sum(axis=-1, keepdims=True)
    entropy = -np.sum(probabilities * np.log(np.maximum(probabilities, 1e-300)), axis=-1)
    confidence = np.clip(1 - entropy / np.log(vision.shape[-1]), 0, 1)
    scores = confidence * [camera_health, radar_health]
    total = scores.sum(axis=-1, keepdims=True)
    weights = np.divide(scores, total, out=np.zeros_like(scores), where=total > 1e-8)
    fused = np.sum(logits * weights[..., None], axis=2)
    return fused.astype(np.float32), weights.astype(np.float32)


def optical_score(gray: Gray) -> float:
    if gray.ndim != 2 or min(gray.shape) < 3 or gray.dtype != np.uint8:
        raise ValueError("expected a camera-native uint8 grayscale frame")
    counts = np.bincount(gray.ravel(), minlength=256)
    probability = counts[counts > 0] / gray.size
    entropy = float(-np.sum(probability * np.log2(probability))) / 8
    pixels = gray.astype(np.float64) / 255.0
    low, high = np.percentile(pixels, [5, 95])
    edges = (
        np.mean(np.abs(np.diff(pixels, axis=0))) + np.mean(np.abs(np.diff(pixels, axis=1)))
    ) / 2
    return float(entropy * np.sqrt((high - low) * edges))


@dataclass
class VisionMonitor:
    reference_score: float
    degraded: bool = False
    clear_frames: int = 0

    def __post_init__(self) -> None:
        nonnegative(self.reference_score)
        if not self.reference_score:
            raise ValueError("trusted baseline must be positive")

    def update(self, gray: Gray, *, provenance: str = "camera_native") -> tuple[float, bool]:
        if provenance != "camera_native":
            raise ValueError("only native camera frames may inform vision health")
        drop = 1 - optical_score(gray) / self.reference_score
        if drop > 0.40:
            self.degraded = True
        self.clear_frames = self.clear_frames + 1 if drop < 0.30 else 0
        if self.clear_frames >= 3:
            self.degraded = False
        return drop, self.degraded


def measurement_weights(
    rgb: Gray,
    radar: Gray,
    lwir: Gray | None = None,
    *,
    radar_blocked: bool = False,
    optical_blocked: bool = False,
) -> dict[str, float]:
    """Local Shannon information in native quantized maps, not prediction confidence.

    Radar is a fixed-scale range/Doppler intensity map. Missing and vetoed modalities
    cannot receive weight. Never infer range from the resulting advisory mixture.
    """
    weights: dict[str, float] = {}
    for name, plane, veto in (
        ("rgb", rgb, optical_blocked),
        ("radar", radar, radar_blocked),
        ("lwir", lwir, False),
    ):
        if plane is None or veto:
            weights[name] = 0.0
            continue
        if name == "rgb" and plane.ndim == 3 and plane.shape[-1] == 3 and plane.dtype == np.uint8:
            # Preserve a fixed intensity scale. Never normalize each frame by its own peak.
            plane = np.rint(plane.mean(axis=2)).astype(np.uint8)
        if plane.ndim != 2 or plane.dtype != np.uint8 or min(plane.shape) < 2:
            raise ValueError("expected quantized native intensity map")
        entropy = 0.0
        for row in range(0, plane.shape[0], 32):
            for col in range(0, plane.shape[1], 32):
                tile = plane[row : row + 32, col : col + 32]
                counts = np.bincount(tile.ravel(), minlength=256)
                p = counts[counts > 0] / tile.size
                entropy -= float(np.dot(p, np.log2(p))) * tile.size
        weights[name] = entropy / plane.size
    total = sum(weights.values())
    return {name: v / total if total else 0.0 for name, v in weights.items()}
