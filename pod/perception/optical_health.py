"""Camera-native SIL thresholds. Calibrate on independently labeled sequences."""
from dataclasses import dataclass, field

import numpy as np

from pod.vision_entropy import Gray


@dataclass(frozen=True)
class Health:
    entropy: float
    exposure: float
    saturation: float
    edge_density: float
    laplacian_variance: float
    temporal_delta: float
    reasons: tuple[str, ...]
    degraded: bool


@dataclass
class OpticalMonitor:
    previous: Gray | None = field(default=None, init=False)
    repeats: int = 0
    recovery: int = 0
    degraded: bool = False

    def update(
        self, frame: Gray, *, native: bool = True, reference_entropy: float | None = None
    ) -> Health:
        if not native or frame.dtype != np.uint8 or frame.ndim != 2 or min(frame.shape) < 8:
            self.degraded, self.recovery = True, 0
            raise ValueError("native grayscale required")
        pixels = frame.astype(np.float64)
        counts = np.bincount(frame.ravel(), minlength=256)
        p = counts[counts > 0] / frame.size
        entropy = float(-np.sum(p * np.log2(p)))
        exposure = float(pixels.mean())
        saturation = float(np.mean(pixels >= 250))
        center = pixels[1:-1, 1:-1]
        lap = (pixels[:-2, 1:-1] + pixels[2:, 1:-1] + pixels[1:-1, :-2]
               + pixels[1:-1, 2:] - 4 * center)
        blur = float(lap.var())
        gradient = np.maximum(abs(pixels[1:, 1:] - pixels[:-1, 1:]),
                              abs(pixels[1:, 1:] - pixels[1:, :-1]))
        edges = float(np.mean(gradient >= 4))
        same_shape = self.previous is not None and self.previous.shape == frame.shape
        delta = (float(np.mean(abs(pixels - self.previous)))
                 if self.previous is not None and same_shape else 0.0)
        self.repeats = self.repeats + 1 if same_shape and delta == 0 else 0
        self.previous = frame.copy()
        faults: list[str] = []
        # Compare only with a calibrated, scene-matched 8-bit reference.
        # The radar wet flag remains independent of optical evidence.
        if reference_entropy is not None:
            if not 0 < reference_entropy <= 8:
                faults.append("entropy_reference_invalid")
            elif entropy < 0.6 * reference_entropy:
                faults.append("optical_entropy")
        if saturation >= 0.30 or exposure >= 244:
            faults.append("glare")
        if exposure < 1 or (entropy < 1.2 and edges < 0.02):
            faults.append("obscured")
        if blur < 3 and edges < 0.01:
            faults.append("blur")
        flat = sum(float(tile.std()) < 0.8 for row in np.array_split(pixels, 4)
                   for tile in np.array_split(row, 4, axis=1))
        if flat >= 8:
            faults.append("obstruction")
        if self.repeats >= 2:
            faults.append("frozen")
        self.recovery = 0 if faults else self.recovery + 1
        self.degraded = bool(faults) or (self.degraded and self.recovery < 3)
        return Health(entropy, exposure, saturation, edges, blur, delta,
                      tuple(faults), self.degraded)
