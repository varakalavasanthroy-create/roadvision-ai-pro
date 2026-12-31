"""Fetch pinned code and Small weights only, outside the checkout."""

import json
import subprocess
import sys
import urllib.request
from pathlib import Path


def fetch(root: Path) -> None:
    root = root.resolve()
    repo = Path(__file__).resolve().parents[2]
    if root.is_relative_to(repo):
        raise ValueError("choose an external dependency directory")
    root.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((repo / "DATA_PROVENANCE_MANIFEST_LANE_DEPTH.json").read_text())
    names = {
        "cfzd/Ultra-Fast-Lane-Detection",
        "Turoad/lanedet",
        "lucastabelini/LaneATT",
        "roboflow/trackers",
        "hailo-ai/hailo_model_zoo",
    }
    for row in manifest["sources"]:
        name = row["name"]
        revision = row["revision"]
        if name in names and row["disposition"] == "CODE_ONLY":
            folder = root / name.split("/")[1]
            subprocess.run(["git", "init", folder], check=True)
            subprocess.run(
                ["git", "fetch", "--depth=1", "https://github.com/" + name + ".git", revision],
                cwd=folder,
                check=True,
            )
            branch = ["-b", "v2.x"] if name.startswith("hailo-ai/") else ["--detach"]
            subprocess.run(["git", "checkout", *branch, revision], cwd=folder, check=True)
        elif (
            name == "depth-anything/Depth-Anything-V2-Small-hf"
            and row["disposition"] == "RELATIVE_ONLY"
        ):
            target = root / "depthsmall"
            target.mkdir()
            for filename in ("config.json", "model.safetensors", "preprocessor_config.json"):
                urllib.request.urlretrieve(
                    f"https://huggingface.co/{name}/resolve/{revision}/{filename}",
                    target / filename,
                )


if __name__ == "__main__":
    fetch(Path(sys.argv[1]))
