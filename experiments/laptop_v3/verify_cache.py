"""Reproduce stage 5 from private frozen FP32 outputs, no media or network access."""

import json
from pathlib import Path

import numpy as np
from pycocotools.coco import COCO
from pycocotools.cocoeval import COCOeval

from ml.training.synthetic import CLASSES
from pod.bench.edge import R34, decode
from pod.bench.r34_replay import rescore

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / "build/full_virtual_prehardware_v3"


def iou(a, b):
    x, y, u, v = a
    lft, top, right, bottom = b
    area = max(0, min(u, right) - max(x, lft)) * max(0, min(v, bottom) - max(y, top))
    return area / max(1e-12, (u - x) * (v - y) + (right - lft) * (bottom - top) - area)


def predict(index, revised, digest):
    with np.load(LOCAL / "v3" / f"{index}.npz", allow_pickle=False) as frame:
        if str(frame["sha"]) != digest:
            raise ValueError("changed model cache")
        a, b = frame["logits"], frame["boxes"]
    found = decode(R34, [rescore(a, b) if revised else a, b], threshold=1e-10)
    kept = []
    for det in found:
        k = CLASSES.index(det.label)
        box = tuple(t / 640 for t in det.xyxy)
        if not any(c == k and iou(box, other) > (0.65 if k == 2 else 0.50) for c, _, other in kept):
            kept.append((k, det.score, box))
    return kept


def xywh(coords):
    x, y, u, v = coords
    return [640 * x, 640 * y, 640 * (u - x), 640 * (v - y)]


def evaluate(labels, revised, digest):
    gt = COCO()
    annotations = []
    proposals = []
    real = ped = stress = excess = empty = 0
    for i, truth in enumerate(labels["real"] + labels["stress"]):
        seen = set()
        for cat, *coords in truth:
            if i < 64:
                b = xywh(coords)
                annotations.append(
                    dict(
                        id=len(annotations) + 1,
                        image_id=i + 1,
                        category_id=cat + 1,
                        bbox=b,
                        area=b[2] * b[3],
                        iscrowd=0,
                    )
                )
        for k, score, box in predict(i, revised, digest):
            if i < 64:
                proposals.append(
                    dict(image_id=i + 1, category_id=k + 1, bbox=xywh(box), score=score)
                )
            if score < 0.25 or (i >= 64 and k != 2):
                continue
            best, j = max(
                (
                    (iou(box, target), j)
                    for j, (c, *target) in enumerate(truth)
                    if j not in seen and c == k
                ),
                default=(0, -1),
            )
            if best >= 0.5:
                seen.add(j)
                if i < 64:
                    real += 1
                    ped += int(k == 2)
                else:
                    stress += 1
            elif i >= 64:
                excess += 1
                if not truth and not seen:
                    empty += 1
                    seen.add(-1)
    gt.dataset = dict(
        info={},
        images=[dict(id=i + 1, width=640, height=640) for i in range(64)],
        categories=[dict(id=i + 1, name=name) for i, name in enumerate(CLASSES)],
        annotations=annotations,
    )
    gt.createIndex()
    scores = COCOeval(gt, gt.loadRes(proposals), "bbox")
    scores.evaluate()
    scores.accumulate()
    scores.summarize()
    return dict(
        real_hits=real,
        real_person=ped,
        stress_hits=stress,
        excess=excess,
        empty_false=empty,
        map50=float(scores.stats[1]),
        map50_95=float(scores.stats[0]),
    )


if __name__ == "__main__":
    meta = json.loads((LOCAL / "fit.json").read_bytes())
    labels = json.loads((LOCAL / "held_targets.json").read_bytes())
    if (
        len(labels["real"]),
        len(labels["stress"]),
        sum(map(len, labels["real"])),
        sum(map(len, labels["stress"])),
    ) != (64, 160, 133, 120):
        raise ValueError("unexpected split")
    out = dict(track=meta["track"], model=meta["sha256"])
    for key in ("v3", "revised"):
        out[key] = evaluate(labels, key == "revised", meta["sha256"])
    print(out)
    (LOCAL / "verified_cache.json").write_text(json.dumps(out, indent=2))
