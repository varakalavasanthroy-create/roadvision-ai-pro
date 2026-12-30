"""Static commercial-source checks. Release evidence is reviewed separately."""

import argparse
import json
import re
import tomllib
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import yaml

SELF = Path(__file__).resolve()
POLICY = "config/approved_commercial_stack.yaml"
SKIP = {".git", ".venv", "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache",
        "build", "dist", "node_modules"}
EXTENSIONS = {
    ".py", ".ipynb", ".c", ".h", ".cpp", ".cc", ".hpp", ".cmake", ".conf", ".kconfig",
    ".sql", ".r", ".scala", ".bat", ".cmd", ".psm1", ".bash", ".zsh", ".jsonl", ".ndjson",
    ".csv", ".m", ".ps1", ".js", ".ts", ".toml", ".lock", ".yaml", ".yml", ".json", ".sh", ".ini", ".mk", ".in", ".txt",
}
BINARY = {".onnx", ".hef", ".pt", ".pth", ".tflite", ".safetensors"}
SHIPPING = ("pod/", "glasses/", "firmware/", "deployment/prod/", "models/commercial/")
TRAINING = ("datasets/commercial/", "models/commercial/", "pod/perception/", "deployment/prod/")
RADIO = ("pod/transport/", "protocol/", "glasses/", "firmware/", "deployment/prod/")
SANDBOX = "datasets/rnd_sandbox/"
DATASETS = { "proprietary consented Indian dataset", "CARLA-synthetic"}
DIGEST = re.compile(r"[a-fA-F0-9]{64}")
PRAGMA = re.compile(r"#\s*(?:license-)?firewall:\s*ignore[ =]+((?:[A-Z]+-\d{3}[,\s]*)+)$")
RULES = {
    "IP-001": r"ultralytics|yolo[-_. ]?v?(?:26|1[012]|[589])(?!\d)",
    "IP-002": r"seg[-_ ]?former|(?:nv[._ -]?labs[/_. -]+)?mit[_. -]?(?:b[0-5]|encoders?)(?![a-z0-9])",
    "IP-003": r"depth[-_. /]*anything[-_. /]*v2[-_. /]*(?:base|large|giant|vit[bgl])",
    "IP-004": r"rf[-_. ]*detr[-_. /]*(?:2xl|xl)",
    "IP-005": r"tensor[-_. ]?rt",
    "IP-006": (
        r"(?:idd|indus[-_ .]?ad|bdd100k|acdc|seeing[-_ .]?through[-_ .]?fog|nu[-_ .]?scenes"
        r"|oxford[-_ .]?robotcar|roadscapesqa|cityscapes|kitti|mapillary)(?![a-z0-9])"
        r"|cc[-_ .]?by[-_ .]?nc|non[-_ ]?commercial|research[-_ ]?only"
    ),
    "IP-008": r"(?:a|l)?gpl(?:v?\d+)?(?![a-z])",
    "IP-011": r"rdd[-_ .]?2022|n[-_ .]?rdd[-_ .]?2024|27c8pwsd6v|21431547(?:\.zip)?",
    "IP-012": r"datasets[/\\]+rnd_sandbox(?![a-z0-9])",
}
PATTERNS = {k: re.compile(r"(?<![a-z0-9])(?:" + v + ")", re.I) for k, v in RULES.items()}


def _flag(keys: str, value: str = "true|yes|on|1|y") -> re.Pattern[str]:
    return re.compile(
        rf"""(?<![a-z0-9_])(?:config_)?(?:{keys})["']?\s*[:=]\s*["']?(?:{value})(?!\w)""", re.I
    )


AUDIO = _flag("record_cabin_audio|raw_cabin_audio")
UNSIGNED = _flag(r"(?:allow_)?unsigned_ota|ota_allow_unsigned|ota_unsigned"
                 r"|allow_unsigned_(?:updates?|firmware)"
                 r"|disable_signature_verification|skip_signature_verification")
UNVERIFIED = _flag(r"(?:ota_)?(?:verify_signatures?|signature_verification(?:_enabled)?"
                   r"|verify_firmware_signature|signature_check|signed_updates?|ota_signed"
                   r"|require_signed_ota|verify_ota_signature|require_signature|signed_ota)",
                   "false|no|off|0|n")
DFS = _flag("dfs_enable[d]?|enable_dfs")
CHANNEL = re.compile(r"""(?:channels?|channel_5ghz)["']?\s*[:=]\s*(\[[^\]]*\]|["']?\d+)""", re.I)
MHZ = re.compile(r"(?<![\d.])([56]\d{3}(?:\.\d+)?)(?!\d|\s*(?:K|ms|rpm)\b)", re.I)
GHZ = re.compile(r"""(?:ghz["']?\s*[:=]\s*["']?([56]\.\d+)|\b([56]\.\d+)\s*ghz)""", re.I)
WIDTH = re.compile(r"""(?:bandwidth|channel_width)(?:_mhz)?["']?\s*[:=]\s*["']?(\d+)""", re.I)
BAND6 = re.compile(r"""(?:["']?(?:band|wifi_band)["']?\s*[:=]\s*["']?6\s*ghz|"""
                   r"""(?:enable_6ghz|wifi_6ghz)["']?\s*[:=]\s*(?:true|1|yes|y)\b)""", re.I)


# Only these inert research indexes, the ingestion guard and the checked policy
# describe quarantine. A loader or training script in any other folder is scanned.
RECORDS = {POLICY, "research/manifest/evidence_register_v2.json",
           "research/analysis/corpus_coverage_report.json", "research/scripts/ingest_drive_paper_folder.py"}
PATTERNS["IP-011"] = re.compile(RULES["IP-011"], re.I)


def commercial(path: str) -> bool:
    return path not in RECORDS and not path.startswith((SANDBOX, "tests/", "docs/"))


def _source_rules(path: str) -> set[str]:
    rules = {"IP-001", "IP-002", "IP-003", "IP-004", "DP-005", "SEC-001"}
    if not path.startswith(SANDBOX):
        rules.add("IP-006")
    if path.startswith(SHIPPING):
        rules.add("IP-005")
    if path.startswith((*SHIPPING, "protocol/", "datasets/commercial/")):
        rules.add("IP-008")
    if commercial(path):
        rules.add("IP-011")
    if not path.startswith((SANDBOX, "tests/")):
        rules.add("IP-012")
    if path.startswith(RADIO) or (path.startswith(("config/", "pod/")) and any(
        term in path for term in ("radio", "transport", "wifi", "wireless")
    )):
        rules.update(("RF-002", "RF-003"))
    return rules


def _blocked_band(line: str) -> bool:
    # Comparisons in the runtime occupied-band guard are prohibitions, not settings.
    settings = re.sub(r">=\s*5925\b\s+and\s+center_mhz\s*-\s*half\s*<=\s*6425\b", "", line)
    if BAND6.search(settings):
        return True
    width = WIDTH.search(settings)
    half = float(width[1]) / 2 if width else 0.0
    centers = [float(f) for f in MHZ.findall(settings)]
    centers.extend(float(a or b) * 1000 for a, b in GHZ.findall(settings))
    return any(center + half >= 5925 and center - half <= 6425 for center in centers)


def _matches(line: str, rules: set[str]) -> set[str]:
    line = re.sub(r"^\s*#\s*define\s+(\w+)\s+", r"\1=", line)
    hits = {key for key, pattern in PATTERNS.items() if key in rules and pattern.search(line)}
    if AUDIO.search(line):
        hits.add("DP-005")
    if UNSIGNED.search(line) or UNVERIFIED.search(line):
        hits.add("SEC-001")
    if "RF-002" in rules:
        if _blocked_band(line):
            hits.add("RF-002")
        if DFS.search(line) or any(
            52 <= int(n) <= 144 for values in CHANNEL.findall(line)
            for n in re.findall(r"\d+", values)
        ):
            hits.add("RF-003")
    return hits


def _source_errors(path: str, content: str) -> list[str]:
    rules = _source_rules(path)
    if path in {"research/scripts/ingest_drive_paper_folder.py","research/analysis/corpus_coverage_report.json"}:
        # The publication title is independent of the corresponding restricted training dataset.
        content = content.replace("Seeing_Through_Fog_Without_Seeing_Fog_Deep_Multimodal_Sensor_Fusion_in_Unseen_Adverse_Weather.pdf","paper.pdf")
        content = content.replace("quarantine only in datasets/rnd_sandbox/rdd2022/","quarantine only")
    errors = [f"{path}: {code} restricted path" for code in _matches(path, rules)]
    for number, line in enumerate(content.splitlines(), start=1):
        hits = _matches(line, rules)
        if path.startswith("tests/") and (pragma := PRAGMA.search(line)):
            hits.difference_update(re.findall(r"[A-Z]+-\d{3}", pragma[1]))
        for code in hits:
            errors.append(f"{path}:{number}: {code} restricted reference or configuration")
    # Inspect actual scalar values and channel lists as well as individual source lines.
    # This covers multiline configurations and escaped JSON field names.
    if not path.startswith("tests/") and path.endswith((".json", ".yaml", ".yml", ".toml")):
        try:
            if path.endswith(".toml"):
                config = tomllib.loads(content)
            elif path.endswith(".json"):
                config = json.loads(content)
            else:
                config = yaml.safe_load(content)
        except (ValueError, yaml.YAMLError):
            errors.append(f"{path}: cannot parse configuration")
        else:
            for rule in _config_hits(config, rules, set()):
                if not any(f": {rule} " in e for e in errors):
                    errors.append(f"{path}: {rule} restricted configuration")
    return errors


def _config_hits(data: object, rules: set[str], seen: set[int]) -> set[str]:
    if isinstance(data, (str, int)) and "IP-011" in rules and PATTERNS["IP-011"].search(str(data)):
        return {"IP-011"}
    if not isinstance(data, (dict, list)) or id(data) in seen:
        return set()
    seen.add(id(data))
    hits = set()
    if isinstance(data, dict):
        flat = {str(key): value for key, value in data.items()
                if not isinstance(value, (dict, list))}
        for key, value in data.items():
            if isinstance(value, list) and str(key).lower().endswith("channels"):
                flat[str(key)] = [v for v in value if isinstance(v, (str, int))]
        hits.update(_matches(json.dumps(flat, default=str), rules))
        children = [*data.keys(), *data.values()]
    else:
        children = data
    for child in children:
        hits.update(_config_hits(child, rules, seen))
    return hits


def _text(x: object) -> bool:
    return isinstance(x, str) and bool(x.strip()) and x.lower() not in {
        "unknown", "unlicensed", "none", "review-required", "permission-required"
    }


def _lineage(value: object) -> bool:
    if not isinstance(value, list) or not value:
        return False
    for source in value:
        if isinstance(source, str) and source in DATASETS and source != "CARLA-synthetic":
            continue
        if not (isinstance(source, dict) and isinstance(source.get("name"), str)
                and source["name"] in DATASETS and _text(source.get("version"))
                and (source["name"] != "CARLA-synthetic" or _text(source.get("permission_record")))
                and isinstance(source.get("sha256"), str)
                and DIGEST.fullmatch(source["sha256"])):
            return False
    return True


def _manifest_errors(path: str, data: object, approved: dict[str, Any]) -> list[str]:
    model = path.startswith("models/commercial/")
    if not isinstance(data, dict):
        return [f"{path}: IP-009 IP-010 invalid manifest object"]
    entries = data.get("artifacts", [data] if model else None)
    if not isinstance(entries, list) or not entries:
        return [f"{path}: IP-009 IP-010 require nonempty artifacts list"]
    errors = []
    for idx, entry in enumerate(entries, start=1):
        where = f"{path} artifact {idx}"
        if not isinstance(entry, dict):
            errors.append(f"{where}: IP-009 IP-010 invalid artifact")
            continue
        if model:
            digest = entry.get("sha256")
            if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
                errors.append(f"{where}: IP-009 require 64 hexadecimal sha256 digits")
            if not _lineage(entry.get("dataset_lineage")):
                errors.append(f"{where}: IP-010 require approved dataset_lineage list")
        if not all(_text(entry.get(k)) for k in
                   ("name", "license", "source", "commercial_rights_evidence")):
            errors.append(f"{where}: missing artifact provenance or rights evidence")
            continue
        name = entry["name"]
        expected = approved.get(name)
        if PATTERNS["IP-011"].search(name):
            errors.append(f"{where}: IP-011 dataset isolated pending written clearance")
        elif name == "TI mmWave SDK" and expected == "review-required":
            errors.append(f"{where}: IP-014 vendor redistribution rights require review")
        elif expected == "permission-required" and name in DATASETS:
            if not _text(entry.get("permission_record")):
                errors.append(f"{where}: IP-016 missing permission record")
        elif not isinstance(expected, str) or entry["license"] != expected:
            errors.append(f"{where}: IP-013 IP-016 unapproved artifact or license mismatch")
        if name in DATASETS and not _text(entry.get("version")):
            errors.append(f"{where}: IP-016 missing dataset version")
    return errors


# Check the structure of release evidence only when a production release is declared.
# A passing source scan cannot establish physical performance or independent review.
RELEASE_CONTROLS = {
    "IP-007", "IP-014", "IP-015", "IP-016", "IP-017", "IP-018",
    "RF-001", "RF-002", "RF-003", "RF-004", "RF-005",
    "DP-001", "DP-002", "DP-003", "DP-004", "DP-005",
    "SEC-001", "SEC-002", "SEC-003",
}


def _release_errors(path: str, data: object) -> list[str]:
    proofs = data.get("evidence") if isinstance(data, dict) else None
    errors = []
    for code in RELEASE_CONTROLS:
        proof = proofs.get(code) if isinstance(proofs, dict) else None
        if not (
            isinstance(proof, dict)
            and proof.get("disposition") == "PASS"
            and _text(proof.get("reviewer"))
            and isinstance(proof.get("evidence_digest"), str)
            and DIGEST.fullmatch(proof["evidence_digest"])
        ):
            errors.append(f"{path}: {code} missing reviewed release evidence")
    return errors


def public_registry_pins(policy: dict[str, Any]) -> frozenset[str]:
    """Pin reviewed registries separately from the general commercial allowlist."""
    block = policy.get("public_detection")
    if not isinstance(block, dict):
        raise ValueError("IP-010 missing D4 detection policy")
    pins = block.get("registry_sha256")
    if (block != {"decision": "D4", "origin": "verified_public", "scope": "roadvision-t4x2",
                  "licenses": ["Apache-2.0", "MIT", "CC0-1.0", "CC-BY-4.0"],
                  "registry_sha256": pins}
            or not isinstance(pins, list)
            or not all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v) for v in pins)
            or len(set(pins)) != len(pins) or "verified_public" in policy["approved"]):
        raise ValueError("IP-010 invalid scoped D4 registry")
    original = policy.get("fleet_carla_t4x2_registry_sha256")
    if (not isinstance(original, list)
            or not all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v) for v in original)
            or len(set(original)) != len(original) or set(original).intersection(pins)):
        raise ValueError("IP-010 invalid or overlapping fleet/CARLA notebook registry")
    return frozenset(pins)


def _policy(root: Path, strict: bool) -> dict[str, Any]:
    path = root / POLICY
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError("symlinked policy")
    data = yaml.safe_load(path.read_text("utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("approved"), dict):
        raise ValueError("invalid commercial stack configuration")
    approved: dict[str, Any] = data["approved"]
    if strict:
        public_registry_pins(data)
        isolated = data.get("isolated_pending_written_clearance")
        quarantined = data.get("quarantined_datasets")
        active = {
            key: value
            for key, value in data.items()
            if key not in {"isolated_pending_written_clearance", "quarantined_datasets"}
        }
        if (
            not isinstance(isolated, dict)
            or not isinstance(quarantined, dict)
            or quarantined != {"IP-011": isolated}
            or PATTERNS["IP-011"].search(json.dumps(active, default=str))
        ):
            raise ValueError("IP-011 quarantine mismatch or approved reference")
        for dataset, doi in (
            ("RDD2022", "10.6084/m9.figshare.21431547"),
            ("N-RDD2024", "10.17632/27c8pwsd6v.5"),
        ):
            record = isolated.get(dataset)
            if not (
                isinstance(record, dict)
                and record.get("decision") == "D4"
                and record.get("rule") == "IP-011"
                and record.get("doi") == doi
                and record.get("reason")
                and (dataset != "RDD2022" or record.get("archive") == "21431547.zip")
            ):
                raise ValueError(f"IP-011 {dataset} must remain isolated")
        if (
            data.get("primary_baseline_detector") != "YOLOX"
            or approved.get("YOLOX") != "Apache-2.0"
            or data.get("stage_4_5_challengers")
            != {
                "RT-DETR": "PekingU/rtdetr_v2_r18vd",
                "RF-DETR": ["nano", "small", "medium", "large"],
            }
        ):
            raise ValueError("IP-013 unreviewed detector baseline or challengers")
        for name in ("MobileNetV2", "MobileNetV3"):
            item = approved.get(name)
            if (
                not isinstance(item, dict)
                or item.get("license_reconciliation_required") is not True
            ):
                raise ValueError(f"IP-016 {name} requires checkpoint license reconciliation")
    return approved


def _file_errors(rel: Path, content: str, approved: dict[str, Any]) -> list[str]:
    path = rel.as_posix().lower()
    name = rel.name.lower()
    errors = _source_errors(path, content)
    model = path.startswith("models/commercial/") and name.endswith(".json")
    structured = name.startswith(("dataset", "model", "artifact")) and (
        "manifest" in name or "card" in name
    )
    release = path == "deployment/prod/release_manifest.json"
    if model or (structured and commercial(path)) or release:
        if rel.suffix.lower() not in {".yaml", ".yml", ".json"}:
            return [*errors, f"{path}: require structured manifest"]
        try:
            data = json.loads(content) if name.endswith(".json") else yaml.safe_load(content)
        except (ValueError, yaml.YAMLError):
            return [*errors, f"{path}: IP-009 IP-010 manifest cannot be parsed"]
        if release:
            errors.extend(_release_errors(path, data))
        else:
            errors.extend(_manifest_errors(path, data, approved))
    return errors


def scan(root: Path, *, strict: bool = True) -> list[str]:
    root = root.resolve()
    try:
        approved = _policy(root, strict)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        return [f"IP-018 commercial stack unavailable: {exc}"]
    errors = []
    pending = [root]
    while pending:
        folder = pending.pop()
        for path in folder.iterdir():
            rel = path.relative_to(root)
            name = path.name.lower()
            if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
                errors.append(f"{rel}: IP-012 symlink in scan scope")
                continue
            if path.is_dir():
                if name != "__pycache__" and not (
                    folder == root and (name in SKIP or name.endswith(".egg-info"))
                ):
                    pending.append(path)
                continue
            if path.resolve() == SELF:
                continue
            key = rel.as_posix().lower()
            if commercial(key) and PATTERNS["IP-011"].search(key):
                errors.append(f"{rel}: IP-011 restricted path")
                continue
            if name.endswith(".zip"):
                continue
            if path.suffix.lower() in BINARY:
                errors.append(f"{rel}: IP-009 binary model artifacts belong in the reviewed registry")
                continue
            if not (path.suffix.lower() in EXTENSIONS
                    or name.startswith(("kconfig", "dockerfile", "makefile", "requirements",
                                        "constraints", "cmakelists"))
                    or any(k in name for k in ("manifest", "model-card", "model_card"))
                    or rel.parts[0].lower() in {"pod", "glasses", "protocol", "firmware",
                                               "datasets", "models", "config", "sim", "deployment"}):
                continue
            try:
                text = path.read_text("utf-8-sig")
            except (OSError, UnicodeError):
                errors.append(f"{rel}: cannot review file as UTF-8 text")
                continue
            errors.extend(_file_errors(rel, text, approved))
    return sorted(errors)



# Same rules for the static checker and the pre-transfer / training boundary.
TRAINING_DENY = (
    "ultralytics", "segformer", "depth-anything-v2-base", "depth-anything-v2-large",
    "rf-detr-xl", "rf-detr-2xl", "rdd2022", "21431547.zip", "ashmeera/rdd2022-yolo",
    "zhangjs7676/RDD2022", "n-rdd2024", "idd", "indus-ad", "bdd100k", "acdc",
    "seeingthroughfog", "nuscenes", "oxford-robotcar", "roadscapesqa",
)


def guard_training_source(value: str) -> None:
    """Reject a known restriction. A clean string still needs a positive source pin."""
    normalized = unicodedata.normalize("NFKC", value).casefold()
    for _ in range(4):
        normalized = unquote(normalized)
    if not normalized.strip() or "%" in normalized or ".." in normalized:
        raise ValueError("ambiguous resource identifier")
    for rule, pattern in PATTERNS.items():
        if pattern.search(normalized):
            raise ValueError(f"{rule} prohibited training input")
    compact = re.sub("[^a-z0-9]", "", normalized)
    if any(re.sub("[^a-z0-9]", "", token.casefold()) in compact
           for token in TRAINING_DENY if token != "idd") or any(alias in compact for alias in (
               "ccbysa", "driveindia", "clayroboticspotholeai", "thirdeyelabsindianroaddataset"
           )):
        raise ValueError("restricted input or share-alike grant")


def training_self_test() -> int:
    for token in TRAINING_DENY:
        try:
            guard_training_source(token)
        except ValueError:
            continue
        raise RuntimeError(f"unexpected training allowance for {token}")
    for name in ("CARLA-synthetic", "PekingU/rtdetr_v2_r18vd", "YOLOX", "RF-DETR-Large"):
        guard_training_source(name)
    return len(TRAINING_DENY)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=SELF.parents[1])
    parser.add_argument("--strict", action="store_true",
                        help="also enforce the approved D3, D4 and MobileNet policy locks")
    args = parser.parse_args()
    errors = scan(args.root, strict=args.strict)
    for error in errors:
        print(error)
    result = "FAIL" if errors else "PASS"
    print(f"Commercial License Firewall: {result} ({len(errors)} findings)")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
