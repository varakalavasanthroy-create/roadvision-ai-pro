"""Bounded Windows SIL scheduling. No change to wall clocks or physical transports."""

import gc
import sys
from collections.abc import Iterator
from contextlib import contextmanager

if sys.platform == "win32":
    import ctypes

    @contextmanager
    def bench_writer() -> Iterator[None]:
        """Prefer the bench writer during time-critical work, never request realtime.

        https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-setthreadpriority
        Windows-only hint. Each deadline still includes preemption and OS delays.
        """

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentThread.restype = ctypes.c_void_p
        thread = ctypes.c_void_p(kernel.GetCurrentThread())
        old = kernel.GetThreadPriority(thread)
        highest = 2  # THREAD_PRIORITY_HIGHEST relative to this process class.
        changed = old < highest and kernel.SetThreadPriority(thread, highest)
        # Avoid starting a traversal of the full Python heap inside a packet write.
        # Reference counting remains active. These are bounded SIL runs only.
        collecting = gc.isenabled()
        if collecting:
            gc.collect()
            gc.disable()
        try:
            yield
        finally:
            if collecting:
                gc.enable()
            if changed and not kernel.SetThreadPriority(thread, old):
                raise ctypes.WinError(ctypes.get_last_error())
else:

    @contextmanager
    def bench_writer() -> Iterator[None]:
        """Leave scheduling and collection to the host on other systems."""
        yield
