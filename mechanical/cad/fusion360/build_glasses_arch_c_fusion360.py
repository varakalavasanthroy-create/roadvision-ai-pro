"""Fusion 360 Scripts and Add-Ins entry point. Dimensions in mm."""

import json
from importlib import import_module
from pathlib import Path
from typing import Any


def run(context: Any) -> None:
    core = import_module("adsk.core")
    fusion = import_module("adsk.fusion")
    app = core.Application.get()
    app.documents.add(core.DocumentTypes.FusionDesignDocumentType)
    design = fusion.Design.cast(app.activeProduct)
    design.designType = fusion.DesignTypes.DirectDesignType
    manager = fusion.TemporaryBRepManager.get()

    def box(dim: list[float]) -> Any:
        x, y, z, a, b, c = dim
        center = core.Point3D.create((x + a / 2) / 10, (y + b / 2) / 10, (z + c / 2) / 10)
        return manager.createBox(
            core.OrientedBoundingBox3D.create(
                center,
                core.Vector3D.create(1, 0, 0),
                core.Vector3D.create(0, 1, 0),
                a / 10,
                b / 10,
                c / 10,
            )
        )

    data = json.loads((Path(__file__).resolve().parents[1] / "budget.json").read_text("utf8"))
    for part in data["parts"]["glasses"]:
        body = box(part["box"])
        for cut in part["cuts"]:
            if not manager.booleanOperation(
                body, box(cut), fusion.BooleanTypes.DifferenceBooleanType
            ):
                raise RuntimeError(part["name"])
        result = design.rootComponent.bRepBodies.add(body)
        result.name = part["name"]
    app.activeViewport.fit()
