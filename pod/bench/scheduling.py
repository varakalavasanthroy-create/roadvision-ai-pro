"""Bounded SIL scheduling. Preserve wall clocks and the physical transports."""

import gc
import sys
from collections.abc import Iterator
from contextlib import contextmanager

if sys.platform == "win32":
    import ctypes

    @contextmanager
    def _priority() -> Iterator[None]:
        """Use a Windows priority hint within the process class, never realtime.

        https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-setthreadpriority
        """
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentThread.restype = ctypes.c_void_p
        thread = ctypes.c_void_p(kernel.GetCurrentThread())
        old = kernel.GetThreadPriority(thread)
        highest = 2  # THREAD_PRIORITY_HIGHEST
        changed = old < highest and kernel.SetThreadPriority(thread, highest)
        try:
            yield
        finally:
            if changed and not kernel.SetThreadPriority(thread, old):
                raise ctypes.WinError(ctypes.get_last_error())

else:
    from contextlib import nullcontext as _priority


@contextmanager
def bench_writer() -> Iterator[None]:
    """Keep cyclic heap scans out of bounded SIL runs on every platform.

    Reference counting stays active. Do not change a caller's pre-existing
    GC suppression. Every measured interval still includes OS preemption.
    """
    collecting = gc.isenabled()
    if collecting:
        gc.collect()
        gc.disable()
    try:
        with _priority():
            yield
    finally:
        if collecting:
            gc.enable()
