"""Bounded process boundary for bench vision. No disk cache, frame queue or proxy server."""

from __future__ import annotations

import multiprocessing as mp
import os
import struct
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np

from ml.training.synthetic import CLASSES
from pod.bench.edge import (
    R34,
    RT,
    SIDE,
    YOLO,
    Detection,
    Engine,
    Rgb,
    Tensor,
    checked,
    detect,
    onnx,
)
from pod.bench.shm_ring import Mailbox, Slot

_HEADER = struct.Struct("=3Q")
_BOX = struct.Struct("=Q5d")
_INDEX = struct.Struct("=Q")
_MAX_BOXES = 100
_RGB_BYTES = SIDE * SIDE * 3


@dataclass(frozen=True)
class Prediction:
    exposure_us: int
    completed_us: int
    objects: tuple[Detection, ...]

    def fresh(self, radar_us: int, now_us: int, last_us: int) -> bool:
        return (
            last_us < self.exposure_us <= self.completed_us <= now_us
            and now_us - self.exposure_us <= 35000
            and abs(radar_us - self.exposure_us) <= 25000
        )


class _BoxView(Detection):
    """Read-only detection. Never escapes the synchronous fusion call."""

    def __init__(self, words: memoryview, numbers: memoryview[float], offset: int):
        self.words = words
        self.numbers = numbers
        self.offset = offset

    @property
    def label(self) -> str:
        return CLASSES[self.words[self.offset]]

    @property
    def score(self) -> float:
        return float(self.numbers[self.offset + 1])

    @property
    def xyxy(self) -> tuple[float, float, float, float]:
        a, k = self.numbers, self.offset
        return a[k + 2], a[k + 3], a[k + 4], a[k + 5]

    def contains(self, pixel: tuple[float, float]) -> bool:
        x, y = pixel
        a, k = self.numbers, self.offset
        return a[k + 2] <= x <= a[k + 4] and a[k + 3] <= y <= a[k + 5]


class _View(Prediction):
    """Prebind the bounded sets of detection views before the first deadline."""

    def __init__(self, slot: Slot) -> None:
        self.slot = slot
        self.words = slot.payload.cast("Q")
        self.numbers = slot.payload.cast("d")
        boxes = tuple(_BoxView(self.words, self.numbers, 3 + 6 * i) for i in range(_MAX_BOXES))
        self.sets = tuple(boxes[:n] for n in range(_MAX_BOXES + 1))

    @property
    def exposure_us(self) -> int:
        return int(self.words[0])

    @property
    def completed_us(self) -> int:
        return int(self.words[1])

    @property
    def objects(self) -> tuple[Detection, ...]:
        return self.sets[self.words[2]]

    def close(self) -> None:
        self.numbers.release()
        self.words.release()


def _worker(frames: Mailbox, results: Mailbox, *args: Any) -> None:
    try:
        _infer(frames, results, *args)
    finally:
        try:
            frames.close()
        finally:
            results.close()


def _infer(
    frames: Mailbox,
    results: Mailbox,
    model: str,
    path: Path,
    digest: str,
    stop: Any,
    ready: Any,
    counters: Any,
    load_frame: Callable[[int], Rgb] | None,
    gpu: bool,
) -> None:
    if sys.platform == "linux":
        # Keep CPU inference (including ORT threads) off the writer's last CPU.
        try:
            cpus = os.sched_getaffinity(0)
            if len(cpus) > 1:
                os.sched_setaffinity(0, {min(cpus)})
            os.nice(5)
        except OSError:
            pass
    engine: Engine
    if gpu:
        # Optional Intel bench timing only. CPU replay always uses #52's pinned
        # runtime, output names and FP32 reduction boundaries.
        blob = checked(path, digest)
        ov = import_module("openvino")
        core = ov.Core()
        graph = core.read_model(blob)
        if (
            list(graph.input().shape) != [1, 3, SIDE, SIDE]
            or graph.input().element_type != ov.Type.f32
        ):
            raise ValueError("bench input shape")
        net = core.compile_model(
            graph,
            "GPU",
            {"PERFORMANCE_HINT": "LATENCY", "INFERENCE_PRECISION_HINT": "f16", "NUM_STREAMS": "1"},
        )
        request = net.create_infer_request()

        def accelerated(x: Tensor) -> list[Tensor]:
            output = request.infer([x], share_inputs=True, share_outputs=True)
            return list(output.values())

        engine = accelerated
    else:
        engine = onnx(path, digest, model)

    pixels = np.empty((1, 3, SIDE, SIDE), dtype=np.float32)

    def infer(data: Rgb) -> list[Detection]:
        found = detect(data, model, engine, scratch=pixels)
        if model == RT:
            # The export is six-class RT-DETR. Use per-class duplicate suppression.
            kept: list[Detection] = []
            for box in found:
                if not any(box.overlaps(other) for other in kept):
                    kept.append(box)
            return kept
        return found

    for _ in range(3):
        infer(np.zeros((SIDE, SIDE, 3), dtype=np.uint8))
    prepare = getattr(load_frame, "prepare", None)
    if callable(prepare):
        prepare()
    ready.set()
    while not stop.is_set():
        index = frames.borrow()
        if index < 0:
            stop.wait(0.001)
            continue
        slot = frames.slots[index]
        stamp, raw = slot.header[2], slot.payload
        if slot.header[4] != frames.capacity:
            raise ValueError("invalid camera slot")
        if load_frame is not None:
            rgb = load_frame(_INDEX.unpack(raw)[0])
        else:
            rgb = np.frombuffer(raw, dtype=np.uint8).reshape(SIDE, SIDE, 3)
        try:
            found = infer(rgb)
        finally:
            rgb.fill(0)
            del rgb
        done = time.perf_counter_ns() // 1000
        if len(found) > _MAX_BOXES:
            raise ValueError("prediction capacity exceeded")
        buf = results.begin()
        _HEADER.pack_into(buf, 0, stamp, done, len(found))
        offset = _HEADER.size
        for b in found:
            _BOX.pack_into(buf, offset, CLASSES.index(b.label), b.score, *b.xyxy)
            offset += _BOX.size
        results.commit(stamp, offset)
        counters[0] += 1
        counters[1] += len(found)
        counters[2] = results.overwrites
        counters[3] = results.busy


class VisionWorker:
    """The safety process only calls offer/poll while its deadlines are active."""

    def __init__(
        self,
        path: Path,
        digest: str,
        model: str,
        *,
        load_frame: Callable[[int], Rgb] | None = None,
        gpu: bool = False,
    ) -> None:
        if model not in (RT, R34, YOLO):
            raise ValueError("unknown head layout")
        ctx = mp.get_context("spawn")
        self.references = load_frame is not None
        self.stop = ctx.Event()
        self.ready = ctx.Event()
        self.stats = ctx.RawArray("q", 4)
        self.frames = Mailbox(8 if self.references else _RGB_BYTES)
        try:
            self.results = Mailbox(_HEADER.size + _BOX.size * _MAX_BOXES)
        except BaseException:
            self.frames.close()
            raise
        self.ipc_ns = 0
        self._views: list[_View] = []
        try:
            for slot in self.results.slots:
                self._views.append(_View(slot))
        except BaseException:
            for view in self._views:
                view.close()
            self.results.close()
            self.frames.close()
            raise
        self.process = ctx.Process(
            target=_worker,
            args=(
                self.frames,
                self.results,
                model,
                path,
                digest,
                self.stop,
                self.ready,
                self.stats,
                load_frame,
                gpu,
            ),
            name="roadvision-inference",
            daemon=True,
        )

    def start(self, timeout: float = 180) -> None:
        try:
            self.process.start()
        except BaseException:
            self.close()
            raise
        deadline = time.monotonic() + timeout
        while not self.ready.wait(0.1):
            if not self.process.is_alive() or time.monotonic() >= deadline:
                self.close()
                raise RuntimeError("vision model startup failed")

    def offer(self, exposure_us: int, rgb: Rgb) -> bool:
        try:
            if (
                self.references
                or rgb.dtype != np.uint8
                or rgb.shape != (SIDE, SIDE, 3)
                or not rgb.flags.c_contiguous
            ):
                raise ValueError("expected contiguous RGB")
            return self.frames.offer(exposure_us, rgb.data)
        finally:
            rgb.fill(0)

    def offer_reference(self, exposure_us: int, index: int) -> bool:
        """Read-only SIL capture references let process B own decode and all RGB data."""
        if not self.references:
            raise ValueError("no frame loader")
        _INDEX.pack_into(self.frames.begin(), 0, index)
        return self.frames.commit(exposure_us, _INDEX.size)

    def borrow_prediction(self) -> Prediction | None:
        """Only for synchronous fusion. No new payload, box or tuple per read."""
        i = self.results.borrow(prediction=True)
        if i < 0:
            return None
        view = self._views[i]
        self.ipc_ns = time.monotonic_ns() - view.slot.header[3]
        if self.ipc_ns < 0:
            raise ValueError("future publication")
        return view

    def poll(self) -> Prediction | None:
        """Owned snapshot for callers that retain results beyond the next borrow."""
        p = self.borrow_prediction()
        if p is None:
            return None
        return Prediction(
            p.exposure_us,
            p.completed_us,
            tuple(Detection(b.label, b.score, b.xyxy) for b in p.objects),
        )

    def close(self) -> None:
        if self.frames.closed:
            return
        try:
            if self.process.pid is not None:
                self.stop.set()
                self.process.join(30)
                if self.process.is_alive():
                    self.process.terminate()
                    self.process.join()
        finally:
            for view in self._views:
                view.close()
            try:
                self.frames.close()
            finally:
                self.results.close()
