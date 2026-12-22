"""Consent-gated redaction. Only redacted pixels cross the logger interface."""
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

Image = NDArray[np.uint8]


@dataclass(frozen=True)
class Region:
    kind: str
    xyxy: tuple[int, int, int, int]


@dataclass(frozen=True)
class RedactionResult:
    regions: tuple[Region, ...]
    frame_reviewable: bool


class RegionDetector(Protocol):
    def __call__(self, frame: Image) -> RedactionResult: ...


@dataclass
class LoggingConsent:
    active: bool
    purpose: str
    expires_at_us: int

    def revoke(self) -> None:
        self.active = False

    def permits(self, now_us: int) -> bool:
        return self.active and self.purpose == "shadow-mode" and 0 <= now_us < self.expires_at_us


def redact_for_logging(frame: Image, consent: LoggingConsent, now_us: int,
                       detect: RegionDetector) -> Image | None:
    if not consent.permits(now_us):
        return None
    if frame.dtype != np.uint8 or frame.ndim != 3 or frame.shape[2] != 3 or not frame.size:
        raise ValueError("expected a nonempty RGB road frame")
    try:
        detected = detect(frame)
    except Exception:
        return None
    if not detected.frame_reviewable:
        return None
    output = frame.copy()
    height, width = frame.shape[:2]
    for region in detected.regions:
        left, top, right, bottom = region.xyxy
        if (region.kind not in {"face", "plate"} or not 0 <= left < right <= width
                or not 0 <= top < bottom <= height):
            return None
        padding = max(4, (max(right - left, bottom - top) + 4) // 5)
        output[max(0, top - padding):bottom + padding,
               max(0, left - padding):right + padding] = 0
    return output if consent.permits(now_us) else None
