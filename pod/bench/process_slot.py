"""Single-writer, nonblocking Linux slot. Host monotonic timestamps, no credentials."""

import ctypes as c
import mmap
from pathlib import Path

from ml.training.synthetic import CLASSES
from pod.bench.edge import Detection
from pod.bench.mailbox import _BOX, _HEADER, _LIMIT
from pod.bench.runtime import VisionResult


class ProcessSlot:
    def __init__(self, file: Path, library: Path) -> None:
        if file.is_symlink() or file.stat().st_size != 4168 or file.stat().st_mode & 7:
            raise ValueError("untrusted shared memory")
        with file.open("r+b") as f:
            self.mapping = mmap.mmap(f.fileno(), 4168)
        self.address = c.addressof(c.c_uint64.from_buffer(self.mapping))
        self.lib = c.CDLL(str(library.resolve()))
        self.lib.take.argtypes = [c.c_void_p, c.c_uint64, c.c_void_p]
        self.lib.take.restype = c.c_uint64
        self.lib.offer.argtypes = [c.c_void_p, c.c_void_p]
        self.lib.offer.restype = None
        self.payload = c.create_string_buffer(4160)
        self.last = 0

    def offer(self, result: VisionResult) -> None:
        if len(result.objects) > _LIMIT or len(result.epochs) != 4:
            raise ValueError("slot capacity")
        _HEADER.pack_into(self.payload, 0, result.exposure_us, *result.epochs, len(result.objects))
        for i, b in enumerate(result.objects):
            _BOX.pack_into(
                self.payload, _HEADER.size + i * _BOX.size, CLASSES.index(b.label), b.score, *b.xyxy
            )
        self.lib.offer(self.address, self.payload)

    def take(self, now: int) -> VisionResult | None:
        current = self.lib.take(self.address, self.last, self.payload)
        if not current:
            return None
        self.last = current
        at, *epochs, count = _HEADER.unpack_from(self.payload)
        if count > _LIMIT or not 0 <= now - at <= 35000:
            return None
        boxes = []
        for i in range(count):
            k, p, x, y, r, b = _BOX.unpack_from(self.payload, _HEADER.size + i * _BOX.size)
            if k >= len(CLASSES) or not (0 <= p <= 1 and 0 <= x < r <= 640 and 0 <= y < b <= 640):
                return None
            boxes.append(Detection(CLASSES[k], p, (x, y, r, b)))
        return VisionResult(at, tuple(epochs), tuple(boxes))
