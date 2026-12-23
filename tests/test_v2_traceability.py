"""Local consistency checks. These do not confer regulatory or supplier approval."""
import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
REQUIREMENTS = {f"C-{i:02}" for i in range(1, 15)} | {f"D{i}" for i in range(1, 7)}
RISKS = {f"RV-{i:02}" for i in range(1, 11)}


def test_evidence_inventory() -> None:
    manifest = ROOT / "research/manifest/evidence_register_v2.json"
    entries = json.loads(manifest.read_text("utf8"))["entries"]
    assert len({e["id"] for e in entries}) == 45
    assert Counter(e["access"] for e in entries) == {"open-access": 39, "nda/portal": 6}
    for e in entries:
        for key in ("id", "category", "source", "stages", "access", "expected_mime", "license",
                    "supported_requirements", "evidence_classification"):
            assert e[key], (e["id"], key)
        assert set(e["supported_requirements"]) <= REQUIREMENTS | RISKS
    assert {e["source"] for e in entries if e.get("split_from") == "PORTAL-001"
            and e["access"] == "open-access"} == {"TI TMP112 datasheet", "Vishay VEML7700 datasheet"}
    assert {e["source"] for e in entries if e["access"] == "nda/portal"
            and e.get("restriction") == "[NDA-GATED — VERIFY IN STAGE 1/8]"} == {
        "JBD JBD4UM480P", "Dispelix-class waveguide", "OmniVision OX08B40"
    }
    patent = (DOCS / "ip/PATENT_FTO_MATRIX_V2.md").read_text("utf8")
    targets = {e["source"] for e in entries if e["category"] == "patent"}
    assert len(targets) == 7 and all(t in patent for t in targets)
    assert "iprsearch.ipindia.gov.in" in patent
    regulatory = (DOCS / "REGULATORY_INDIA.md").read_text("utf8").split("## Local reference")[0]
    assert len(re.findall(r"^\| .+ \|$", regulatory, re.M)) == 22


def test_rtm_safety_and_security_links() -> None:
    with (DOCS / "RTM_V2.csv").open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == len(REQUIREMENTS) and {r["req_id"] for r in rows} == REQUIREMENTS
    hara = (DOCS / "HARA_FMEA_SOTIF.md").read_text("utf8")
    tara = (DOCS / "CYBERSECURITY_TARA_21434.md").read_text("utf8")
    assert '<a id="hazard-map">' in hara and '<a id="threats">' in tara
    used: set[str] = set()
    risks: set[str] = set()
    for r in rows:
        assert None not in r and all(r.values())
        assert "HARA_FMEA_SOTIF.md#hazard-map" in r["verification_method"]
        req = r["req_id"]
        matching = "\n".join(line for line in hara.splitlines() if req in line.split())
        assert matching
        for risk in r["linked_risk_ids"].split("|"):
            assert risk in matching
            risks.add(risk)
        for icd in r["primary_icds"].split("|"):
            path, = (DOCS / "icd").glob(f"{icd}_*.md")
            link = f"[{icd}](icd/{path.name})"
            assert link in matching
            used.add(icd)
            if icd in {"ICD-07", "ICD-10"}:
                assert "CYBERSECURITY_TARA_21434.md#threats" in r["verification_method"]
                assert link in tara and req in tara
    assert risks == RISKS and used == {f"ICD-{i:02}" for i in range(1, 13)}
    assert all(f"SEC-{i:03}" in tara for i in range(1, 4))


def test_stage_2_5_evidence_links() -> None:
    paths = [DOCS / name for name in (
        "DISCREPANCY_REGISTER_V2.md", "STAGE_2_5_FEASIBILITY_REVIEW.md",
        "RTM_V2.csv", "CYBERSECURITY_TARA_21434.md", "HARA_FMEA_SOTIF.md",
        "ip/PATENT_FTO_MATRIX_V2.md",
    )]
    for path in [*paths, *(DOCS / "icd").glob("*.md")]:
        for link in re.findall(r"\]\(([^)#]+)", path.read_text("utf8")):
            if "://" not in link:
                assert (path.parent / link).is_file(), (path, link)
    register = paths[0].read_text("utf8")
    rows = re.findall(r"^\| (DISC-\d\d) \| ([^|]+) \|", register, re.M)
    assert len(rows) == 10 and {k for k, _ in rows} == {f"DISC-{i:02}" for i in range(1, 11)}
    assert not {k for k, status in rows if not status.startswith("CLOSED")}


def test_run6_harness_links_preserve_physical_gates() -> None:
    with (DOCS / "RTM_V2.csv").open(encoding="utf8", newline="") as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 20
    methods = " ".join(r["verification_method"] for r in rows)
    for label in ("7.5 HIL", "10A", "10B", "12 EOL-1", "12 EOL-2", "12 EOL-3",
                  "12 EOL-4", "12 unit trace"):
        assert f"[{label}]" in methods
    assert all("OPEN_PHYSICAL_GATE" in r["status"] and "G1-G5" in r["status"] for r in rows)
    assert all("MOCKED_STATION_PASS" in r["evidence_type"] for r in rows)
    assert "SIL_HARNESS_PASS" in (DOCS / "RUN_6_VERIFICATION.md").read_text("utf8")
