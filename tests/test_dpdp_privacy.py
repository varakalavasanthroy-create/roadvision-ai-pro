"""SIL / MOCKED VERIFICATION. Synthetic markers never establish real detector recall."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest

from pod.dpdp_anonymizer import Image, LoggingConsent, RedactionResult, Region, RoadLogger


@dataclass
class MockDetector:
    kind: str
    mode: str = "ok"
    checks: int = 0

    def healthy(self) -> bool:
        self.checks += 1
        return self.mode != "offline" and not (self.mode == "late" and self.checks > 1)

    def __call__(self, frame: Image) -> RedactionResult:
        if self.mode == "exception":
            raise RuntimeError
        box = (2, 2, 6, 6) if self.kind == "face" else (18, 18, 22, 22)
        if self.mode == "invalid":
            box = (-1, 0, 2, 4)
        return RedactionResult((Region(self.kind, box),), self.mode != "unreviewable",
                               self.mode != "uncertain")


def road() -> Image:
    return np.full((24, 24, 3), 127, dtype=np.uint8)


@pytest.mark.parametrize("fault", [
    "missing", "wrong", "revoked", "withdraw_during", "purpose", "expired", "late_expiry",
    "face_offline", "plate_offline", "face_exception", "plate_exception", "face_late",
    "plate_late", "face_uncertain", "plate_uncertain", "face_invalid", "plate_invalid",
    "face_unreviewable", "plate_unreviewable", "raw_cabin_audio", "biometric_template",
    "bad_frame", "mask_failure", "clock_step",
])
def test_zero_disk_attempts(tmp_path: Path, fault: str, monkeypatch: pytest.MonkeyPatch) -> None:
    grant = LoggingConsent(True, "shadow-mode", 100)
    token: str | None = grant.consent_token
    purpose = "shadow-mode"
    now = [50]
    extras: dict[str, object] = {}
    if fault == "missing":
        token = None
    if fault == "wrong":
        token = "untrusted"
    if fault == "purpose":
        purpose = "other"
    if fault == "revoked":
        grant.revoke()
    if fault == "expired":
        now[0] = 100
    if fault in ("raw_cabin_audio", "biometric_template"):
        extras[fault] = b"forbidden"
    if fault == "mask_failure":
        monkeypatch.setattr("pod.dpdp_anonymizer.redact_for_logging", lambda *args: None)

    def capture() -> Image:
        if fault == "withdraw_during":
            grant.revoke()
        if fault == "late_expiry":
            now[0] = 100
        if fault == "clock_step":
            now[0] = 49
        return road()[:, :, :1] if fault == "bad_frame" else road()

    def detector(kind: str) -> MockDetector:
        return MockDetector(kind, fault.removeprefix(kind + "_") if fault.startswith(kind) else "ok")

    logger = RoadLogger(tmp_path, grant, detector("face"), detector("plate"), lambda: now[0], 200)
    attempts: list[str] = []

    def deny_open(*args: object, **kwargs: object) -> None:
        attempts.append("open")
        raise AssertionError

    monkeypatch.setattr(Path, "open", deny_open)
    assert not logger.collect(capture, consent_token=token, processing_purpose=purpose, **extras)
    assert not attempts and not list(tmp_path.iterdir())


def test_only_masked_pixels_persist_until_expiry_or_withdrawal(tmp_path: Path) -> None:
    grant = LoggingConsent(True, "shadow-mode", 1000)
    now = [5]
    logger = RoadLogger(tmp_path, grant, MockDetector("face"), MockDetector("plate"),
                        lambda: now[0], 50)
    for withdrawal in (False, True):
        assert logger.collect(road, consent_token=grant.consent_token, processing_purpose=grant.purpose)
        path, = tmp_path.iterdir()
        pixels = np.frombuffer(path.read_bytes().split(b"\n", 3)[3], np.uint8).reshape(24, 24, 3)
        assert not pixels[2:6, 2:6].any() and not pixels[18:22, 18:22].any()
        assert pixels[12, 12].all()
        if withdrawal:
            logger.withdraw()
        else:
            now[0] += 50
            logger.purge()
        assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("kind", ["face", "plate"])
def test_recall_audit(kind: str) -> None:
    # Separate ground-truth mask and mock color detector. One-sided exact 95% lower
    # bound for zero misses. A single miss fails this prespecified fixture audit.
    rng = np.random.default_rng(45)
    hits = total = 0
    channel = 0 if kind == "face" else 1
    for condition in ("blur", "occlusion", "glare", "darkness", "partial"):
        for _ in range(640):
            scene = np.zeros((20, 24, 3), dtype=np.uint8)
            x, y = rng.integers(1, 10, size=2)
            width, height = (6, 8) if kind == "face" else (10, 4)
            scene[y:y+height, x:x+width, channel] = 240
            if condition == "blur":
                scene = scene // 2 + np.roll(scene, 1, axis=1) // 2
            elif condition == "occlusion":
                scene[y+1:y+3] = 0
            elif condition == "glare":
                scene[:, x:x+2] = 255
            elif condition == "darkness":
                scene //= 8
            else:
                scene[:, x+width//2:] = 0
            yy, xx = np.where((scene[:, :, channel] > 20) & (scene[:, :, 2] == 0))
            total += 1
            if len(xx) and x <= xx.mean() < x+width and y <= yy.mean() < y+height:
                hits += 1
    assert hits == total
    lower = 0.05 ** (1 / total)
    print(f"SIL / MOCKED VERIFICATION {kind} {hits}/{total} recall={hits/total:.6f} "
          f"one-sided 95% lower={lower:.6f}")
    assert lower >= 0.999
