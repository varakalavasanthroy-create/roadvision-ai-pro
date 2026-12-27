"""Synthetic files only. No actual publications or dataset archives are needed."""

import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from research.analysis import paper_card_generator as cards
from research.scripts.ingest_drive_paper_folder import CATALOG, REPORT, discover, ingest, target

PDF = b"%PDF-1.7\nsynthetic\n%%EOF\n"


def test_dry_run_all_names_and_quarantine(tmp_path: Path) -> None:
    folder = tmp_path / "PAPER"
    folder.mkdir()
    assert len(CATALOG) == 36
    for key, (name, _) in CATALOG.items():
        (folder / name).write_bytes(PDF.replace(b"synthetic", key.encode()))
    for n in (1, 2):
        (folder / f"electronics-12-01684 ({n}).pdf").write_bytes(
            (folder / "electronics-12-01684.pdf").read_bytes()
        )
    (folder / "21431547.zip").write_bytes(b"must never open")
    inputs = discover(tmp_path)
    plan = ingest(inputs, root=tmp_path)
    assert plan["available"] == 36 and len(plan["duplicates"]) == 2
    assert "IP-011" in plan["quarantine"][0] and not (tmp_path / "research").exists()
    result = ingest(inputs, root=tmp_path, execute=True)
    assert result == ingest(discover(tmp_path), root=tmp_path, execute=True)
    assert result == json.loads((tmp_path / REPORT).read_text("utf8"))
    assert not list((tmp_path / "research").rglob("*.zip"))
    assert (tmp_path / target("REG-001")).name == "GSR_468E_77_81GHz_Radar_2026.pdf"
    assert {row["id"] for row in result["documents"] if row["status"] == "MISSING_OPTIONAL"} == {
        "PAPER-007",
        "PAPER-017",
        "REG-005",
    }


def test_drive_part_and_digest_conflict(tmp_path: Path) -> None:
    source = tmp_path / "PAPER-part.zip"
    with ZipFile(source, "w") as z:
        z.writestr("PAPER/awr2944.pdf", PDF)
        z.writestr("PAPER/21431547.zip", b"not a zip")
        z.writestr("../../iwr6843.pdf", PDF + b"other")
    data = ingest([source], root=tmp_path, execute=True)
    assert data["available"] == 1 and data["missing"] == 35 and data["quarantine"]
    dst = tmp_path / target("DS-001")
    assert dst.read_bytes() == PDF
    dst.write_bytes(PDF + b"altered")
    with pytest.raises(ValueError, match="conflicting"):
        ingest([source], root=tmp_path, execute=True)
    assert dst.read_bytes() == PDF + b"altered"


def test_local_card_mapping_and_locks(tmp_path: Path) -> None:
    source = tmp_path / "awr2944.pdf"
    source.write_bytes(PDF)
    ingest([source], root=tmp_path, execute=True)
    index = tmp_path / "docs/evidence_register_v2.json"
    index.parent.mkdir()
    index.write_text(
        json.dumps(
            {
                "namespace": "RUN8_LOCAL",
                "source_locks": {},
                "card_targets": {"DS-001": ["C-11", "D1"]},
            }
        )
    )
    path = tmp_path / target("DS-001")
    assert cards.local_targets(path, tmp_path / "research") == ["C-11", "D1"]
    path.write_bytes(PDF + b"altered")
    with pytest.raises(ValueError, match="lock mismatch"):
        cards.local_targets(path, tmp_path / "research")
    path.unlink()
    report = tmp_path / REPORT
    original = report.read_bytes()
    with pytest.raises(ValueError, match="previously locked"):
        ingest([], root=tmp_path, execute=True)
    assert report.read_bytes() == original


def test_optional_papers_only_by_explicit_name(tmp_path: Path) -> None:
    for name in (
        "2304.07013v4.pdf",
        "2209.08538v1.pdf",
        "1755600919_Annual-Report-English-with-Cover.pdf",
        "unrelated.pdf",
    ):
        (tmp_path / name).write_bytes(PDF.replace(b"synthetic", name.encode()))
    report = ingest(discover(tmp_path), root=tmp_path, execute=True)
    assert report["optional_available"] == report["total_available"] == 3
    assert report["available"] == 0 and report["missing"] == 36
    assert {row["id"] for row in report["documents"] if row["status"] == "PRESENT"} == {
        "PAPER-007",
        "PAPER-017",
        "REG-005",
    }
    assert not list((tmp_path / "research").rglob("unrelated.pdf"))


def test_scanned_card(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    scan = tmp_path / "facilities_1-1.pdf"
    scan.write_bytes(PDF)
    monkeypatch.setattr(cards, "pages", lambda _: ["", "\n "])
    output = cards.card(scan, ["C-14"], tmp_path).read_text("utf8")
    assert 'extraction_mode: "SCANNED_IMAGE_PDF_METADATA_ONLY"' in output
    assert "Pages 2" in output and "SHA-256" in output
