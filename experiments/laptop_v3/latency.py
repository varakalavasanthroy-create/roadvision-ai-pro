"""Paired 640-square Intel GPU timings. Disk I/O and model startup are excluded."""

from time import perf_counter_ns

import numpy as np
import openvino as ov

from experiments.laptop_v3.replay import MODEL, OUTPUT, frame, images, read, save, sha
from pod.bench.edge import R34, detect


def run():
    model_hash = sha(MODEL)
    if model_hash != read(OUTPUT / "fit.json")["sha256"]:
        raise ValueError("model digest mismatch")
    inputs = [frame(r, i) for i, r in enumerate(images()[:64])]
    assert len(inputs) == 64
    core = ov.Core()
    net = core.compile_model(
        str(MODEL),
        "GPU",
        {"PERFORMANCE_HINT": "LATENCY", "INFERENCE_PRECISION_HINT": "f16", "NUM_STREAMS": "1"},
    )
    request = net.create_infer_request()
    scratch = np.empty((1, 3, 640, 640), np.float32)
    rows = {"v3": [], "reused": []}

    def forward(x):
        return list(request.infer([x], share_inputs=True, share_outputs=True).values())

    def reference(image, pixels=None):
        kept = []
        for box in detect(image, R34, forward, scratch=pixels):
            if not any(box.overlaps(prev) for prev in kept):
                kept.append(box)
        return kept

    def v3(image):
        return reference(image)

    def reused(image):
        return reference(image, scratch)

    try:
        for _ in range(5):
            v3(inputs[0])
            reused(inputs[0])
        for i, image in enumerate(inputs):
            for f in (v3, reused) if i % 2 == 0 else (reused, v3):
                start = perf_counter_ns()
                f(image)
                rows[f.__name__].append((perf_counter_ns() - start) / 1e6)
    finally:
        for rgb in inputs:
            rgb.fill(0)
    result = {
        name: dict(
            n=len(ms),
            fps=1000 / np.mean(ms),
            median_ms=float(np.median(ms)),
            p95_ms=float(np.percentile(ms, 95)),
            max_ms=max(ms),
        )
        for name, ms in rows.items()
    }
    print(result)
    save(
        "reference_scratch_latency.json",
        model=model_hash,
        device=core.get_property("GPU", "FULL_DEVICE_NAME"),
        version=ov.__version__,
        scope="640 RGB to boxes, FP16 requested, warmed batch one, alternating order, 64 local images. No RF or camera capture.",
        results=result,
    )


if __name__ == "__main__":
    run()
