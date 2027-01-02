"""Offline R34 Hailo-8L intake. Run without arguments to inspect SDK availability.

Use --model GRAPH --pack FOLDER for preflight. --compile additionally requires
all the existing D4, reviewed recipe, pinned zoo, export and holdout inputs.
Never create a placeholder HEF or authorize data from a local manifest.
"""

from __future__ import annotations

import argparse
import json
import re
from importlib import import_module, metadata
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

from datasets.commercial.public_detection import _fields
from ml.training.synthetic import digest
from pod.bench.edge import allowed_path
from pod.perception.quantization_eval import validate_calibration_manifest, validate_fp32_onnx

BLOCKED = "BLOCKED_SDK_UNAVAILABLE"
PHYSICAL = "PHYSICAL_GATE_OPEN"
REFERENCE = 0.25
DEVICE = 0.20


def sdk_version() -> str | None:
    try:
        import_module("hailo_sdk_client")
        version = metadata.version("hailo-dataflow-compiler")
    except (ImportError, OSError, metadata.PackageNotFoundError):
        return None
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) or tuple(
        map(int, version.split("."))
    ) < (3, 34, 0):
        raise ValueError("require a released DFC 3.34.0 or later")
    return version


def deployment_config(graph_sha: str, coverage: dict[str, int]) -> dict[str, Any]:
    return dict(
        arch="hailo8l",
        precision="INT8",
        graph_sha256=graph_sha,
        coverage=coverage,
        reference_confidence=REFERENCE,
        device_confidence=DEVICE,
        confidence_offset=-0.05,
        physical=PHYSICAL,
        approval="REQUIRED_SEPARATE_D4_REVIEW",
    )


def preflight(model: Path, pack: Path) -> dict[str, Any]:
    allowed_path(model)
    graph_sha = validate_fp32_onnx(model)
    manifest, png = pack / "manifest.json", pack / "png"
    if pack.is_symlink() or manifest.is_symlink() or png.is_symlink():
        raise ValueError("linked calibration pack")
    data = json.loads(manifest.read_bytes(), object_pairs_hook=_fields)
    if data["graph_sha256"] != graph_sha:
        raise ValueError("unbound graph")
    rows = data["records"]
    real = [row for row in rows if row["source"] == "indian"]
    coverage = validate_calibration_manifest(real)
    names: set[str] = set()
    pixels: set[str] = set()
    for row in rows:
        name = row["file"]
        if (
            row["source"] not in ("indian", "glare", "fog")
            or not isinstance(name, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]+\.png", name)
            or name.casefold() in names
        ):
            raise ValueError("invalid or duplicate calibration path")
        names.add(name.casefold())
        photo = png / name
        if photo.is_symlink() or not photo.is_file():
            raise ValueError("regular calibration images required")
        raw = photo.read_bytes()
        if digest(raw) != row["sha256"]:
            raise ValueError("changed calibration digest")
        with Image.open(BytesIO(raw)) as image:
            if (image.format, image.mode, image.size) != ("PNG", "RGB", (640, 640)) or getattr(
                image, "is_animated", False
            ):
                raise ValueError("require single RGB 640x640 PNG")
            identity = digest(image.tobytes())
        if identity in pixels:
            raise ValueError("duplicate decoded calibration pixels")
        pixels.add(identity)
    if {p.name for p in png.iterdir()} != {r["file"] for r in rows}:
        raise ValueError("unlisted calibration files")
    cfg = deployment_config(graph_sha, coverage)
    cfg.update(
        real_images=len(real),
        records_sha256=digest(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()),
    )
    return cfg


def paired_screen(reference: dict[str, Any], device: dict[str, Any]) -> bool:
    """Same six-class holdout. No loss in hits or increase in false detections."""
    if (reference["confidence"], device["confidence"]) != (REFERENCE, DEVICE):
        raise ValueError("expected 0.25 FP32 and 0.20 INT8")
    return bool(
        len(reference["targets"]) == 6
        and all(reference["targets"])
        and len(reference["hits"]) == len(device["hits"]) == 6
        and reference["targets"] == device["targets"]
        and reference["classes"] == device["classes"]
        and all(
            t >= i >= f > 0
            for t, i, f in zip(reference["targets"], device["hits"], reference["hits"], strict=True)
        )
        and 0 <= device["extras"] <= reference["extras"]
        and 0 < device["mean_ms"] < 30
        and device["fps"] >= 25
    )


def run(a: argparse.Namespace) -> dict[str, Any]:
    if bool(a.model) != bool(a.pack):
        raise ValueError("supply both --model and --pack")
    config = preflight(a.model, a.pack) if a.model else None
    version = sdk_version()
    status = BLOCKED if version is None else "PREFLIGHT_ONLY" if config else "SDK_PRESENT"
    result: dict[str, Any] = dict(status=status, physical=PHYSICAL, dfc=version, config=config)
    if version is None or not a.compile:
        return result
    if not config or not a.zoo:
        raise ValueError("compilation requires reviewed graph, pack and Model Zoo")
    from scripts.hardware.compile_r34 import execute

    # The existing runner checks independent registry and approval hashes,
    # export parity, replay lineage and held-out device accuracy.
    verification = execute(a, deployment=config)
    result.update(status=PHYSICAL, verification=verification)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for key in (
        "model",
        "pack",
        "zoo",
        "recipe",
        "registry",
        "approval",
        "data",
        "export-report",
        "out",
    ):
        parser.add_argument("--" + key, type=Path)
    parser.add_argument("--heads", nargs=2)
    parser.add_argument("--pin")
    parser.add_argument("--compile", action="store_true")
    parser.set_defaults(check_inputs=False)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args), allow_nan=False))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
