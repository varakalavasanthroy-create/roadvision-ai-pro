"""Build Run 9B CAD in licensed SpaceClaim, within the owned legacy CAD folder.

The native kernel supplies volumes, centroids, bounds and STEP geometry.
Material densities and lumped electronic payloads remain explicit assumptions.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import shutil
import subprocess
from itertools import product
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
BUDGET = ROOT.parent / "budget.json"
EXE = Path(r"C:\Program Files\ANSYS Inc\v261\scdm\SpaceClaim.exe")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def revised_design() -> dict[str, Any]:
    """Add thermal breaks and retention steel without changing the common budget."""
    data: dict[str, Any] = copy.deepcopy(json.loads(BUDGET.read_text("utf8")))
    for center in (-5.0, 5.0):
        for label, box in (
            ("nose pad", [center - 2.5, 0, -10, 5, 11, 1]),
            ("nose thermal break", [center - .25, 0, -9, .5, .5, 9]),
        ):
            data["parts"]["glasses"].append({
                "name": f"TR90 {label} {center:g}", "density": 1.01, "box": box, "cuts": [],
            })
    plate = [88, 26, 4, 24, 32, 4]
    for part in data["parts"]["pod"]:
        if part["name"] == "Pod enclosure":
            part["cuts"].append(plate)
        if part["name"] == "Independent tether lug":
            part["box"] = [89, 38, 0, 23, 17, 4]
            part["density"] = 7.9
            part["name"] = "304 stainless independent tether lug"
    data["parts"]["pod"].append({
        "name": "304 stainless embedded load spreader", "density": 7.9,
        "box": plate, "cuts": [],
    })
    return data


def reference_volume_centroid(part: dict[str, Any]) -> tuple[float, list[float]]:
    """Independent exact box CSG integral, including overlapping cutouts once."""
    box, cuts = part["box"], part["cuts"]
    axes = [sorted({box[a], box[a] + box[a + 3], *[
        max(box[a], min(box[a] + box[a + 3], v))
        for cut in cuts for v in (cut[a], cut[a] + cut[a + 3])
    ]}) for a in range(3)]
    volume, moments = 0.0, [0.0, 0.0, 0.0]
    for spans in product(*[list(zip(axis, axis[1:], strict=False)) for axis in axes]):
        center = [(a + b) / 2 for a, b in spans]
        if any(all(cut[a] < center[a] < cut[a] + cut[a + 3] for a in range(3)) for cut in cuts):
            continue
        dv = math.prod(b - a for a, b in spans)
        volume += dv
        for axis in range(3):
            moments[axis] += dv * center[axis]
    return volume, [m / volume for m in moments]


# IronPython is supplied by SpaceClaim. This text is executed only by the native application.
NATIVE_SCRIPT = r'''# Python Script, API Version = V261
import json
import os
import traceback
from System import Array
from System.Collections.Generic import List
from SpaceClaim.Api.V261 import DesignBody, Window, WindowExportFormat
from SpaceClaim.Api.V261.Modeler import Body
from SpaceClaim.Api.V261.Geometry import Point, Direction, Frame, Plane, Profile, CurveSegment, ITrimmedCurve, Matrix

work = __WORK__
result = {"status": "NATIVE_SOLVER_FAIL", "products": {}}

def block(dim):
    x, y, z, a, b, c = [float(v) / 1000 for v in dim]
    points = [Point.Create(x, y, z), Point.Create(x+a, y, z),
              Point.Create(x+a, y+b, z), Point.Create(x, y+b, z)]
    curves = List[ITrimmedCurve]()
    for n in range(4):
        curves.Add(CurveSegment.Create(points[n], points[(n+1) % 4]))
    plane = Plane.Create(Frame.Create(points[0], Direction.DirX, Direction.DirY))
    return Body.ExtrudeProfile(Profile(plane, curves), c)

try:
    data = json.load(open(os.path.join(work, 'design-input.json')))
    for name in ['glasses', 'pod']:
        ClearAll()
        rows = []
        for part in data['parts'][name]:
            shape = block(part['box'])
            for cut in part['cuts']:
                shape.Subtract(Array[Body]([block(cut)]))
            body = DesignBody.Create(GetRootPart(), part['name'], shape)
            cog = body.MassProperties.PrincipleAxes.Origin
            box = body.Shape.GetBoundingBox(Matrix.Identity, True)
            rows.append({'name': part['name'], 'volume_mm3': body.Shape.Volume * 1e9,
                         'centroid_mm': [cog.X * 1000, cog.Y * 1000, cog.Z * 1000],
                         'min_mm': [box.MinCorner.X*1000, box.MinCorner.Y*1000, box.MinCorner.Z*1000],
                         'max_mm': [box.MaxCorner.X*1000, box.MaxCorner.Y*1000, box.MaxCorner.Z*1000],
                         'relative_mass_property_error': body.MassProperties.RelativeAccuracy})
        step = os.path.join(work, 'spaceclaim_' + name + '.step')
        saved = DocumentSave.Execute(step, ExportOptions.Create())
        if not saved.Success or not os.path.exists(step):
            raise RuntimeError('Native STEP export failed: ' + name)
        views = {}
        lower = [min(row['min_mm'][i] for row in rows) for i in range(3)]
        upper = [max(row['max_mm'][i] for row in rows) for i in range(3)]
        center = Point.Create(*[(a+b)/2000 for a, b in zip(lower, upper)])
        size = max(b-a for a, b in zip(lower, upper)) / 1000 * 1.3
        for label, u, v in [('front', Direction.DirX, Direction.DirZ),
                            ('top', Direction.DirX, Direction.DirY),
                            ('right', Direction.DirY, Direction.DirZ)]:
            try:
                Window.ActiveWindow.SetProjection(Frame.Create(center, u, v), size)
                image = os.path.join(work, 'spaceclaim_' + name + '_' + label + '.png')
                Window.ActiveWindow.Export(WindowExportFormat.Png, image)
                views[label] = os.path.basename(image)
            except Exception:
                views[label] = {'error': traceback.format_exc()}
        result['products'][name] = {'parts': rows, 'step': os.path.basename(step), 'views': views}
    result['status'] = 'NATIVE_SOLVER_PASS'
except Exception:
    result['error'] = traceback.format_exc()
finally:
    with open(os.path.join(work, 'native-result.json'), 'w') as handle:
        handle.write(json.dumps(result, indent=2))
'''


def summarize(work: Path, executable: Path, exit_code: int) -> dict[str, Any]:
    raw = json.loads((work / "native-result.json").read_text("utf8"))
    if exit_code or raw["status"] != "NATIVE_SOLVER_PASS":
        raise RuntimeError(f"SpaceClaim failed: {raw}")
    version = json.loads((work / "version.json").read_text("utf-8-sig"))
    data = json.loads((work / "design-input.json").read_text("utf8"))
    outputs = ROOT / "outputs"
    products = {}
    for name, native in raw["products"].items():
        geometry_mass, moment_y, max_error = 0.0, 0.0, 0.0
        for row, part in zip(native["parts"], data["parts"][name], strict=True):
            volume, centroid = reference_volume_centroid(part)
            error = abs(row["volume_mm3"] - volume) / volume
            max_error = max(max_error, error)
            if error > 1e-8 or any(abs(a - b) > 1e-6 for a, b in zip(row["centroid_mm"], centroid, strict=True)):
                raise ValueError(f"Native volume or centroid disagrees with independent CSG: {part['name']}")
            mass = row["volume_mm3"] * part["density"] / 1000
            row["density_g_cm3"], row["mass_g"] = part["density"], mass
            geometry_mass += mass
            moment_y += mass * row["centroid_mm"][1]
        payload_mass = sum(row[1] for row in data["payloads"][name])
        moment_y += sum(row[1] * row[2] for row in data["payloads"][name])
        mass = geometry_mass + payload_mass
        cog_y = moment_y / mass
        extent = [max(p["max_mm"][a] for p in native["parts"])
                  - min(p["min_mm"][a] for p in native["parts"]) for a in range(3)]
        step = work / native["step"]
        if not 0 < step.stat().st_size < 10_000_000:
            raise ValueError("Compact STEP must be strictly below 10 MB")
        shutil.copyfile(step, outputs / step.name)
        for view in native["views"].values():
            if isinstance(view, str):
                path = work / view
                if not path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
                    raise ValueError("Invalid native PNG export")
                shutil.copyfile(path, outputs / path.name)
        rear = cog_y / 140 if name == "glasses" else None
        passed = mass <= (44 if name == "glasses" else 340)
        if name == "glasses":
            passed = passed and rear is not None and .5 <= rear <= .55
        else:
            passed = passed and all(a <= b + 1e-6 for a, b in zip(extent, [115, 68, 42], strict=True))
        products[name] = {
            **native, "native_geometry_mass_g": geometry_mass, "lumped_payload_mass_g": payload_mass,
            "total_mass_g": mass, "cog_y_mm": cog_y, "rear_fraction": rear,
            "bounding_box_mm": extent, "mass_and_balance_or_envelope_pass": passed,
            "independent_csg_volume_max_relative_error": max_error,
            "step_bytes": step.stat().st_size,
            "openscad_reference_mass_g": 38.505 if name == "glasses" else 302.829,
            "mass_delta_from_openscad_reference_g": mass - (38.505 if name == "glasses" else 302.829),
        }
    report = {
        "schema_version": 1, "status": "NATIVE_SOLVER_PASS",
        "software_version": (f"ANSYS SpaceClaim {version['ProductVersion']} / "
                             f"file {version['FileVersion']} / API V261"),
        "requirements_status": "PASS_MASS_BALANCE_ENVELOPE" if all(
            p["mass_and_balance_or_envelope_pass"] for p in products.values()) else "FAIL_DESIGN_TARGET",
        "native_run_attempted": True, "exit_code": exit_code, "products": products,
        "replaces": "Fusion 360 by explicit user instruction; legacy folder retained for ownership",
        "radome": {"wall_mm": 2.0, "hfss_optimized": False,
                   "reason": "No native HFSS optimum available; baseline ASA wall retained"},
        "changes": [
            "Two 5x11x1 mm TR90 nose pads on 0.5x0.5x9 mm thermal breaks at x=+/-5 mm, y=0..0.5 mm",
            "Stainless 23x17x4 mm independent lug with 7x9 mm opening: net section 64 mm2",
            "24x32x4 mm stainless load spreader embedded in the floor; overlapping polymer removed once",
        ],
        "physical_gates": {k: "PHYSICAL_GATE_OPEN" for k in ("hardware", "EMC", "optical_lab", "BIS_WPC")},
        "limitations": [
            "Geometry-derived mass uses assigned densities and budget payloads, not measured installed mass.",
            "Longitudinal CoG only: payload x/z coordinates are unspecified in the shared budget.",
            "CFD and FEA use simplified analysis geometries; product CAD is not a certified solver mesh.",
            "Payload clearances, thermal-break handling strength, sealing and gasket compression need qualification.",
            "Ideal bonded MAPDL insert and tether are not a joint, fatigue, slack or pull-out qualification.",
        ],
        "native_work_local_only": work.relative_to(ROOT.parents[2]).as_posix(),
        "input_sha256": {"budget.json": digest(BUDGET), "run9b_spaceclaim.py": digest(work / "driver_at_launch.py"),
                         "native_script.py": digest(work / "native_script.py"),
                         "design-input.json": digest(work / "design-input.json")},
        "transcript_sha256": digest(work / "launch.log"), "executable": str(executable),
    }
    artifacts = [p for p in outputs.glob("spaceclaim_*.*") if p.suffix in {".step", ".png"}
                 and "probe" not in p.name]
    report["artifacts_sha256"] = {p.name: digest(p) for p in artifacts}
    (outputs / "spaceclaim_mass_cog_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    return report


def run(work: Path, executable: Path) -> None:
    work.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(Path(__file__), work / "driver_at_launch.py")
    escaped = str(executable).replace("'", "''")
    version = subprocess.check_output([
        "powershell", "-NoProfile", "-Command",
        f"(Get-Item -LiteralPath '{escaped}').VersionInfo | "
        "Select-Object ProductVersion,FileVersion | ConvertTo-Json",
    ], text=True)
    (work / "version.json").write_text(version, encoding="utf8")
    (work / "design-input.json").write_text(json.dumps(revised_design(), indent=2), encoding="utf8")
    script = NATIVE_SCRIPT.replace("__WORK__", repr(str(work)))
    (work / "native_script.py").write_text(script, encoding="utf8")
    command = [str(executable), "/Headless=True", "/Splash=False", "/Welcome=False",
               f"/RunScript={work / 'native_script.py'}", "/ScriptAPI=261", "/ExitAfterScript=True"]
    with (work / "launch.log").open("w", encoding="utf8") as log:
        result = subprocess.run(command, cwd=work, stdout=log, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    report = summarize(work, executable, result.returncode)
    print(json.dumps({k: {f: p[f] for f in ("total_mass_g", "cog_y_mm", "bounding_box_mm")}
                      for k, p in report["products"].items()}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--exe", type=Path, default=EXE)
    args = parser.parse_args()
    run(args.work.resolve(), args.exe.resolve())
