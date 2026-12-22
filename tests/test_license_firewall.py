import subprocess
import sys
from pathlib import Path

import pytest

from scripts.check_license_firewall import BANNED, scan

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def project(tmp_path: Path) -> Path:
    config = tmp_path / "config"
    config.mkdir()
    (config / "approved_commercial_stack.yaml").write_bytes(
        (ROOT / "config/approved_commercial_stack.yaml").read_bytes()
    )
    return tmp_path


@pytest.mark.parametrize("item", BANNED)
def test_every_restricted_reference(project: Path, item: str) -> None:
    pod = project / "pod"
    pod.mkdir()
    (pod / "input.py").write_text(f"artifact = {item.upper()!r}\n", encoding="utf-8")
    assert scan(project)


@pytest.mark.parametrize("file", ["pyproject.toml", "requirements-test.in", "config/deploy.yml",
                                  "fixtures/dataset_manifest.yaml", "model-card.md"])
def test_scope_and_spelling(project: Path, file: str) -> None:
    target = project / file
    target.parent.mkdir(exist_ok=True)
    target.write_text("artifacts: [Depth_Anything_V2_Large]", encoding="utf-8")
    assert any("depth-anything-v2-large" in finding for finding in scan(project))


def test_allowlist_and_manifest_rights(project: Path) -> None:
    file = project / "dataset_manifest.yaml"
    file.write_text(
        "artifacts:\n- name: RDD2022\n  license: CC-BY-4.0\n  source: archive\n"
        "  commercial_rights_evidence: review-10\n", encoding="utf-8"
    )
    assert scan(project) == []
    file.write_text("artifacts:\n- name: RDD2022\n  license: Unknown\n", encoding="utf-8")
    run = subprocess.run([sys.executable, str(ROOT / "scripts/check_license_firewall.py"),
                          "--root", str(project)], capture_output=True, text=True, check=False)
    assert run.returncode != 0
    assert "missing artifact provenance" in run.stdout
