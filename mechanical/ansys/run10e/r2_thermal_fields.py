"""Read native surface fields and locate conservative rear-ear/nose proxy maxima."""

import argparse
import json
import re
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np

from mechanical.ansys.run10e.common import EXES, ROOT, sha, write


def main(case: Path, work: Path, output: Path) -> None:
    work.mkdir(parents=True, exist_ok=False)
    study = json.loads(output.read_text())
    session = import_module("ansys.fluent.core").launch_fluent(
        product_version="26.1.0", fluent_path=str(EXES["fluent"]), precision="double",
        dimension=3, processor_count=2, ui_mode="no_gui", cwd=str(work), start_timeout=120,
    )
    try:
        session.transcript.start(file_name=str(work / "field-readback.log"), write_to_stdout=False)
        session.settings.file.read_case_data(file_name=str(case))
        session.tui.mesh.quality()
        requests = import_module("ansys.fluent.core.fields.field_data.requests")
        walls = session.settings.setup.boundary_conditions.wall.get_object_names()
        cad = bool(study.get("cad_interface"))
        air_regions = {"air_region_0"}
        if cad:
            proof = ROOT / study["work_local_only"] / "outer-walls.json"
            air_regions = {name.split(":")[0] for name in json.loads(proof.read_text())}
        names = [name for name in walls if any(name.startswith(f"{region}-tr90_") for region in air_regions)
                 and ("nose_pad_" in name or "curved_temple" in name) and not name.endswith("-shadow")]
        coordinates = session.fields.field_data.get_field_data(requests.SurfaceFieldDataRequest(
            surfaces=names, data_types=[requests.SurfaceDataType.Vertices, requests.SurfaceDataType.FacesConnectivity],
        ))
        fields = session.fields.field_data.get_field_data(requests.ScalarFieldDataRequest(
            surfaces=names, field_name="temperature", node_value=False, boundary_value=True,
        ))
        maxima: dict[str, Any] = {}
        for name in names:
            geo = coordinates[name]
            assert len(geo.connectivity) == len(fields[name])
            selected = [float(value)-273.15 for face, value in zip(geo.connectivity, fields[name], strict=True)
                        if (("nose_pad_proxy" in name) or
                            ("nose_pad_" in name and np.max(geo.vertices[face, 2]) <= -.010+1e-8) or
                            ("curved_temple" in name and np.min(geo.vertices[face, 1]) >= .120-1e-8))]
            if cad and not selected:
                continue
            assert selected and np.isfinite(selected).all()
            label = name.split("-tr90_", 1)[1].split(":", 1)[0] if cad else name
            previous = maxima.get(label, {"facets": 0, "maximum_c": -273.15})
            maxima[label] = {"facets": len(selected) + previous["facets"],
                             "maximum_c": max(max(selected), previous["maximum_c"])}
        assert len(maxima) in (3, 4)
        if cad and len(maxima) != 4:
            raise ValueError("Expected both exposed nose-pad undersides and both rear temples on the CAD mesh")
        upper = max(row["maximum_c"] for row in maxima.values())+.30
        study.update({
            "contact_selection": ("Rear temple facets at y >=120 mm and center brow underside nose proxy"
                                  if len(maxima) == 3 else "Rear temple facets at y >=120 mm and both TR90 pad undersides"),
            "contact_readback_c": maxima, "contact_proxy_upper_c": upper,
            "contact_proxy_limit_comparison_pass": bool(study["converged"] and upper <= study["skin_limit_c"]),
            "contact_readback_case_sha256": sha(case), "contact_readback_version": session.get_fluent_version().value,
        })
    finally:
        session.exit()
    log = work / "field-readback.log"
    quality = re.search(r"minimum orthogonal quality\s*=\s*([0-9.eE+-]+)", log.read_text(errors="replace"), re.I)
    if quality is not None:
        study["mesh_minimum_orthogonal_quality"] = float(quality[1])
        study["mesh_quality_above_0p15"] = float(quality[1]) > .15
    study["contact_readback_log_local_only"] = log.relative_to(ROOT).as_posix()
    study["contact_readback_log_sha256"] = sha(log)
    write(output, study)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("case", "work", "out"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    args = parser.parse_args()
    main(args.case.resolve(), args.work.resolve(), args.out.resolve())
