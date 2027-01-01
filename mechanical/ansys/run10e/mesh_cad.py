"""Native Fluent watertight-meshing transfer of the SpaceClaim computational CAD."""

from __future__ import annotations

import argparse
import json
import traceback
from importlib import import_module
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import EXES, ROOT, sha, write


def main(geometry: Path, work: Path, air_regions: int, inflation: bool = False,
         topology: str = "mesher", prism_layers: int = 6, volume_fill: str | None = None) -> None:
    work.mkdir(parents=True, exist_ok=False)
    session = import_module("ansys.fluent.core").launch_fluent(
        product_version="26.1.0", fluent_path=str(EXES["fluent"]), mode="meshing",
        precision="double", processor_count=4 if topology == "mesher" else 2,
        ui_mode="no_gui", cwd=str(work), start_timeout=120,
    )
    metadata: dict[str, Any] = {"native_version": str(session.get_fluent_version().value),
                "geometry_sha256": sha(geometry), "geometry": geometry.relative_to(ROOT).as_posix(),
                "completed_tasks": [], "mesh_written": False, "topology_mode": topology}
    try:
        session.transcript.start(file_name=str(work / "meshing.log"), write_to_stdout=False)
        session.workflow.InitializeWorkflow(WorkflowType="Watertight Geometry")
        tasks = session.workflow.TaskObject

        def execute(name: str, arguments: dict[str, object] | None = None) -> None:
            task = tasks[name]
            if arguments:
                task.Arguments.set_state(arguments)
            write(work / "progress.json", {**metadata, "active_task": name})
            print("Executing", name, flush=True)
            task.Execute()
            metadata["completed_tasks"].append(name)
            write(work / "progress.json", metadata)

        execute("Import Geometry", {"FileName": str(geometry), "LengthUnit": "mm"})
        execute("Add Local Sizing")
        execute("Generate the Surface Mesh", {"CFDSurfaceMeshControls": {
            "MinSize": .12, "MaxSize": 8, "ScopeProximityTo": "faces"}})
        execute("Describe Geometry", {
            "SetupType": "The geometry consists of both fluid and solid regions and/or voids",
            "CappingRequired": "No", "InvokeShareTopology": "Yes" if topology == "mesher" else "No"})
        write(work / "workflow-state.json", session.workflow.get_state())
        names = tasks.get_object_names()
        if topology == "mesher" and "Apply Share Topology" in names:
            execute("Apply Share Topology")
        execute("Update Boundaries")
        execute("Create Regions", {"NumberOfFlowVolumes": air_regions})
        write(work / "region-state.json", tasks["Update Regions"].Arguments.get_state())
        execute("Update Regions")
        if inflation:
            layer = tasks["Add Boundary Layers"]
            write(work / "boundary-layer-defaults.json", layer.Arguments.get_state())
            before = set(tasks.get_object_names())
            layer.AddChildToTask()
            layer.InsertCompoundChildTask()
            inserted = set(tasks.get_object_names()) - before
            if len(inserted) != 1:
                raise ValueError(f"Expected one native prism control, found {sorted(inserted)}")
            child = inserted.pop()
            tasks[child].Arguments.update_dict({"BLControlName": child, "NumberOfLayers": prism_layers,
                                                "Rate": 1.15, "TransitionRatio": .5})
            execute("Add Boundary Layers")
            metadata["boundary_layer_control"] = {"name": child, "arguments": tasks[child].Arguments.get_state()}
            write(work / "boundary-layer-state.json", session.workflow.get_state())
        else:
            execute("Add Boundary Layers", {"AddChild": "no"})
        volume = tasks["Generate the Volume Mesh"]
        if volume_fill:
            volume.Arguments.update_dict({"VolumeFill": volume_fill})
        execute("Generate the Volume Mesh")
        session.tui.mesh.check_mesh()
        session.tui.file.write_mesh(str(work / "cad.msh.h5"))
        metadata["mesh_written"] = (work / "cad.msh.h5").exists()
        metadata["mesh_sha256"] = sha(work / "cad.msh.h5")
    except Exception:
        metadata["error"] = traceback.format_exc()
        print(metadata["error"], flush=True)
    finally:
        session.exit()
    metadata["transcript_sha256"] = sha(work / "meshing.log")
    write(work / "mesh-result.json", metadata)
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geometry", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--air-regions", type=int, required=True)
    parser.add_argument("--inflation", action="store_true")
    parser.add_argument("--topology", choices=("mesher", "spaceclaim", "nonconformal"), default="mesher")
    parser.add_argument("--prism-layers", type=int, default=6)
    parser.add_argument("--volume-fill")
    args = parser.parse_args()
    main(args.geometry.resolve(), args.work.resolve(), args.air_regions, args.inflation,
         args.topology, args.prism_layers, args.volume_fill)
