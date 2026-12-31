"""Only real Linux transports cross this boundary. SIL imports no board libraries."""

import errno
import importlib
import sys
from types import ModuleType


def linux_host() -> bool:
    return sys.platform != "win32" and sys.platform.startswith("linux")


def linux_driver(name: str) -> ModuleType:
    if not linux_host():
        raise OSError(errno.ENOSYS, "Raspberry Pi hardware requires Linux. Use SIL or --mock.")
    return importlib.import_module(name)
