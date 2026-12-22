"""Conservative repository-side commercial license and provenance gate."""
import argparse
import re
from pathlib import Path

import yaml

BANNED = (
    "ultralytics", "yolov8", "yolov11", "segformer", "depth-anything-v2-base",
    "depth-anything-v2-large", "idd", "indus-ad", "bdd100k", "acdc", "seeingthroughfog",
    "nuscenes", "oxford-robotcar", "roadscapesqa", "agpl-3.0", "agpl",
    "cc-by-nc", "cc by nc", "non-commercial", "noncommercial", "research-only",
)
SCOPES = {"pod", "glasses", "protocol", "sim", "config", "datasets", "models"}
IGNORED = {".git", ".venv", "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache",
           "build", "dist", "node_modules"}
ARTIFACT_EXTENSIONS = {".onnx", ".hef", ".pt", ".pth", ".tflite", ".safetensors"}
KEYWORDS = {"dataset", "datasets", "model-card", "modelcard", "manifest", "model_card"}
APPROVAL_FIELDS = ("name", "license", "source", "commercial_rights_evidence")


def _regex(token: str) -> re.Pattern[str]:
    bits = re.split(r"[-_. ]+", token)
    term = r"[-_. ]*".join(re.escape(bit) for bit in bits)
    suffix = "" if token in {"yolov8", "yolov11", "segformer", "cc-by-nc", "cc by nc"} else (
        r"(?![a-z0-9])"
    )
    return re.compile(r"(?<![a-z0-9])" + term + suffix, re.IGNORECASE)


PATTERNS = {token: _regex(token) for token in BANNED}


def _manifest_errors(path: Path, content: str, approved: dict[str, str]) -> list[str]:
    try:
        data = yaml.safe_load(content)
    except yaml.YAMLError:
        return [f"{path}: manifest cannot be parsed"]
    if not isinstance(data, dict) or set(data) != {"artifacts"}:
        return [f"{path}: require a single artifacts list"]
    artifacts = data["artifacts"]
    if not isinstance(artifacts, list):
        return [f"{path}: require an artifacts list"]
    errors = []
    for index, entry in enumerate(artifacts):
        where = f"{path} artifact {index + 1}"
        if not isinstance(entry, dict) or any(
            not isinstance(entry.get(key), str) or not entry[key].strip()
            for key in APPROVAL_FIELDS
        ):
            errors.append(f"{where}: missing artifact provenance or rights evidence")
            continue
        expected = approved.get(entry["name"])
        if expected is None or (
            not expected.endswith("-required") and entry["license"] != expected
        ) or entry["license"].lower() in {"unknown", "unlicensed", "none"}:
            errors.append(f"{where}: artifact or license is outside the reviewed allowlist")
    return errors


def _approved(root: Path) -> dict[str, str]:
    data = yaml.safe_load((root / "config/approved_commercial_stack.yaml").read_text("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("approved"), dict):
        raise ValueError("invalid commercial stack configuration")
    return {
        k: v for k, v in data["approved"].items() if isinstance(k, str) and isinstance(v, str)
    }


def scan(root: Path) -> list[str]:
    errors: list[str] = []
    try:
        approved = _approved(root)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        return [f"commercial stack unavailable: {exc}"]
    pending = [root]
    while pending:
        folder = pending.pop()
        for path in sorted(folder.iterdir()):
            rel = path.relative_to(root)
            if path.name in IGNORED:
                continue
            scope = rel.parts[0] in SCOPES
            name = path.name.lower()
            manifest = any(term in name for term in KEYWORDS)
            dependency = name == "pyproject.toml" or name.startswith(("requirements", "constraints"))
            if path.is_symlink():
                if scope or manifest or dependency or path.is_dir():
                    errors.append(f"{rel}: symlink in scan scope")
                continue
            if path.is_dir():
                pending.append(path)
                continue
            if path.suffix.lower() in ARTIFACT_EXTENSIONS:
                errors.append(f"{rel}: binary model artifacts belong in the reviewed registry")
                continue
            if not (scope or manifest or dependency):
                continue
            try:
                content = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                errors.append(f"{rel}: cannot review file as UTF-8 text")
                continue
            found = {
                token for token, pattern in PATTERNS.items()
                if pattern.search(str(rel)) or pattern.search(content)
            }
            for token in sorted(found):
                errors.append(f"{rel}: restricted term {token}")
            structured = name.startswith(("dataset", "model", "artifact")) and (
                "manifest" in name or "card" in name
            )
            if structured:
                if path.suffix.lower() not in {".yaml", ".yml", ".json"}:
                    errors.append(f"{rel}: provide a structured YAML or JSON manifest")
                else:
                    errors.extend(_manifest_errors(rel, content, approved))
    return sorted(errors)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    errors = scan(args.root.resolve())
    for error in errors:
        print(error)
    print("Commercial License Firewall: FAIL" if errors else "Commercial License Firewall: PASS")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
