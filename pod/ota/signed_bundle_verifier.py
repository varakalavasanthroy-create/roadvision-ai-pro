"""Offline Ed25519 release manifests. The trusted local key and slot root are provisioned separately."""

import argparse
import hashlib
import json
import os
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

POD = {"detector.onnx", "detector.hef", "roadvision.service"}
GLASSES = {"app.signed.bin"}
DOMAIN = b"RoadVision/release/v1\0"


def canonical(data: dict[str, Any]) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def verify(
    public: Ed25519PublicKey,
    manifest: bytes,
    signature: bytes,
    files: dict[str, bytes],
    *,
    target: str,
    floor: int,
) -> int:
    """MCU envelope complements, never replaces, MCUboot's embedded P-256 verification."""
    public.verify(signature, DOMAIN + manifest)
    data = json.loads(manifest)
    if (
        not isinstance(data, dict)
        or manifest != canonical(data)
        or set(data) != {"target", "version", "sha256"}
    ):
        raise ValueError("noncanonical manifest")
    version = data["version"]
    if data["target"] != target or type(version) is not int or not 0 <= floor < version < 2**63:
        raise ValueError("target mismatch or rollback")
    if not (
        (target == "cpuapp" and set(files) == GLASSES)
        or (target == "rpi5" and files and set(files) <= POD)
    ):
        raise ValueError("unexpected payload")
    if not all(files.values()) or data["sha256"] != {
        k: hashlib.sha256(v).hexdigest() for k, v in files.items()
    }:
        raise ValueError("payload mismatch")
    return version


def _commit(path: Path, data: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)
    if os.name == "posix":
        fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


@contextmanager
def _exclusive(root: Path) -> Iterator[None]:
    # Linux production. Windows offline tests use the same SQLite writer lock.
    import sqlite3

    db = sqlite3.connect(root / "writer.sqlite", timeout=0)
    try:
        db.execute("BEGIN IMMEDIATE")
        yield
    finally:
        db.close()


class Updater:
    """Root-owned local filesystem. Resolve the active slot via recover() at service start."""

    def __init__(self, root: Path, key: Ed25519PublicKey):
        self.root = root
        self.key = key
        self.state = root / "state.json"

    def _select(self, slot: str, floor: int, pending: bool = False) -> None:
        _commit(self.state, canonical(dict(slot=slot, floor=floor, pending=pending)))

    def provision(self, factory_floor: int) -> None:
        """One-time factory install. Missing state later is fatal."""
        with _exclusive(self.root):
            if self.state.exists() or not (self.root / "A").is_dir() or factory_floor < 0:
                raise ValueError("factory state required")
            self._select("A", factory_floor)

    def _recover(self) -> tuple[str, int]:
        state = json.loads(self.state.read_bytes())
        slot, floor = state["slot"], state["floor"]
        if (
            slot not in ("A", "B")
            or type(floor) is not int
            or floor < 0
            or type(state["pending"]) is not bool
        ):
            raise ValueError("invalid slot state")
        if state["pending"]:
            slot = "B" if slot == "A" else "A"
            self._select(slot, floor)
        return slot, floor

    def recover(self) -> Path:
        with _exclusive(self.root):
            return self.root / self._recover()[0]

    def install(
        self,
        manifest: bytes,
        signature: bytes,
        files: dict[str, bytes],
        health: Callable[[Path], bool],
    ) -> bool:
        """The health probe runs the candidate in isolation. A failed version stays burned."""
        with _exclusive(self.root):
            old, floor = self._recover()
            files = dict(files)
            version = verify(self.key, manifest, signature, files, target="rpi5", floor=floor)
            slot = "A" if old == "B" else "B"
            dest = self.root / slot
            if dest.is_symlink():
                raise ValueError("redirected slot")
            dest.mkdir(exist_ok=True)
            for child in dest.iterdir():
                child.unlink()
            for name, content in files.items():
                _commit(dest / name, content)

            def recheck() -> None:
                if any(
                    p.is_symlink() or not p.is_file() or p.stat().st_nlink != 1
                    for p in dest.iterdir()
                ):
                    raise ValueError("invalid staging file")
                verify(
                    self.key,
                    manifest,
                    signature,
                    {p.name: p.read_bytes() for p in dest.iterdir()},
                    target="rpi5",
                    floor=floor,
                )

            recheck()
            self._select(slot, version, True)
            ok = False
            try:
                if health(dest) is True:
                    recheck()
                    ok = True
            finally:
                self._select(slot if ok else old, version)
            return ok


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("target", choices=["cpuapp", "rpi5"])
    p.add_argument("public_key", type=Path)
    p.add_argument("bundle", type=Path)
    p.add_argument("--floor", type=int, required=True)
    a = p.parse_args()
    key = Ed25519PublicKey.from_public_bytes(a.public_key.read_bytes())
    if any(not f.is_file() or f.is_symlink() for f in a.bundle.iterdir()):
        p.error("plain files only")
    files = {f.name: f.read_bytes() for f in a.bundle.iterdir()}
    print(
        verify(
            key,
            files.pop("manifest.json"),
            files.pop("manifest.sig"),
            files,
            target=a.target,
            floor=a.floor,
        )
    )


if __name__ == "__main__":
    main()
