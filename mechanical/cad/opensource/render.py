"""Compare native assembly meshes with a second, separated, per-material export."""

import json
import math
import shutil
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np
from numpy.typing import NDArray

from .mass_cog_budget_verifier import BUDGET, verify

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"


def volumes(file: Path, parts: int = 1) -> NDArray[np.float64]:
    raw = file.read_bytes()
    count = struct.unpack_from("<I", raw, 80)[0]
    if not count or len(raw) != 84 + 50 * count:
        raise ValueError("invalid binary STL")
    vectors = np.ndarray(
        (count, 3, 3), dtype="<f4", buffer=raw, offset=96, strides=(50, 12, 4)
    ).astype(float)
    # Each part in the exploded export is translated by 200 mm in Z.
    ids = np.rint(vectors[:, :, 2].mean(axis=1) / 200).astype(int)
    if np.any(ids < 0) or np.any(ids >= parts):
        raise ValueError("unexpected part offsets")
    vectors[:, :, 2] -= ids[:, None] * 200
    v = np.einsum("ij,ij->i", vectors[:, 0], np.cross(vectors[:, 1], vectors[:, 2])) / 6
    return np.bincount(ids, weights=v, minlength=parts).astype(float)


def main() -> None:
    exe = shutil.which("openscad.com") or shutil.which("openscad")
    if not exe:
        raise RuntimeError("OpenSCAD not found")
    OUT.mkdir(exist_ok=True)
    data = json.loads(BUDGET.read_text("utf8"))
    report: dict[str, Any] = {
        "binary": exe,
        "version": subprocess.run(
            [exe, "--version"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        ).stdout.strip(),
        "scope": "CSG volume and allocated payload masses. PHYSICAL_GATE_OPEN",
    }
    for key in ("glasses", "pod"):

        def export(dest: Path, *options: str, model: str = key) -> None:
            cmd = [
                str(exe),
                "-D",
                f'model="{model}"',
                *options,
                "-o",
                str(dest),
                str(HERE / "pod_and_glasses_parametric.scad"),
            ]
            subprocess.run(cmd, check=True, timeout=240)
            if not dest.stat().st_size:
                raise ValueError("empty export")

        mesh = OUT / (key + ".stl")
        export(mesh, "--export-format", "binstl")
        export(
            OUT / (key + ".png"),
            "--projection",
            "ortho",
            "--imgsize",
            "1600,1000",
            "--viewall",
            "--autocenter",
            "--render",
        )
        parts = data["parts"][key]
        with TemporaryDirectory() as d:
            separate = Path(d) / "parts.stl"
            export(separate, "--export-format", "binstl", "-D", "exploded=200")
            v = volumes(separate, len(parts))
        expected = [
            math.prod(p["box"][3:]) - sum(math.prod(b[3:]) for b in p["cuts"]) for p in parts
        ]
        if not np.allclose(v, expected, rtol=0.0002, atol=0.02):
            raise ValueError(f"volume mismatch {v} vs {expected}")
        reference = verify(data, key)
        mass = sum(g for _, g, _ in data["payloads"][key]) + sum(
            value * p["density"] / 1000 for value, p in zip(v, parts, strict=True)
        )
        if abs(mass - reference["mass_g"]) > 0.01:
            raise ValueError("mass mismatch")
        union = float(volumes(mesh)[0])
        report[key] = dict(
            analytical=reference,
            assembly_mm3=union,
            parts_mm3=float(v.sum()),
            overlap_mm3=float(v.sum() - union),
            mesh_plus_payload_g=mass,
            volume_by_part_mm3=dict(zip([p["name"] for p in parts], v.tolist(), strict=True)),
            outputs=[key + ".stl", key + ".png"],
        )
        print(key, mass, union, v.sum())
    report["status"] = "NATIVE_SOLVER_PASS"
    (OUT / "openscad_report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", "utf8", newline="\n"
    )


if __name__ == "__main__":
    main()
