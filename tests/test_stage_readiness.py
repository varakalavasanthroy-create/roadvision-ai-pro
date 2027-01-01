from pathlib import Path

import pytest

from scripts.ci import stage_readiness as stage


def test_handoff_covers_backlog_and_preserves_holds() -> None:
    data = stage.inventory()
    assert len(data["stages"]) == 33
    assert len(data["tasks"]) == 30
    assert {k for s in data["stages"] for k in s["tasks"]} == set(range(1, 31))
    assert len(data["physical_gates"]) == 8
    assert {g["status"] for g in data["physical_gates"].values()} == {"PHYSICAL_GATE_OPEN"}
    assert data["hef"] == "BLOCKED_SDK_UNAVAILABLE"
    assert data["release_allowed"] is data["commercial_release"] is False
    assert stage.markdown(data) == (stage.ROOT / stage.REPORT).read_text(encoding="utf8")


def test_missing_physical_stage_must_not_disappear() -> None:
    plan = (stage.ROOT / stage.PLAN).read_text(encoding="utf8")
    with pytest.raises(ValueError, match="plan stage"):
        stage.stages(plan.replace("| 11-G5 |", "| 11-G4 |"))


def test_missing_review_evidence_is_a_failure(tmp_path: Path) -> None:
    plan = tmp_path / stage.PLAN
    plan.parent.mkdir()
    plan.write_bytes((stage.ROOT / stage.PLAN).read_bytes())
    with pytest.raises(ValueError, match="missing review input"):
        stage.inventory(tmp_path)
