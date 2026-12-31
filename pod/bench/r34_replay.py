"""Local, exploratory R34 postprocessing. Never used to authorize a production alert."""

import numpy as np

from pod.bench.edge import R34, Detection, Tensor, decode

PERSON = 2
MIN_LOGIT = -1.0986122886681098  # logit(0.25)


def rescore(logits: Tensor, boxes: Tensor) -> Tensor:
    """Downweight weak pedestrian queries. Never boost a score or edit source arrays.

    Support uses all model proposals, including low-confidence ones. The sparse
    scene penalty applies only with a strong anchor and few strong competitors.
    No image identifiers, annotations, radar truth or scenario tags are inputs.
    """
    if (
        logits.shape != (1, 300, 6)
        or boxes.shape != (1, 300, 4)
        or logits.dtype != np.float32
        or boxes.dtype != np.float32
        or not np.isfinite(logits).all()
        or not np.isfinite(boxes).all()
        or np.any(boxes < 0)
        or np.any(boxes > 1)
    ):
        raise ValueError("expected finite normalized R34 outputs")
    out = logits.copy()
    scores = logits[0, :, PERSON]
    out[0, :, PERSON] -= np.float32(0.35)
    ids = np.flatnonzero(scores >= MIN_LOGIT)
    if not len(ids):
        return out
    mid, size = boxes[0, :, :2], boxes[0, :, 2:]
    left, right = mid - size / 2, mid + size / 2
    area = size.prod(axis=1)
    intersection = np.maximum(
        0, np.minimum(right[ids, None], right) - np.maximum(left[ids, None], left)
    ).prod(axis=2)
    iou = intersection / np.maximum(1e-8, area[ids, None] + area - intersection)
    height = size[ids, 1]
    aspect = size[ids, 0] / np.maximum(1e-6, height)
    supported = (
        ((iou >= 0.25).sum(axis=1) >= 3)
        & (aspect >= 0.10)
        & (aspect <= 0.55)
        & (height >= 0.08)
        & (height <= 0.55)
    )
    p = scores[ids]
    competing = ((iou[:, ids] >= 0.30) & (p[None, :] > p[:, None] + 0.1)).any(axis=1)
    penalty = np.where(supported, 0.35, 2.0) + 0.3 * ((aspect >= 0.35) & competing)
    if p.max() > 1.0 and np.count_nonzero(p > 0) <= 4:
        penalty += np.minimum(1.0, p.max() - p)
    out[0, ids, PERSON] = p - penalty
    return out


def decode_replay(outputs: list[Tensor]) -> list[Detection]:
    """Match the benchmark's within-class NMS, preserving adjacent walkers."""
    logits, boxes = outputs
    found = decode(R34, [rescore(logits, boxes), boxes])
    kept: list[Detection] = []
    for d in found:
        x, y, u, v = d.xyxy
        threshold = 0.65 if d.label == "pedestrian" else 0.50
        for other in kept:
            if other.label != d.label:
                continue
            a, b, c, e = other.xyxy
            overlap = max(0.0, min(u, c) - max(x, a)) * max(0.0, min(v, e) - max(y, b))
            if overlap > threshold * ((u - x) * (v - y) + (c - a) * (e - b) - overlap):
                break
        else:
            kept.append(d)
    return kept
