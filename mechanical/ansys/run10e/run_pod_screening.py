"""Run corrected pod screening phases after native model preparation completes."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from mechanical.ansys.run10e import dynamics
from mechanical.ansys.run10e.recover_shock import run_serial, snapshot


def main(base: Path, modal: Path, thermal: Path, baseline: Path) -> None:
    deadline = time.monotonic()+10800
    while not (base / "static-screen.json").exists():
        for job in ("prepare", "static"):
            path = base / f"{job}.json"
            if path.exists():
                assert json.loads(path.read_text())["clean_native_exit"], f"Native {job} failed"
        assert time.monotonic() < deadline, "Native static preparation has not completed"
        time.sleep(5)
    dynamics.thermal(base, thermal, "pod")
    dynamics.static_fields(base, thermal, baseline)
    dynamics.modal(base, modal, 60)
    basis = modal / "isolated-shock-basis"
    snapshot(modal, basis, "modal", modal / "frequencies.csv")
    # Execute phases serially: concurrent cache users caused a corrupt ESAV copy.
    dynamics.fields(modal, base, 60)
    dynamics.main(base, modal, 60, "psd", 4)
    run_serial(base, modal, modal / "serial-shock", baseline, basis)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("base", "modal", "thermal", "baseline"):
        parser.add_argument(f"--{key}", required=True, type=Path)
    args = parser.parse_args()
    main(args.base.resolve(), args.modal.resolve(), args.thermal.resolve(), args.baseline.resolve())
