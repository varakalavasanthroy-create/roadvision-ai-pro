from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest

from datasets.commercial.provenance import Approval, validate_manifest
from research.analysis.paper_card_generator import card
from research.scripts import fetch_research_corpus as fetcher


def test_no_network_and_locked_fetch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def stop(_: fetcher.Source) -> None:
        pytest.fail("dry run touched network")

    monkeypatch.setattr(fetcher, "download", stop)
    item = fetcher.catalog()["OA-001"]
    assert fetcher.fetch(item, tmp_path) == "DRY_RUN" and not list(tmp_path.iterdir())
    for bad in (
        replace(item, access="portal"),
        replace(item, url="file:///missing"),
        replace(item, id="../outside"),
    ):
        with pytest.raises(ValueError):
            fetcher.fetch(bad, tmp_path, execute=True)
    monkeypatch.setattr(
        fetcher, "download", lambda _: ("application/pdf", b"%PDF-1.7\nfixture\n%%EOF")
    )
    assert fetcher.fetch(item, tmp_path, execute=True) == "FETCHED"
    monkeypatch.setattr(fetcher, "download", stop)
    assert fetcher.fetch(item, tmp_path, execute=True) == "LOCKED"
    (tmp_path / "OA-001.pdf").write_bytes(b"changed")
    with pytest.raises(ValueError):
        fetcher.fetch(item, tmp_path, execute=True)


@pytest.mark.parametrize(
    ("mime", "body"),
    [
        ("text/html", b"%PDF-1.0\n%%EOF"),
        ("application/pdf", b"<html>paywall"),
        ("application/pdf", b"%PDF-truncated"),
    ],
)
def test_invalid_documents(
    mime: str, body: bytes, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fetcher, "download", lambda _: (mime, body))
    with pytest.raises(ValueError):
        fetcher.fetch(fetcher.catalog()["PAPER-001"], tmp_path, execute=True)
    assert not list(tmp_path.iterdir())


def test_cards(tmp_path: Path) -> None:
    sample = fetcher.ROOT / "analysis/sil_screen.txt"
    output = card(sample, ["C-11", "D1", "RV-02"], tmp_path)
    result = output.read_text("utf8")
    assert all(
        k in result
        for k in ("C-11", "D1", "RV-02", "(p. 1)", sha256(sample.read_bytes()).hexdigest())
    )
    assert result.count("## ") == 4
    with pytest.raises(ValueError):
        card(sample, ["C-99"], tmp_path)


def test_synthetic_model_lineage_requires_traceable_permission() -> None:
    from scripts.check_license_firewall import _lineage

    source = {"name": "CARLA-synthetic", "version": "rv-town-01", "sha256": "1" * 64}
    assert not _lineage(["CARLA-synthetic"])
    assert not _lineage([source])
    assert _lineage([{**source, "permission_record": "fixture-only"}])


def test_synthetic_requires_review() -> None:
    body = b"synthetic"
    sha = sha256(body).hexdigest()
    grant = Approval("CARLA-synthetic", "town01", "e" * 64, "run-1", False)
    manifest = {
        "dataset_lineage": {
            "dataset": grant.dataset,
            "release": grant.release,
            "sha256": grant.source_sha256,
            "edge_redacted": False,
        },
        "sha256": sha,
        "training_lineage": "run-1",
    }
    with pytest.raises(ValueError, match="IP-016"):
        validate_manifest(manifest, body, {sha: grant})
    validate_manifest(manifest, body, {sha: replace(grant, synthetic_asset_rights=True)})
