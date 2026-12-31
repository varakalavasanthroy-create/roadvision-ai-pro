"""One overwrite slot for completed detections across processes. No RGB or session keys."""

import multiprocessing as mp
from struct import Struct
from typing import Any

from ml.training.synthetic import CLASSES
from pod.bench.edge import Detection
from pod.bench.runtime import VisionResult

_HEADER = Struct("<q4QI")
_BOX = Struct("<B5d")
_LIMIT = 100  # edge.decode cap


class Mailbox:
    """Single producer, single consumer. A busy producer costs one exposure, never a wait."""

    def __init__(self) -> None:
        ctx = mp.get_context("spawn")
        self.lock = ctx.Lock()
        self.data: Any = ctx.RawArray("B", _HEADER.size + _LIMIT * _BOX.size)
        self.pending: Any = ctx.RawValue("b", False)

    def offer(self, result: VisionResult) -> None:
        with self.lock:
            self.pending.value = False
            if len(result.objects) > _LIMIT or len(result.epochs) != 4:
                raise ValueError("unexpected snapshot dimensions")
            _HEADER.pack_into(self.data, 0, result.exposure_us, *result.epochs, len(result.objects))
            for i, box in enumerate(result.objects):
                _BOX.pack_into(
                    self.data,
                    _HEADER.size + i * _BOX.size,
                    CLASSES.index(box.label),
                    box.score,
                    *box.xyxy,
                )
            self.pending.value = True

    def take(self) -> VisionResult | None:
        if not self.lock.acquire(False):
            return None
        try:
            if not self.pending.value:
                return None
            self.pending.value = False
            at, *epochs, n = _HEADER.unpack_from(self.data)
            if n > _LIMIT:
                raise ValueError("corrupt snapshot")
            boxes = []
            for i in range(n):
                k, score, x, y, r, b = _BOX.unpack_from(self.data, _HEADER.size + i * _BOX.size)
                if k >= len(CLASSES) or not (
                    0 <= score <= 1 and 0 <= x < r <= 640 and 0 <= y < b <= 640
                ):
                    raise ValueError("corrupt detection")
                boxes.append(Detection(CLASSES[k], score, (x, y, r, b)))
            return VisionResult(at, tuple(epochs), tuple(boxes))
        finally:
            self.lock.release()
