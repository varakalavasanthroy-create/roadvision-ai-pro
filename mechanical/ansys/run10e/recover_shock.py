"""Recover pod shock screening from the preserved successful +X input set.

Concurrent solution phases changed ESAV caches. Preserve failed attempts and
use an independent, hash-verified basis for serial case execution.
"""

from __future__ import annotations

import argparse
import json
import shutil
import stat
from pathlib import Path

from mechanical.ansys.run10e import dynamics
from mechanical.ansys.run10e.common import ROOT, sha, write
from mechanical.ansys.run10e.post_screening import post


def snapshot(source: Path, target: Path, prefix: str, frequencies: Path) -> None:
    target.mkdir(parents=True, exist_ok=False)
    hashes = {}
    for ext in ("mode", "full", "emat", "esav", "mlv"):
        original = source / f"{prefix}.{ext}"
        expected = sha(original)
        destination = target / f"modal.{ext}"
        shutil.copy2(original, destination)
        assert sha(destination) == expected == sha(original), original
        hashes[destination.name] = expected
        print("SNAPSHOT_VERIFIED", destination.name, flush=True)
    for original in (source / "rvmodal.db", frequencies):
        shutil.copy2(original, target / original.name)
        assert sha(target / original.name) == sha(original)
        hashes[original.name] = sha(original)
    write(target / "basis.sha256.json", {"source_local_only": source.relative_to(ROOT).as_posix(),
                                        "source_prefix": prefix, "files": hashes,
                                        "reason": "Independent preserved input set; concurrent ESAV-cache failure retained separately"})


def run_serial(base: Path, modal: Path, work: Path, baseline: Path, basis: Path) -> None:
    import csv
    manifest = json.loads((basis / "basis.sha256.json").read_text())
    for name in manifest["files"]:
        # The Windows Fortran runtime requires writable file handles even when
        # MODDIR uses linked modal data. Isolation plus end-to-end hashes guards it.
        (basis / name).chmod(stat.S_IREAD | stat.S_IWRITE)
    work.mkdir(parents=True, exist_ok=False)
    with (basis / "frequencies.csv").open(newline="") as stream:
        frequencies = [float(row["frequency_hz"]) for row in csv.DictReader(stream)]
    keep = next(i+1 for i, frequency in enumerate(frequencies) if frequency >= 2000)
    for axis in range(3):
        for sign in (1, -1):
            dynamics.shock(work, axis, sign, keep, frequencies[keep-1], basis)
    for name, expected in manifest["files"].items():
        assert sha(basis / name) == expected, f"Protected native basis changed: {name}"
    write(work / "protected-basis.json", {"basis_local_only": basis.relative_to(ROOT).as_posix(),
                                           "all_source_hashes_unchanged": True, "files": manifest["files"],
                                           "protection": "Independent serial input set with verified hashes; native runtime requires writable handles"})
    post(base, modal, baseline, "pod", False, work)


def main(base: Path, modal: Path, work: Path, baseline: Path, existing: Path | None = None) -> None:
    source = modal / "shock_x_p"
    prior = json.loads((source / "result.json").read_text())
    assert prior["clean_native_exit"] and prior["error_count"] == 0
    basis = existing or work.with_name(work.name+"_basis")
    if existing is None:
        snapshot(source, basis, "shock_x_p", modal / "frequencies.csv")
    run_serial(base, modal, work, baseline, basis)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "modal", "work", "baseline"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--existing-basis", type=Path)
    args = parser.parse_args()
    main(args.base.resolve(), args.modal.resolve(), args.work.resolve(), args.baseline.resolve(),
         args.existing_basis.resolve() if args.existing_basis else None)
