"""Three-slot SPSC transport. Only a shared memory name crosses spawn.

Slot header (64 bytes, native uint64) holds begin/end generation, exposure us,
monotonic publication ns and payload length. A borrow expires at the next
poll. The C11 reader claims a slot without copying or allocating a payload.
"""

import ctypes as c
import os
import sys
from functools import cache
from multiprocessing.shared_memory import SharedMemory
from pathlib import Path
from time import monotonic_ns
from typing import Any

from ml.training.synthetic import ROOT


@cache
def _library() -> c.CDLL:
    host = ROOT / "build/glasses"
    if path := os.getenv("ROADVISION_C_TEST_EXE"):
        host = Path(path).resolve().parent
    suffix = {"win32": ".dll", "darwin": ".dylib"}.get(sys.platform, ".so")
    name = "rv_slot_ring" + suffix
    dll = host / name
    if not dll.exists():
        dll = host / "Release" / name
    if not dll.is_file():
        raise RuntimeError("Build glasses/firmware_c in build/glasses for the host IPC library")
    lib = c.CDLL(str(dll))
    lib.rv_ring_init.argtypes = [c.c_void_p, c.c_uint64]
    lib.rv_begin.argtypes = lib.rv_borrow.argtypes = lib.rv_read_predictions.argtypes = [c.c_void_p]
    lib.rv_commit.argtypes = [c.c_void_p, c.c_uint64, c.c_uint64, c.c_uint64]
    return lib


class Slot:
    def __init__(self, buf: memoryview, offset: int, capacity: int) -> None:
        self.header = buf[offset : offset + 64].cast("Q")
        self.payload = buf[offset + 64 : offset + 64 + capacity]

    def release(self) -> None:
        self.header.release()
        self.payload.release()


class Mailbox:
    """Latest-only, one outstanding lease. One owner, one spawned peer."""

    def __init__(self, capacity: int, name: str | None = None) -> None:
        if capacity <= 0:
            raise ValueError("invalid capacity")
        self.capacity = capacity
        self.overwrites = self.busy = 0
        self.owner = name is None
        self.closed = False
        self.slots: list[Slot] = []
        stride = (64 + capacity + 63) & ~63
        size = 64 + 3 * stride
        lib = _library()
        self._begin = lib.rv_begin
        self._commit = lib.rv_commit
        self._borrow = lib.rv_borrow
        self._prediction = lib.rv_read_predictions
        self.shm = SharedMemory(name=name, create=self.owner, size=size)
        try:
            self.name = self.shm.name
            buf = self.shm.buf
            if buf is None:
                raise RuntimeError("mapping unavailable")
            self.address = c.c_void_p(c.addressof(c.c_uint64.from_buffer(buf)))
            if self.shm.size < size or (self.owner and not lib.rv_ring_init(self.address, stride)):
                raise RuntimeError("lock-free aligned 64-bit shared memory required")
            if buf.cast("Q")[4] != stride:
                raise ValueError("ring layout mismatch")
            for i in range(3):
                self.slots.append(Slot(buf, 64 + i * stride, capacity))
        except BaseException:
            self.close()
            raise

    def __reduce__(self) -> tuple[Any, tuple[int, str]]:
        return (Mailbox, (self.capacity, self.name))

    def begin(self) -> memoryview:
        if self.closed:
            raise RuntimeError("closed ring")
        i: int = self._begin(self.address)
        if i < 0:
            raise OverflowError("generation exhausted")
        return self.slots[i].payload

    def commit(self, stamp: int, n: int) -> bool:
        if self.closed or not 0 <= stamp < 2**64 or not 0 < n <= self.capacity:
            raise ValueError("invalid mailbox payload")
        overwritten = self._commit(self.address, stamp, monotonic_ns(), n)
        if overwritten < 0:
            raise RuntimeError("no open publication")
        self.overwrites += overwritten
        return True

    def offer(self, stamp: int, data: memoryview) -> bool:
        """Copy only caller-owned input. Normal inference writes directly into begin()."""
        if not 0 < data.nbytes <= self.capacity:
            raise ValueError("invalid mailbox payload")
        self.begin()[: data.nbytes] = data.cast("B")
        return self.commit(stamp, data.nbytes)

    def borrow(self, *, prediction: bool = False) -> int:
        if self.closed:
            raise RuntimeError("closed ring")
        i: int = self._prediction(self.address) if prediction else self._borrow(self.address)
        if i == -3:
            raise ValueError("invalid prediction packet")
        if i == -2:
            self.busy += 1
        if i >= 0 and not 0 < self.slots[i].header[4] <= self.capacity:
            raise ValueError("invalid published length")
        return i

    def __enter__(self) -> "Mailbox":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            for slot in self.slots:
                slot.release()
            if self.owner:
                c.memset(self.address, 0, self.shm.size)
        finally:
            try:
                self.shm.close()
            finally:
                if self.owner:
                    self.shm.unlink()
