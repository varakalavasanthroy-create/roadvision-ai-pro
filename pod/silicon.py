"""Read the JSON subset of YAML used by both Python and base MATLAB."""

import json
from pathlib import Path
from typing import Any

CONFIG = Path(__file__).resolve().parents[1] / "config/silicon_datasheet_baselines.yaml"
BASELINES: dict[str, dict[str, Any]] = json.loads(CONFIG.read_text("utf8"))
