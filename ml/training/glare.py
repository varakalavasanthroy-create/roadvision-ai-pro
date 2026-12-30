"""Run 10G. Original procedural images and six-class labels for a paired YOLOX-S experiment."""

import json
import math
from pathlib import Path

import numpy as np
import PIL
from PIL import Image as PILImage
from PIL import ImageDraw

from datasets.pipelines.split_validator import validate_splits
from ml.training.synthetic import (
    CASES,
    CLASSES,
    REVIEW,
    SPLITS,
    TRACE,
    Image,
    Row,
    digest,
    encode,
    generate,
    render,
    review,
    weather,
)

MODE = "SYNTHETIC_GLARE_ONLY"
ARMS = ("control", "glare")
CONDITIONS = ("clear", "fog", "rain", "night", "glare")
PEDESTRIAN = CLASSES.index("pedestrian")
SIDE = 256
Y, X = np.indices((SIDE, SIDE), dtype=np.float32)


def _scene(group: int, seed: int, gap: float, person: bool) -> tuple[Image, list[float]]:
    """Draw a road and an optional articulated pedestrian. Empty labels come from empty scenes."""
    rng = np.random.default_rng(seed)
    horizon = (110, 96, 103)[group]
    centre = 128 + (group - 1) * 0.001 * (Y - horizon) ** 2
    half = (Y - horizon) * 1.4
    image = np.empty((SIDE, SIDE, 3), np.uint8)
    image[:] = rng.integers(135, 220, size=3)
    image[Y > horizon] = (60, 95, 50)
    image[abs(X - centre) < half] = rng.integers(54, 95)
    image[(abs(abs(X - centre) - half * 0.92) < 1.5) & (Y > horizon)] = 180
    image[(abs(X - centre) < 1.2) & (Y > horizon) & (Y % 22 < 11)] = 210
    if not person:
        return image, []
    x = int(rng.integers(68, 189))
    h = int(np.clip(1160 / gap, 25, 90))
    y = horizon + int(rng.integers(-8, 10))
    shoulder = int(rng.uniform(0.085, 0.16) * h)
    phase = float(rng.uniform(0, 2 * math.pi))
    stride = float(rng.choice([0.02, 0.18, 0.29])) * math.cos(phase)
    lean = int(h * rng.uniform(-0.1, 0.1))
    mask = PILImage.new("L", (SIDE, SIDE))
    draw = ImageDraw.Draw(mask)
    radius = max(2, h // 11)
    draw.ellipse((x + lean - radius, y, x + lean + radius, y + 2 * radius), fill=1)
    draw.polygon(
        [
            (x + lean - shoulder, y + h // 6),
            (x + lean + shoulder, y + h // 6),
            (x + h // 11, y + h // 2),
            (x - h // 11, y + h // 2),
        ],
        fill=2,
    )
    for sign in (-1, 1):
        swing = int(sign * h * stride)
        hip = x + sign * h // 18
        lift = int(max(0, sign * math.sin(phase)) * h * abs(stride) * 0.65)
        foot = hip + swing
        draw.line(
            [
                (hip, y + h // 2),
                (hip + swing // 2 + lift, y + 3 * h // 4),
                (foot, y + h - lift),
                (foot + h // 11, y + h - lift),
            ],
            fill=3,
            width=max(2, h // 12),
        )
        arm = x + lean + sign * shoulder
        draw.line(
            [
                (arm, y + h // 5),
                (arm - swing // 2, y + 2 * h // 5),
                (arm - swing, y + 3 * h // 5 - 2 * lift),
            ],
            fill=2,
            width=max(2, h // 14),
        )
    labels = np.asarray(mask)
    for k in (1, 2, 3):
        image[labels == k] = rng.integers(15, 220, size=3)
    yy, xx = np.nonzero(labels)
    return image, [
        int(xx.min()) / SIDE,
        int(yy.min()) / SIDE,
        (int(xx.max()) + 1) / SIDE,
        (int(yy.max()) + 1) / SIDE,
    ]


def bloom(rgb: Image, seed: int) -> Image:
    """Vary light position, halo, streak and reflection without adding a target."""
    rng = np.random.default_rng(seed)
    x, y = rng.uniform(42, 214), rng.uniform(80, 136)
    radius = rng.uniform(7, 24)
    light = np.zeros_like(X)
    for shift in (0.0, float(rng.choice([0, 14, 28]))):
        dx, dy = X - x - shift, Y - y
        light += 160 * np.exp(-(dx**2 + dy**2) / (2 * radius**2))
        light += 140 * np.exp(-((dx / 53) ** 2) - (dy / 1.9) ** 2)
        light += rng.uniform(55, 155) * np.exp(
            -(((dx - 0.08 * dy) / 5) ** 2) - ((dy - 43) / 42) ** 2
        )
    return np.clip(
        rgb.astype(np.float32) * rng.uniform(0.32, 0.68) + light[:, :, None], 0, 255
    ).astype(np.uint8)


def _example(
    group: int, index: int, label: int, gap: float, condition: str
) -> tuple[Image, list[list[float]]]:
    seed = 90000 + group * 10000 + index
    if label in (-1, PEDESTRIAN):
        image, coords = _scene(group, seed, gap, label == PEDESTRIAN)
    else:
        image, coords = render(group, 100 + index, label, gap)
    image = (
        bloom(image, seed + 50000)
        if condition == "glare"
        else weather(image, condition, seed + 50000, gap)
    )
    return image, [[label, *coords]] if coords else []


def _training(rows: list[Row], arm: str, count: int) -> Row:
    """Fingerprint the exact ordered training rows, before adding machine-specific paths."""
    positives = [r for r in rows if r["targets"]]
    empty = [r for r in rows if not r["targets"]]
    expected = "clear" if arm == "control" else "glare"
    if (
        len(positives) != len(CLASSES) * count
        or len(empty) != count
        or any(r["condition"] != expected for r in empty)
    ):
        raise ValueError("unmatched training examples")
    return dict(
        unique_frames=len(rows),
        positives_sha256=digest(encode(positives)),
        empty_condition=expected,
        empty_frames=len(empty),
        sha256=digest(encode(rows)),
    )


def prepare(cache: Path, counts: list[int]) -> Row:
    """One paired training set, one common validation set, one common final test set."""
    if len(counts) != 3 or not all(type(n) is int and 5 <= n <= 180 and n % 5 == 0 for n in counts):
        raise ValueError("choose 5–180 examples per class in multiples of five")
    rows, images = generate()
    recorded = json.loads(REVIEW.read_bytes())["training"]
    review(rows, images, recorded)
    trace = [json.loads(line) for line in TRACE.read_text().splitlines()]
    cache.mkdir(mode=0o700, parents=True, exist_ok=False)
    seen: set[str] = set()
    partitions: dict[str, list[Row]] = {}
    summary: Row = {}
    for group, (split, count) in enumerate(zip(SPLITS, counts, strict=True)):
        frames = [f for f in trace if f["case"] == CASES[group] and f["speed"] > 0]
        rng = np.random.default_rng(10000 + group)
        items: list[Row] = []
        partitions[split] = items
        for j in range(count):
            # Each condition occurs equally often for every class, independent of split.
            for label in (*range(len(CLASSES)), -1):
                index = j * 7 + label + 1
                gap = float(
                    np.clip(
                        frames[int(rng.integers(len(frames)))]["gap"] * rng.uniform(0.55, 1.45),
                        14,
                        48,
                    )
                )
                conditions = ("clear", "glare") if label == -1 else (CONDITIONS[(j + label) % 5],)
                for condition in conditions:
                    rgb, targets = _example(group, index, label, gap, condition)
                    raw = rgb.tobytes()
                    sha = digest(raw)
                    if sha in seen:
                        raise ValueError("duplicate synthetic pixels")
                    seen.add(sha)
                    (cache / (sha + ".rgb")).write_bytes(raw)
                    items.append(
                        dict(
                            sha=sha,
                            targets=targets,
                            condition=condition,
                            gap=gap,
                            route_id=f"road-{group}",
                            vehicle_id=f"vehicle-{group}",
                            capture_session_id=CASES[group],
                        )
                    )
        summary[split] = dict(
            per_class=count,
            empty_clear=count,
            empty_glare=count,
            unique_frames=len(items),
            sha256=digest(encode(items)),
        )
    validate_splits(partitions)
    training = {
        arm: _training(
            [r for r in partitions["train"] if r["condition"] != excluded or r["targets"]],
            arm,
            counts[0],
        )
        for arm, excluded in (("control", "glare"), ("glare", "clear"))
    }
    index_bytes = encode(partitions)
    (cache / "index.json").write_bytes(index_bytes)
    return dict(
        mode=MODE,
        classes=CLASSES,
        trace_sha256=recorded["trace_sha256"],
        splits=summary,
        training=training,
        renderer=dict(numpy=np.__version__, pillow=PIL.__version__),
        index_sha256=digest(index_bytes),
        public_images=0,
        baseline_loaded=False,
        training_images_per_arm=training["control"]["unique_frames"],
    )


def select(cache: Path, audit: Row, arm: str) -> dict[str, list[Row]]:
    """The sole difference between the arms is the light on the target-free training frames."""
    raw = (cache / "index.json").read_bytes()
    if arm not in ARMS or audit["mode"] != MODE or digest(raw) != audit["index_sha256"]:
        raise ValueError("unknown arm or changed synthetic inventory")
    parts: dict[str, list[Row]] = json.loads(raw)
    for split in SPLITS:
        if digest(encode(parts[split])) != audit["splits"][split]["sha256"]:
            raise ValueError("changed split")
    selected = "clear" if arm == "control" else "glare"
    parts["train"] = [r for r in parts["train"] if r["targets"] or r["condition"] == selected]
    actual = _training(parts["train"], arm, audit["splits"]["train"]["per_class"])
    if actual != audit["training"][arm]:
        raise ValueError("changed training selection")
    for items in parts.values():
        for row in items:
            path = cache / (row["sha"] + ".rgb")
            if path.parent != cache or path.resolve() != path:
                raise ValueError("unexpected synthetic frame path")
            row["path"] = str(path)
    return parts


def _iou(a: list[float], b: list[float]) -> float:
    overlap = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return overlap / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - overlap)


def diagnostics(rows: list[Row], predictions: list[list[list[float]]]) -> Row:
    """Frame counts after class-aware NMS. An empty frame counts at most once per statistic."""
    hits = {c: dict(hits=0, frames=0) for c in CONDITIONS}
    empty = {c: dict(any_alerts=0, pedestrian_alerts=0, frames=0) for c in ("clear", "glare")}
    for row, boxes in zip(rows, predictions, strict=True):
        if any(
            len(b) != 6
            or not all(math.isfinite(z) for z in b)
            or not 0 <= b[0] < b[2] <= 1
            or not 0 <= b[1] < b[3] <= 1
            or not 0 <= b[4] <= 1
            or b[5] not in range(len(CLASSES))
            for b in boxes
        ):
            raise ValueError("invalid normalized post-NMS prediction")
        flagged = [b for b in boxes if b[4] >= 0.25]
        people = [b for b in flagged if b[5] == PEDESTRIAN]
        condition = row["condition"]
        targets = row["targets"]
        if not targets:
            counts = empty[condition]
            counts["frames"] += 1
            counts["any_alerts"] += int(bool(flagged))
            counts["pedestrian_alerts"] += int(bool(people))
        elif targets[0][0] == PEDESTRIAN:
            counts = hits[condition]
            counts["frames"] += 1
            counts["hits"] += int(any(_iou(b, targets[0][1:]) >= 0.5 for b in people))
    return dict(
        confidence=0.25,
        iou=0.5,
        pedestrian=hits,
        empty=empty,
        pedestrian_hits=sum(c["hits"] for c in hits.values()),
        pedestrian_frames=sum(c["frames"] for c in hits.values()),
    )
