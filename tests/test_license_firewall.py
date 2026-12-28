import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from scripts.check_license_firewall import scan

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("config/approved_commercial_stack.yaml")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "config").mkdir()
    (tmp_path / CONFIG).write_bytes((ROOT / CONFIG).read_bytes())
    return tmp_path


def put(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def expect(root: Path, rule: str) -> None:
    problems = scan(root)
    assert any(rule in issue for issue in problems), problems


# Independent examples. Never generate the list of forbidden inputs from the scanner.
@pytest.mark.parametrize("version", [5, 8, 9, 10, 11, 12, 26])
@pytest.mark.parametrize("task", ["", "-seg", "-pose", "-cls", "-obb"])
def test_detector_variants(project: Path, version: int, task: str) -> None:
    put(project, "pod/model.py", f"name = 'yolov{version}n{task}'")
    expect(project, "IP-001")


@pytest.mark.parametrize(("rule", "blocked", "allowed"), [
    ("IP-001", "Ultralytics", "YOLOX"),  # firewall: ignore IP-001
    ("IP-002", "NVlabs/SegFormer", "UFLD"),  # firewall: ignore IP-002
    ("IP-002", "mit_b4", "MIT"),  # firewall: ignore IP-002
    ("IP-002", "MiT encoder", "MIT-licensed"),  # firewall: ignore IP-002
    ("IP-003", "Depth-Anything-V2-Base", "Depth-Anything-V2-Small"),  # firewall: ignore IP-003
    ("IP-003", "Depth_Anything_V2_Large", "Depth_Anything_V2_Small"),  # firewall: ignore IP-003
    ("IP-003", "depth.anything.v2.giant", "Depth-Anything-V2-Small"),  # firewall: ignore IP-003
    ("IP-004", "RF-DETR-XL", "RF-DETR-Nano"),  # firewall: ignore IP-004
    ("IP-004", "rf_detr_2xl", "RF-DETR-Large"),  # firewall: ignore IP-004
    ("IP-008", "GPL-3.0-only", "Apache-2.0"),
    ("IP-008", "AGPLv3", "BSD-3-Clause"),
    ("IP-008", "LGPL-2.1", "MIT"),
    ("IP-012", r"datasets\rnd_sandbox\weights", "datasets/commercial/weights"),
    ("IP-012", "datasets/rnd_sandbox", "datasets/commercial"),
    ("DP-005", "record_cabin_audio: true", "record_cabin_audio: false"),  # firewall: ignore DP-005
    ("DP-005", '{"raw_cabin_audio":true}', '{"raw_cabin_audio":false}'),  # firewall: ignore DP-005
    ("SEC-001", "allow_unsigned_ota: true", "allow_unsigned_ota: false"),  # firewall: ignore SEC-001
    ("SEC-001", "unsigned_ota = 1", "unsigned_ota = 0"),  # firewall: ignore SEC-001
    ("SEC-001", "verify_signature: false", "verify_signature: true"),  # firewall: ignore SEC-001
    ("SEC-001", '{"signature_verification": false}', '{"signature_verification": true}'),  # firewall: ignore SEC-001
    ("SEC-001", "disable_signature_verification: true", "disable_signature_verification: false"),  # firewall: ignore SEC-001
])
def test_policy_examples(project: Path, rule: str, blocked: str, allowed: str) -> None:
    path = put(project, "pod/policy.yaml", blocked)
    expect(project, rule)
    path.write_text(allowed, encoding="utf-8")
    assert scan(project) == []


@pytest.mark.parametrize("file", [
    "example.py", "a.ipynb", "a.c", "a.h", "a.cpp", "a.cmake", "a.conf", "a.kconfig",
    "Kconfig", "prj.conf", "pyproject.toml", "deps.lock", "x.yaml", "x.yml", "x.json",
    "a.sh", "Dockerfile", "Makefile", "CMakeLists.txt", "requirements-test.in", "model-card.md",
    "scripts/check_license_firewall.py",
])
def test_scan_extensions_and_no_basename_exemption(project: Path, file: str) -> None:
    put(project, file, "Ultralytics")  # firewall: ignore IP-001
    expect(project, "IP-001")


@pytest.mark.parametrize("directory", [
    "pod", "glasses", "firmware", "deployment/prod", "models/commercial",
])
def test_tensor_runtime_paths(project: Path, directory: str) -> None:
    put(project, "experiments/reference.py", "import tensorrt")
    assert scan(project) == []
    put(project, f"{directory}/engine.py", "import TensorRT")
    expect(project, "IP-005")


@pytest.mark.parametrize("dataset", [
    "IDD", "INDUS-AD", "BDD100K", "ACDC", "SeeingThroughFog",  # firewall: ignore IP-006
    "nuScenes", "Oxford RobotCar", "RoadscapesQA",  # firewall: ignore IP-006
    "Cityscapes", "KITTI", "Mapillary",  # firewall: ignore IP-006
    "CC-BY-NC-4.0", "research-only", "noncommercial",  # firewall: ignore IP-006
])
def test_restricted_data_only_in_sandbox(project: Path, dataset: str) -> None:
    put(project, "datasets/rnd_sandbox/index.yml", dataset)
    assert scan(project) == []
    put(project, "datasets/rnd_sandbox_copy/index.yml", dataset)
    expect(project, "IP-006")


@pytest.mark.parametrize("directory", [
    "pod", "glasses", "protocol", "datasets/commercial", "models/commercial", "scripts", "pod/tests",
])
def test_production_suppression_is_ignored(project: Path, directory: str) -> None:
    content = "import ultralytics"  # firewall: ignore IP-001
    pragma = "  # firewall: ignore IP-001"
    test_file = put(project, "tests/negative.py", content + pragma)
    assert scan(project) == []
    test_file.write_text(content + pragma + "\n" + content, encoding="utf-8")
    assert any("negative.py:2: IP-001" in error for error in scan(project))
    test_file.write_text(content + pragma, encoding="utf-8")
    put(project, f"{directory}/ship.py", content + pragma)
    expect(project, "IP-001")


@pytest.mark.parametrize("directory", [
    "pod/transport", "protocol", "glasses", "firmware", "deployment/prod",
])
@pytest.mark.parametrize("mhz", [5925, 5945, 6000, 6123, 6425])
def test_band_exclusion(project: Path, directory: str, mhz: int) -> None:
    path = put(project, f"{directory}/wifi.conf", "center_mhz=5745")
    assert scan(project) == []
    path.write_text(f"center_mhz={mhz} # firewall: ignore RF-002", encoding="utf-8")
    expect(project, "RF-002")


@pytest.mark.parametrize("bad", [
    "channel: 52", "wifi_channel=100", '{"channel":144}', "channels: [36, 56, 149]",
    "dfs_enable: true", "DFS_ENABLED=1",
])
def test_dfs_config(project: Path, bad: str) -> None:
    path = put(project, "pod/transport/radio.yaml", bad)
    expect(project, "RF-003")
    path.write_text("channel: 149\ndfs_enable: false", encoding="utf-8")
    assert scan(project) == []


def artifact() -> dict[str, object]:
    return {
        "name": "YOLOX", "license": "Apache-2.0", "source": "registry/detector",
        "commercial_rights_evidence": "review-10", "sha256": "a2" * 32,
        "dataset_lineage": ["proprietary consented Indian dataset"],
    }


@pytest.mark.parametrize(("key", "value", "rule"), [
    ("sha256", None, "IP-009"), ("sha256", "wrong", "IP-009"),
    ("sha256", "x" * 64, "IP-009"), ("dataset_lineage", None, "IP-010"),
    ("dataset_lineage", [], "IP-010"), ("dataset_lineage", "arbitrary", "IP-010"),
    ("dataset_lineage", ["unknown"], "IP-010"), ("dataset_lineage", [{}], "IP-010"),
    ("name", "RF-DETR-Unreviewed", "IP-013"),
    ("name", "TI mmWave SDK", "IP-014"), ("name", "MobileNetV3", "IP-016"),
    ("license", "MIT", "IP-016"),
])
def test_per_artifact_manifest(project: Path, key: str, value: object, rule: str) -> None:
    valid = artifact()
    path = put(project, "models/commercial/detector.json", json.dumps(valid))
    assert scan(project) == []
    invalid = artifact()
    if value is None:
        del invalid[key]
    else:
        invalid[key] = value
    path.write_text(json.dumps({"artifacts": [valid, invalid]}), encoding="utf-8")
    expect(project, rule)


@pytest.mark.parametrize("directory", [
    "datasets/commercial", "models/commercial", "pod/perception", "deployment/prod",
])
def test_rdd2022_false_license_never_passes(project: Path, directory: str) -> None:
    entry = dict(artifact(), name="RDD2022", license="CC-BY-4.0", version="2022")
    put(project, f"{directory}/dataset_manifest.json", json.dumps({"artifacts": [entry]}))
    expect(project, "IP-011")


def test_license_and_release_evidence(project: Path) -> None:
    path = put(project, "deployment/prod/release_manifest.json", "{}")
    required = (
        "IP-007 IP-014 IP-015 IP-016 IP-017 IP-018 RF-001 RF-002 RF-003 RF-004 RF-005 "
        "DP-001 DP-002 DP-003 DP-004 DP-005 SEC-001 SEC-002 SEC-003"
    ).split()
    errors = scan(project)
    assert all(any(code in issue for issue in errors) for code in required)
    proof = {"disposition": "PASS", "reviewer": "fixture", "evidence_digest": "a1" * 32}
    path.write_text(json.dumps({"evidence": dict.fromkeys(required, proof)}), encoding="utf-8")
    assert scan(project) == []


@pytest.mark.parametrize(("field", "value", "rule"), [
    ("primary_baseline_detector", "RT-DETR", "IP-013"),
    ("stage_4_5_challengers", {}, "IP-013"),
    ("isolated_pending_written_clearance", {}, "IP-011"),
])
def test_config_locks(project: Path, field: str, value: object, rule: str) -> None:
    path = project / CONFIG
    config = yaml.safe_load(path.read_text("utf-8"))
    config[field] = value
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    expect(project, rule)


def test_strict_cli_and_missing_rights(project: Path) -> None:
    cmd = [sys.executable, str(ROOT / "scripts/check_license_firewall.py"),
           "--root", str(project), "--strict"]
    assert subprocess.run(cmd, check=False).returncode == 0
    put(project, "dataset_manifest.yaml", "artifacts:\n- name: N-RDD2024\n  license: Unknown\n")
    run = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert run.returncode == 1
    assert "missing artifact provenance" in run.stdout


@pytest.mark.parametrize(
    ("file", "bad", "rule"),
    [
        ("wifi.yaml", "channels:\n  - 149\n  - 144\n", "RF-003"),
        ("wifi.yml", "center_mhz: 5915\nbandwidth_mhz: 20", "RF-002"),
        ("wifi.json", '{"center_ghz": 6.125}', "RF-002"),
        ("wifi.toml", 'band = "6GHz"', "RF-002"),
        ("settings.h", "#define CONFIG_RAW_CABIN_AUDIO 1", "DP-005"),
        ("settings.json", r'{"verify_sign\u0061ture": false}', "SEC-001"),
    ],
)
def test_structured_and_preprocessor_settings(
    project: Path, file: str, bad: str, rule: str
) -> None:
    put(project, f"firmware/{file}", bad)
    expect(project, rule)


@pytest.mark.parametrize("bad", ["{", "[]", '{"artifacts":[]}', '{"artifacts":[42]}'])
def test_malformed_model_manifests(project: Path, bad: str) -> None:
    put(project, "models/commercial/manifest.json", bad)
    expect(project, "IP-009")
    expect(project, "IP-010")


def test_dataset_version_and_isolation(project: Path) -> None:
    entry = dict(
        artifact(),
        name="proprietary consented Indian dataset",
        license="signed-grant",
        permission_record="review-42",
    )
    path = put(
        project, "datasets/commercial/dataset_manifest.json", json.dumps({"artifacts": [entry]})
    )
    expect(project, "IP-016")
    entry["version"] = "fixture-release"
    path.write_text(json.dumps({"artifacts": [entry]}), encoding="utf-8")
    assert scan(project) == []
    put(
        project,
        "models/commercial/model.json",
        json.dumps(dict(artifact(), dataset_lineage=["RDD2022"])),
    )
    expect(project, "IP-011")


@pytest.mark.parametrize(
    "token", ["N-RDD2024", "nrdd2024", "27c8pwsd6v", "21431547.zip", "RDD2022"]
)
@pytest.mark.parametrize(
    "where",
    [
        "datasets/pipelines/load.py",
        "train.py",
        "models/commercial/config.yml",
        "scripts/dataset_loader.py",
        "config/train.json",
        "pod/perception/data.py",
    ],
)
def test_ip011_paths(project: Path, token: str, where: str) -> None:
    for prefix in ("datasets/rnd_sandbox/", "tests/", "docs/"):
        put(project, prefix + "index.json", json.dumps([token]))
    assert scan(project) == []
    put(project, where, json.dumps({"training": [token]}))
    expect(project, "IP-011")


def test_quarantine_archive_and_alias(project: Path) -> None:
    put(project, "datasets/rnd_sandbox/rdd2022/21431547.zip", "fixture")
    assert not scan(project)
    put(project, "datasets/commercial/21431547.zip", "fixture")
    expect(project, "IP-011")


def test_policy_rejects_active_training_override(project: Path) -> None:
    config = yaml.safe_load((project / CONFIG).read_text("utf8"))
    config["training_data"] = ["N-RDD2024"]
    (project / CONFIG).write_text(yaml.safe_dump(config), encoding="utf8")
    expect(project, "IP-011")


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("training/prepare.sql", "SELECT * FROM nrdd2024"),
        ("training/config.json", r'{"n\u002drdd2024": []}'),
        ("datasets/pipelines/input.json", "[21431547]"),
        ("training/N-RDD2024.parquet", "fixture"),
    ],
)
def test_restricted_pipeline_inputs(project: Path, name: str, content: str) -> None:
    put(project, name, content)
    expect(project, "IP-011")


def test_mobilenet_locks(project: Path) -> None:
    config = yaml.safe_load((project / CONFIG).read_text("utf-8"))
    for name in ("MobileNetV2", "MobileNetV3"):
        assert config["approved"][name]["license_reconciliation_required"] is True
    config["approved"]["MobileNetV3"] = "Apache-2.0"
    (project / CONFIG).write_text(yaml.safe_dump(config), encoding="utf-8")
    expect(project, "IP-016")


@pytest.mark.parametrize("token", [
    "ultralytics",  # firewall: ignore IP-001
    "segformer",  # firewall: ignore IP-002
    "depth-anything-v2-base", "depth-anything-v2-large",  # firewall: ignore IP-003
    "rf-detr-xl", "rf-detr-2xl",  # firewall: ignore IP-004
    "rdd2022", "21431547.zip", "n-rdd2024", "ashmeera/rdd2022-yolo", "zhangjs7676/RDD2022",
    "idd", "indus-ad", "bdd100k", "acdc", "seeingthroughfog",  # firewall: ignore IP-006
    "nuscenes", "oxford-robotcar", "roadscapesqa",  # firewall: ignore IP-006
])
def test_run10c_commercial_paths(project: Path, token: str) -> None:
    put(project, "datasets/commercial/input.py", f"source = {token!r}")
    assert any("restricted" in msg for msg in scan(project))


@pytest.mark.parametrize("missing", ["license", "source", "commercial_rights_evidence"])
def test_run10c_missing_metadata(project: Path, missing: str) -> None:
    entry = dict(name="CARLA-synthetic", license="MIT", source="local",
                 commercial_rights_evidence="fixture", version="1")
    del entry[missing]
    put(project, "datasets/commercial/dataset_manifest.json", json.dumps({"artifacts": [entry]}))
    expect(project, "missing artifact provenance")
