"""Self-rendered detector fixtures from CARLA telemetry. No camera imagery or imported art."""

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from datasets.commercial.provenance import Approval, validate_manifest
from datasets.pipelines.split_validator import validate_splits
from scripts.check_license_firewall import guard_training_source

ROOT = Path(__file__).resolve().parents[2]
TRACE = ROOT / "simulation/virtual_loop/outputs/run9_final/carla_live_trace.jsonl"
REVIEW = ROOT / "docs/DATA_PROVENANCE_MANIFEST.json"
CLASSES = ("vehicle", "2w_3w", "pedestrian", "animal_cattle_dog", "pothole", "speed_breaker")
SPLITS = ("train", "calibration", "evaluation")
CASES = ("monsoon", "fog30", "night_glare")
Image = npt.NDArray[np.uint8]
Row = dict[str, Any]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encode(obj: object) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def render(group: int, index: int, label: int, gap: float) -> tuple[Image, list[float]]:
    """Project six simple hazard silhouettes onto independently drawn road layouts."""
    if not 5 < gap < 150 or label not in range(len(CLASSES)):
        raise ValueError("invalid synthetic input")
    rng = np.random.default_rng(1500 * group + index)
    y, x = np.indices((256, 256), dtype=float)
    h = (110, 96, 103)[group]
    centre = 128 + (group - 1) * 0.001 * (y - h) ** 2
    half = (y - h) * 1.4
    image = np.empty((256, 256, 3), dtype=np.uint8)
    image[:] = rng.integers(135, 220, size=3)
    image[y > h] = (60, 95, 50)
    image[abs(x - centre) < half] = rng.integers(54, 95)
    image[(abs(abs(x - centre) - half * 0.92) < 1.5) & (y > h)] = 180
    image[(abs(x - centre) < 1.2) & (y > h) & (y % 22 < 11)] = 210
    scale = 640 / gap
    u = (x - 119 - rng.integers(-28, 28)) / scale
    v = (y - h - scale * 1.5) / scale

    def oval(a: float, b: float, w: float, height: float) -> npt.NDArray[np.bool_]:
        return np.asarray(((u - a) / w) ** 2 + ((v - b) / height) ** 2 <= 1, dtype=bool)

    def rect(a: float, b: float, w: float, height: float) -> npt.NDArray[np.bool_]:
        return np.asarray((abs(u - a) < w) & (abs(v - b) < height), dtype=bool)

    if label == 0:
        mask = (
            rect(0, -0.65, 0.84, 0.56)
            | rect(0, -1.2, 0.57, 0.3)
            | rect(-0.62, -0.08, 0.13, 0.13)
            | rect(0.62, -0.08, 0.13, 0.13)
        )
    elif label == 1:
        mask = (
            oval(0, -0.25, 0.16, 0.32)
            | rect(0, -0.74, 0.25, 0.36)
            | rect(0, -0.92, 0.46, 0.06)
            | oval(0, -1.29, 0.21, 0.22)
        )
    elif label == 2:
        mask = (
            oval(0, -1.5, 0.155, 0.18)
            | rect(0, -1, 0.21, 0.35)
            | rect(-0.14, -0.35, 0.08, 0.36)
            | rect(0.14, -0.35, 0.08, 0.36)
        )
    elif label == 3:
        mask = (
            oval(0, -0.85, 0.82, 0.36)
            | oval(0.78, -1.24, 0.22, 0.26)
            | rect(-0.55, -0.38, 0.08, 0.4)
            | rect(0.55, -0.38, 0.08, 0.4)
        )
    elif label == 4:
        mask = oval(0, 0, 0.62, 0.16) | oval(0.33, -0.06, 0.43, 0.14)
    else:
        mask = rect(0, 0, 1.73, 0.12)
    image[mask] = (
        (24, 22, 20)
        if label == 4
        else (132, 130, 126)
        if label == 5
        else rng.integers(20, 205, size=3)
    )
    if label == 0:
        image[mask & (abs(u) > 0.52) & (abs(v + 0.67) < 0.1)] = (250, 35, 20)
    yy, xx = np.nonzero(mask)
    return image, [
        int(xx.min()) / 256,
        int(yy.min()) / 256,
        (int(xx.max()) + 1) / 256,
        (int(yy.max()) + 1) / 256,
    ]


def weather(image: Image, effect: str, seed: int, gap: float) -> Image:
    """Image-space stressors only. No claim of calibrated optical performance."""
    rng = np.random.default_rng(seed)
    p = image.astype(float)
    if effect == "fog":
        p = 194 + (p - 194) * np.exp(-2.996 * gap / 60)
    elif effect == "night":
        p = p * 0.29 + rng.normal(0, 5, p.shape)
    elif effect == "glare":
        y, x = np.indices(p.shape[:2])
        bloom = np.asarray(np.exp(-((x - 180) ** 2 + (y - 126) ** 2) / 930), dtype=float)
        p = p * 0.43 + 350 * np.expand_dims(bloom, axis=2)
    elif effect == "rain":
        a = rng.random(p.shape[:2]) < 0.006
        p = (
            p * 0.74
            + np.sum([22.0 * np.roll(a, (k, k // 3), axis=(0, 1)) for k in range(10)], axis=0)[
                :, :, None
            ]
        )
    elif effect == "blur":
        p = np.mean([np.roll(p, k, axis=1) for k in range(-2, 3)], axis=0)
    elif effect != "clear":
        raise ValueError("unknown augmentation")
    return np.asarray(np.clip(p, 0, 255), dtype=np.uint8)


def generate() -> tuple[list[Row], list[Image]]:
    trace = [json.loads(s) for s in TRACE.read_text().splitlines()]
    rows, images = [], []
    for group, case in enumerate(CASES):
        moving = [r for r in trace if r["case"] == case and r["speed"] > 0]
        count = 24 if group == 0 else 6
        for i, r in enumerate(moving[-count:]):
            label = i % 6
            image, box = render(group, i, label, r["gap"])
            rows.append(
                dict(
                    split=SPLITS[group],
                    route_id=f"drawn-road-{group}",
                    vehicle_id=f"virtual-camera-{group}",
                    capture_session_id=case,
                    frame=r["frame"],
                    gap_m=r["gap"],
                    class_id=label,
                    xyxy=box,
                    pixel_sha256=digest(image.tobytes()),
                )
            )
            images.append(image)
    return rows, images


def review(rows: list[Row], images: list[Image], record: Row) -> dict[str, str]:
    """Recompute rendered pixels, annotations, split identity and reviewed trace binding."""
    guard_training_source(record["dataset"])
    if record["dataset"] != "CARLA-synthetic" or record["scope"] != "SMOKE_ONLY":
        raise ValueError("only reviewed synthetic smoke data")
    grouped = {s: [r for r in rows if r["split"] == s] for s in SPLITS}
    validate_splits(grouped)
    if len(set(r["pixel_sha256"] for r in rows)) != len(rows):
        raise ValueError("duplicate pixels")
    for row, image in zip(rows, images, strict=True):
        if digest(image.tobytes()) != row["pixel_sha256"]:
            raise ValueError("changed pixels")
    artifact = encode(rows)
    parent = {
        "dataset": record["dataset"],
        "release": "run9-telemetry",
        "sha256": digest(TRACE.read_bytes().replace(b"\r\n", b"\n")),
        "edge_redacted": False,
    }
    approval = Approval(
        record["dataset"],
        "run9-telemetry",
        record["trace_sha256"],
        "run10b",
        False,
        record["original_pixels_reviewed"],
    )
    validate_manifest(
        {"dataset_lineage": parent, "training_lineage": "run10b", "sha256": digest(artifact)},
        artifact,
        {record["dataset_sha256"]: approval},
    )
    return {s: digest(encode(grouped[s])) for s in SPLITS}
