"""Consent-gated redaction. Only redacted pixels cross the logger interface."""
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from secrets import token_hex
from threading import RLock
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
    confident: bool = False


class RegionDetector(Protocol):
    def __call__(self, frame: Image) -> RedactionResult: ...


@dataclass
class LoggingConsent:
    active: bool
    purpose: str
    expires_at_us: int
    consent_token: str = field(default_factory=lambda: token_hex(32), repr=False)
    _lock: RLock = field(default_factory=RLock, init=False, repr=False)

    def revoke(self) -> None:
        with self._lock:
            self.active = False

    def permits(self, now_us: int) -> bool:
        return self.active is True and bool(self.consent_token) and self.purpose == "shadow-mode" and 0 <= now_us < self.expires_at_us


def redact_for_logging(frame: Image, consent: LoggingConsent, now_us: int,
                       detect: RegionDetector) -> Image | None:
    # In-memory preview only. The logger below owns the sole persistence path.
    if not consent.permits(now_us):
        return None
    if frame.dtype != np.uint8 or frame.ndim != 3 or frame.shape[2] != 3 or not frame.size:
        raise ValueError("expected a nonempty RGB road frame")
    try:
        detected = detect(frame)
    except Exception:
        return None
    if detected.frame_reviewable is not True:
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


class Detector(RegionDetector, Protocol):
    def healthy(self) -> bool: ...


@dataclass
class RoadLogger:
    """Bind a private store to one trusted grant. No raw frame or metadata write API."""

    directory: Path
    grant: LoggingConsent
    face_detector: Detector
    plate_detector: Detector
    clock: Callable[[], int]
    retention_us: int
    _expires: dict[Path, int] = field(default_factory=dict, init=False)

    def _authorized(self, token: str | None, purpose: str, now: int) -> bool:
        return (isinstance(token, str) and token == self.grant.consent_token
                and purpose == self.grant.purpose and self.grant.permits(now)
                and self.retention_us > 0)

    def _healthy(self) -> bool:
        return self.face_detector.healthy() is True and self.plate_detector.healthy() is True

    def _detect(self, frame: Image) -> RedactionResult:
        regions: list[Region] = []
        for kind, detector in (("face", self.face_detector), ("plate", self.plate_detector)):
            result = detector(frame.copy())
            if (result.frame_reviewable is not True or result.confident is not True
                    or not isinstance(result.regions, tuple)
                    or any(box.kind != kind for box in result.regions)):
                raise ValueError("untrusted detector result")
            regions.extend(result.regions)
        return RedactionResult(tuple(regions), True, True)

    def collect(self, capture: Callable[[], Image], *, consent_token: str | None,
                processing_purpose: str, **extra: object) -> bool:
        # No raw cabin audio, biometric fields or arbitrary metadata, even if empty.
        try:
            start = self.clock()
            if (extra or not self._authorized(consent_token, processing_purpose, start)
                    or not self._healthy()):
                return False
            raw = capture()
            redacted = redact_for_logging(raw, self.grant, start, self._detect)
            if redacted is None or np.shares_memory(redacted, raw):
                return False
            height, width = redacted.shape[:2]
            data = f"P6\n{width} {height}\n255\n".encode("ascii") + redacted.tobytes()
            with self.grant._lock:
                if not self._healthy():
                    return False
                now = self.clock()
                if (now < start or now >= start + self.retention_us
                        or not self._authorized(consent_token, processing_purpose, now)):
                    return False
                path = self.directory / f"{token_hex(16)}.ppm"
                with path.open("xb") as stream:
                    self._expires[path] = min(self.grant.expires_at_us, start + self.retention_us)
                    if stream.write(data) != len(data):
                        raise OSError("short redacted write")
                return True
        except Exception:
            # Fail closed on unavailable clock, detector, masking or storage.
            return False

    def purge(self) -> None:
        with self.grant._lock:
            now = self.clock()
            for path, limit in tuple(self._expires.items()):
                if not self.grant.permits(now) or now >= limit:
                    path.unlink(missing_ok=True)
                    del self._expires[path]

    def withdraw(self) -> None:
        self.grant.revoke()
        self.purge()
