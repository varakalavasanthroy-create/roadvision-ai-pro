"""Shared filesystem fixtures for the commercial intake rejection tests."""

import sys
from collections.abc import Callable
from pathlib import Path

import pytest


@pytest.fixture
def file_symlink() -> Callable[[Path, Path], None]:
    def create(link: Path, target: Path) -> None:
        try:
            link.symlink_to(target)
        except OSError as exc:
            if sys.platform == "win32" and getattr(exc, "winerror", None) == 1314:
                pytest.skip("WinError 1314: Windows lab account lacks symlink privilege")
            raise

    return create
