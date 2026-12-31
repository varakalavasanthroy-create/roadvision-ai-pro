"""Bounded process boundary for bench vision. No disk cache, frame queue or proxy server."""

from __future__ import annotations

import hashlib
import multiprocessing as mp
import struct
import time
from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np

from ml.training.synthetic import CLASSES
from pod.bench.edge import R34, RT, SIDE, YOLO, Detection, Engine, Rgb, Tensor, detect
from pod.bench.r34_replay import decode_replay

_HEADER = struct.Struct("<QQI")
_BOX = struct.Struct("<B5d")
_MAX_BOXES = 100
_RGB_BYTES = SIDE * SIDE * 3


class Mailbox:
    """One volatile slot. Replace unread data. Never wait for a busy peer."""

    maxsize = 1

    def __init__(self, ctx: Any, capacity: int) -> None:
        self._bytes = ctx.RawArray("B", capacity)
        self._size = ctx.RawValue("i", 0)
        self._stamp = ctx.RawValue("q", -1)
        self._lock = ctx.Lock()
        self.overwrites = 0
        self.busy = 0

    def offer(self, stamp: int, data: memoryview) -> bool:
        if not 0 < data.nbytes <= len(self._bytes) or stamp < 0:
            raise ValueError("invalid mailbox payload")
        if not self._lock.acquire(False):
            self.busy += 1
            return False
        try:
            buf = memoryview(self._bytes).cast("B")
            old = self._size.value
            self.overwrites += int(old != 0)
            if old > data.nbytes:
                buf[data.nbytes : old] = bytes(old - data.nbytes)
            buf[: data.nbytes] = data.cast("B")
            self._stamp.value = stamp
            self._size.value = data.nbytes
            return True
        finally:
            self._lock.release()

    def take(self) -> tuple[int, bytearray] | None:
        if not self._lock.acquire(False):
            return None
        try:
            n = self._size.value
            if not n:
                return None
            buf = memoryview(self._bytes).cast("B")[:n]
            copy = bytearray(buf)
            np.frombuffer(buf, dtype=np.uint8).fill(0)
            self._size.value = 0
            return self._stamp.value, copy
        finally:
            self._lock.release()

    def wipe(self) -> None:
        """Owner only, after worker exit, even if a fault left the lock held."""
        np.frombuffer(self._bytes, dtype=np.uint8).fill(0)
        self._size.value = 0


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


def _worker(
    model: str,
    path: Path,
    digest: str,
    frames: Mailbox,
    results: Mailbox,
    stop: Any,
    ready: Any,
    counters: Any,
    load_frame: Callable[[int], Rgb] | None,
    gpu: bool,
) -> None:
    blob = path.read_bytes()
    if hashlib.sha256(blob).hexdigest() != digest:
        raise ValueError("vision SHA-256 mismatch")
    engine: Engine
    if gpu:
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
        ort = import_module("onnxruntime")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
        session = ort.InferenceSession(blob, opts, providers=["CPUExecutionProvider"])
        (entry,) = session.get_inputs()
        if entry.shape != [1, 3, SIDE, SIDE] or entry.type != "tensor(float)":
            raise ValueError("bench input shape")

        def reference(x: Tensor) -> list[Tensor]:
            return list(session.run(None, {entry.name: x}))

        engine = reference
    del blob

    pixels = np.empty((1, 3, SIDE, SIDE), dtype=np.float32)

    def infer(data: Rgb) -> list[Detection]:
        if model == R34:
            if data.shape != (SIDE, SIDE, 3) or data.dtype != np.uint8:
                raise ValueError("bench replay requires RGB uint8")
            try:
                np.multiply(data.transpose(2, 0, 1), np.float32(1 / 255), out=pixels[0])
                return decode_replay(engine(pixels))
            finally:
                pixels.fill(0)
        found = detect(data, model, engine)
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
        item = frames.take()
        if item is None:
            stop.wait(0.001)
            continue
        stamp, raw = item
        if load_frame is not None:
            rgb = load_frame(struct.unpack("<Q", raw)[0])
        else:
            rgb = np.frombuffer(raw, dtype=np.uint8).reshape(SIDE, SIDE, 3)
        try:
            found = infer(rgb)
        finally:
            rgb.fill(0)
        done = time.perf_counter_ns() // 1000
        buf = bytearray(_HEADER.pack(stamp, done, len(found)))
        for b in found:
            buf.extend(_BOX.pack(CLASSES.index(b.label), b.score, *b.xyxy))
        results.offer(stamp, memoryview(buf))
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
        self.frames = Mailbox(ctx, 8 if self.references else _RGB_BYTES)
        self.results = Mailbox(ctx, _HEADER.size + _BOX.size * _MAX_BOXES)
        self.stop = ctx.Event()
        self.ready = ctx.Event()
        self.stats = ctx.RawArray("q", 4)
        self.process = ctx.Process(
            target=_worker,
            args=(
                model,
                path,
                digest,
                self.frames,
                self.results,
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
        self.process.start()
        deadline = time.monotonic() + timeout
        while not self.ready.wait(0.1):
            if not self.process.is_alive() or time.monotonic() >= deadline:
                self.close()
                raise RuntimeError("vision model startup failed")

    def offer(self, exposure_us: int, rgb: Rgb) -> bool:
        try:
            if rgb.dtype != np.uint8 or rgb.shape != (SIDE, SIDE, 3) or not rgb.flags.c_contiguous:
                raise ValueError("expected contiguous RGB")
            return self.frames.offer(exposure_us, memoryview(rgb))
        finally:
            rgb.fill(0)

    def offer_reference(self, exposure_us: int, index: int) -> bool:
        """Read-only SIL capture references let process B own decode and all RGB data."""
        if not self.references:
            raise ValueError("no frame loader")
        return self.frames.offer(exposure_us, memoryview(struct.pack("<Q", index)))

    def poll(self) -> Prediction | None:
        item = self.results.take()
        if item is None:
            return None
        tag, raw = item
        stamp, done, n = _HEADER.unpack_from(raw)
        if tag != stamp or n > _MAX_BOXES or len(raw) != _HEADER.size + n * _BOX.size:
            raise ValueError("invalid prediction packet")
        detections = tuple(
            Detection(CLASSES[i], score, (x, y, u, v))
            for i, score, x, y, u, v in _BOX.iter_unpack(raw[_HEADER.size :])
        )
        return Prediction(stamp, done, detections)

    def close(self) -> None:
        self.stop.set()
        self.process.join(30)
        if self.process.is_alive():
            self.process.terminate()
            self.process.join()
        self.frames.wipe()
        self.results.wipe()
