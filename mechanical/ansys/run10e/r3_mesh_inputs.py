"""Verify imported CFD boundary/interface connectivity before applying loads."""

from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np

from mechanical.ansys.run10e.common import write

EXTENTS = {"glasses": ((-.110, .110), (-.060, .210), (-.060, .060)),
           "pod": ((-.200, .315), (-.300, .500), (0., .250))}


def surfaces(session: Any, names: list[str]) -> dict[str, Any]:
    requests = import_module("ansys.fluent.core.fields.field_data.requests")
    return dict(session.fields.field_data.get_field_data(requests.SurfaceFieldDataRequest(
        surfaces=names, data_types=[requests.SurfaceDataType.Vertices])))


def split_outer(session: Any, product: str) -> dict[str, dict[str, Any]]:
    settings = session.settings
    walls = settings.setup.boundary_conditions.wall
    names = [name for name in walls.get_object_names() if name.startswith("air_region") and not name.endswith("-shadow")]
    if not names:
        raise ValueError("Imported mesh has no labeled air-region walls")
    limits = EXTENTS[product]
    for name, face in surfaces(session, names).items():
        vertices = face.vertices
        matches = sum(int(np.count_nonzero(np.abs(vertices[:, axis] - value) < 1e-6) >= 3)
                      for axis, pair in enumerate(limits) for value in pair)
        if matches >= 2 and np.count_nonzero(np.ptp(vertices, axis=0) > 1e-6) == 3:
            settings.mesh.modify_zones.sep_face_zone_angle(face_zone_name=name, angle=45, move_faces=True)

    result = {}
    names = [name for name in walls.get_object_names() if name.startswith("air_region") and not name.endswith("-shadow")]
    for name, face in surfaces(session, names).items():
        low, high = face.vertices.min(axis=0), face.vertices.max(axis=0)
        for axis, pair in enumerate(limits):
            for side, value in enumerate(pair):
                if abs(low[axis] - value) < 1e-6 and abs(high[axis] - value) < 1e-6:
                    result[name] = {"axis": axis, "side": side, "min_m": low.tolist(), "max_m": high.tolist()}
    if len({(p["axis"], p["side"]) for p in result.values()}) != 6:
        raise ValueError(f"Imported {product} mesh has incomplete labeled far-field planes: {result}")
    return result


def verify_interfaces(session: Any, work: Path, nonconformal: bool) -> None:
    settings = session.settings
    interfaces = settings.setup.mesh_interfaces
    if nonconformal:
        interfaces.enforce_coupled_wall_between_solids.set_state(True)
        interfaces.create(si_name="r3-coupled", all_bnd=True, mapped=False, coupled=True,
                          static=True, ignore_area_difference=False)
        names = interfaces.interface.get_object_names()
        if not names:
            raise ValueError("Fluent created no native non-conformal interfaces")
    walls = settings.setup.boundary_conditions.wall
    coupled = [name for name, wall in walls.get_state().items()
               if str(wall.get("thermal", {}).get("thermal_condition", "")).lower() == "coupled"]
    if not coupled:
        raise ValueError("No thermally coupled walls exist on the imported mesh")
    details = interfaces.interface.get_state()
    write(work / "native-interfaces.json", {"nonconformal_requested": nonconformal, "interface_settings": details,
                                            "coupled_walls": coupled})


def cluster_cad_radiation(models: Any) -> dict[str, Any]:
    """Use native cluster-to-cluster view factors on the dense full-CAD meshes."""
    models.s2s.viewfactor_settings.basis.set_state("cluster-to-cluster")
    clustering = models.s2s.clustering_settings.faces_per_cluster
    clustering.option.set_state("manual")
    clustering.global_faces_per_surface_cluster.set_state(100)
    return {"basis": models.s2s.viewfactor_settings.basis.get_state(), "clustering": clustering.get_state()}
