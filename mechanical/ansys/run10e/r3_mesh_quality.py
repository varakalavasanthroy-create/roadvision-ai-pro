"""Apply Fluent's native volume quality improvement to an isolated mesh copy."""

import argparse
import re
from importlib import import_module
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import EXES, ROOT, sha, write


def run(source: Path, work: Path) -> None:
    work.mkdir(parents=True, exist_ok=False)
    report: dict[str, Any] = {"source_local_only": source.relative_to(ROOT).as_posix(),
                              "source_sha256": sha(source), "orthogonal_limit_requested": .16,
                              "mesh_written": False}
    session = None
    log = work / "meshing.log"
    try:
        session = import_module("ansys.fluent.core").launch_fluent(
            product_version="26.1.0", fluent_path=str(EXES["fluent"]), mode="meshing",
            precision="double", processor_count=2, ui_mode="no_gui", cwd=str(work), start_timeout=120)
        report["native_version"] = session.get_fluent_version().value
        session.transcript.start(file_name=str(log), write_to_stdout=False)
        session.tui.file.read_mesh(str(source))
        session.tui.mesh.check_quality()
        result = session.meshing.ImproveVolumeMesh(QualityMethod="Orthogonal", CellQualityLimit=.16)
        report["native_improvement_exit"] = bool(result)
        session.tui.mesh.check_mesh()
        session.tui.mesh.check_quality()
        mesh = work / "cad.msh.h5"
        session.tui.file.write_mesh(str(mesh))
        report.update(mesh_written=mesh.is_file(), mesh_sha256=sha(mesh))
    except Exception as error:
        report["blocker"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        if session is not None:
            session.exit()
        if log.exists():
            report["transcript_sha256"] = sha(log)
            lines = log.read_text(errors="replace")
            report["reported_quality"] = [line.strip() for line in lines.splitlines()
                                          if re.search(r"min\S*.*orthogonal|orthogonal.*min\S*", line, re.I)]
        write(work / "quality-result.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    run(args.source.resolve(), args.work.resolve())
