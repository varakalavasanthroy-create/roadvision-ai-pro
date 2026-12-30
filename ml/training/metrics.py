"""101-point AP for the one-target-per-image smoke corpus."""

from typing import Any

import numpy as np

Row = dict[str, Any]


def overlap(a: list[float], b: list[float]) -> float:
    intersection = max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(
        0.0, min(a[3], b[3]) - max(a[1], b[1])
    )
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - intersection
    return intersection / union if union > 0 else 0.0


def evaluate(truth: list[Row], detections: list[Row]) -> dict[str, float]:
    """Predictions must be normalized xyxy, at most 100 per image after ranking."""
    if not truth:
        raise ValueError("no ground truth")
    thresholds = []
    for step in range(50, 100, 5):
        scores = []
        for label in sorted({r["class_id"] for r in truth}):
            targets = {i: r["xyxy"] for i, r in enumerate(truth) if r["class_id"] == label}
            hits = []
            matched: set[int] = set()
            for det in sorted(
                (d for d in detections if d["class_id"] == label), key=lambda d: -d["score"]
            ):
                i = det["index"]
                ok = (
                    i in targets
                    and i not in matched
                    and overlap(det["xyxy"], targets[i]) >= step / 100
                )
                hits.append(int(ok))
                if ok:
                    matched.add(i)
            tp = np.cumsum(hits)
            recall = tp / len(targets)
            precision = tp / np.arange(1, len(tp) + 1)
            scores.append(
                float(np.mean([precision[recall >= k / 100].max(initial=0.0) for k in range(101)]))
            )
        thresholds.append(float(np.mean(scores)))
    return {"mAP50": thresholds[0], "mAP50_95": float(np.mean(thresholds))}
