"""Read and inspect the actual native CAD volume mesh before assigning physics."""

from __future__ import annotations

import argparse
from importlib import import_module
from pathlib import Path

from mechanical.ansys.run10e.common import EXES, sha, write


def main(mesh: Path, work: Path) -> None:
    work.mkdir(parents=True, exist_ok=False)
    session = import_module("ansys.fluent.core").launch_fluent(
        product_version="26.1.0", fluent_path=str(EXES["fluent"]), precision="double",
        dimension=3, processor_count=2, ui_mode="no_gui", cwd=str(work),
    )
    try:
        session.transcript.start(file_name=str(work / "inspect.log"), write_to_stdout=False)
        version = session.get_fluent_version().value
        session.settings.file.read_mesh(file_name=str(mesh))
        session.settings.mesh.check()
        write(work / "zones.json", {
            "native_version": version, "mesh_sha256": sha(mesh),
            "cell_zones": session.settings.setup.cell_zone_conditions.get_state(),
            "boundaries": session.settings.setup.boundary_conditions.get_state(),
            "mesh_settings": session.settings.mesh.get_state(),
        })
    finally:
        session.exit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mesh", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    main(args.mesh.resolve(), args.work.resolve())
