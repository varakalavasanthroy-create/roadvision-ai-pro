"""Offline PAPER folder / Drive ZIP importer. Dry run unless --execute is given."""

import argparse
import json
import re
from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile
from typing import Any
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
PDFS = Path("research/corpus/pdfs")
REPORT = Path("research/analysis/corpus_coverage_report.json")
LIMIT = 256 * 1024 * 1024
QUARANTINE = Path("datasets") / "rnd_sandbox" / "rdd2022"
CATEGORIES = {"PAPER": "papers", "DS": "datasheets", "REG": "regulatory"}
OPTIONAL = {
    "PAPER-007": ("2304.07013v4.pdf", ""),
    "PAPER-017": ("2209.08538v1.pdf", ""),
    "REG-005": ("1755600919_Annual-Report-English-with-Cover.pdf", ""),
}
# Run 8 IDs have a separate namespace from the Run 3 research discovery index.
CATALOG = {
    "PAPER-001": ("applsci-09-02843.pdf", ""),
    "PAPER-002": ("atmosphere-11-00596-v3.pdf", ""),
    "PAPER-003": (
        "Seeing_Through_Fog_Without_Seeing_Fog_Deep_Multimodal_Sensor_Fusion_in_Unseen_Adverse_Weather.pdf",
        "",
    ),
    "PAPER-004": ("eoi190051supp1_prod.pdf", ""),
    "PAPER-005": ("2410.04928v1.pdf", ""),
    "PAPER-006": ("jimaging-08-00306.pdf", ""),
    "PAPER-008": ("sensors-20-01446.pdf", ""),
    "PAPER-009": ("electronics-12-01684.pdf", ""),
    "PAPER-010": ("tr_104096v010101p.pdf", ""),
    "PAPER-011": ("coatings-11-00116-v3.pdf", ""),
    "PAPER-012": ("19640000612.pdf", ""),
    "PAPER-013": ("2412.00831v1.pdf", ""),
    "PAPER-014": ("Meyer2022A.pdf", ""),
    "PAPER-015": ("2406.09414v2.pdf", ""),
    "PAPER-016": ("2104.13395v5.pdf", ""),
    "PAPER-018": ("2209.08716v2.pdf", ""),
    "PAPER-019": ("2602.12877v1.pdf", ""),
    "PAPER-020": (
        "Chen_Unpaired_Image_Deraining_Using_Reward-Guided_Self-Reinforcement_Strategy_CVPR_2026_paper.pdf",
        "",
    ),
    "PAPER-021": ("812360_humanfactorsdesignguidance.pdf", ""),
    "REG-001": ("d44ff2aec0505d538d9f3d51eba88936.pdf", "GSR_468E_77_81GHz_Radar_2026.pdf"),
    "REG-002": ("88f0ac8c74eb6f6907934d17d0015ab5.pdf", "GSR_47E_Lower_6GHz_2026.pdf"),
    "REG-003": (
        "Guidance_on_product_categories_under_Compulsory_Registration_Scheme_(CRS).pdf",
        "",
    ),
    "REG-004": ("1781177676_V1gUW8tJWT.pdf", "MoRTH_Road_Accidents_India_2024.pdf"),
    "REG-006": ("facilities_1-1.pdf", "ICAT_Manesar_Testing_Facilities.pdf"),
    "REG-007": ("Scenarios-Towards-Viksit-Bharat-and-Net-Zero-Sectoral-Insights-Transport.pdf", ""),
    "REG-008": ("Startup-Schemes-Playbook-June-2026.pdf", ""),
    "DS-001": ("awr2944.pdf", ""),
    "DS-002": ("ds-000347-icm-42688-p-v1.6.pdf", ""),
    "DS-003": ("MAX-M10S_DataSheet_UBX-20035208.pdf", ""),
    "DS-004": ("iwr6843.pdf", ""),
    "DS-005": ("infineon-bgt60tr13c-datasheet-en.pdf", ""),
    "DS-006": ("flir-boson-datasheet.pdf", ""),
    "DS-007": ("Lepton3_3_5_Data_Sheet-2580086.pdf", ""),
    "DS-008": ("87-86507-1_REV_B_Snapdragon_AR1_Gen_1_Platform_Product_Brief.pdf", ""),
    "DS-009": ("Factsheet-Genio-700.pdf", ""),
    "DS-010": ("RK3588 datasheet V1.3.pdf", ""),
}
ALL_DOCUMENTS = CATALOG | OPTIONAL
ALIASES = {n.casefold(): key for key, names in ALL_DOCUMENTS.items() for n in names if n}


def target(key: str) -> Path:
    name, renamed = ALL_DOCUMENTS[key]
    return PDFS / CATEGORIES[key.split("-")[0]] / (renamed or name)


def identify(name: str) -> str | None:
    return ALIASES.get(re.sub(r" \(\d+\)(?=\.pdf$)", "", name.casefold()))


def forbidden(name: str) -> bool:
    return bool(re.search(r"21431547\.zip|rdd[-_ .]?(?:2022|2024)|27c8pwsd6v", name, re.I))


def discover(root: Path) -> list[Path]:
    paths = [
        root.parent / "PAPER",
        root / "PAPER",
        *sorted(root.parent.glob("PAPER*.zip")),
        *sorted(root.glob("PAPER*.zip")),
        root / PDFS,
        *(root / name for name, _ in OPTIONAL.values()),
    ]
    return [p for p in paths if p.exists()]


def inputs(source: Path) -> Iterator[tuple[str, str, bytes]]:
    if source.is_symlink():
        raise ValueError("refuse linked source")
    if source.is_dir():
        for child in sorted(
            source.iterdir(), key=lambda p: (p.name.casefold() not in ALIASES, p.name)
        ):
            if not child.is_symlink():
                yield from inputs(child)
    elif forbidden(source.name):
        yield "IP-011", source.name, b""
    elif source.suffix.lower() == ".zip":
        with ZipFile(source) as archive:
            for member in sorted(
                archive.infolist(),
                key=lambda m: (
                    PurePosixPath(m.filename).name.casefold() not in ALIASES,
                    m.filename,
                ),
            ):
                path = PurePosixPath(member.filename.replace("\\", "/"))
                if forbidden(path.name):
                    yield "IP-011", path.name, b""
                    continue
                key = identify(path.name)
                if not key or path.is_absolute() or ".." in path.parts or member.is_dir():
                    continue
                if member.file_size > LIMIT or member.flag_bits & 1:
                    raise ValueError("oversized or encrypted PDF")
                # Read only allowlisted PDFs. Never extract paths or open nested ZIPs.
                yield key, path.name, archive.read(member)
    elif key := identify(source.name):
        if source.stat().st_size > LIMIT:
            raise ValueError("oversized PDF")
        yield key, source.name, source.read_bytes()


def ingest(sources: list[Path], *, root: Path = ROOT, execute: bool = False) -> dict[str, Any]:
    root = root.resolve()
    found: dict[str, dict[str, Any]] = {}
    hashes: dict[str, str] = {}
    duplicates: list[dict[str, str]] = []
    blocked: set[str] = set()
    report_path = root / REPORT
    previous = json.loads(report_path.read_text("utf8")) if report_path.is_file() else {}
    locks = {r["id"]: r["sha256"] for r in previous.get("documents", []) if "sha256" in r}
    # Include canonical files first on incremental runs, without counting self-copies.
    destinations = [root / target(k) for k in ALL_DOCUMENTS]
    for dest in [*destinations, report_path]:
        if dest.resolve() != dest or not dest.resolve().is_relative_to(root):
            raise ValueError("refuse redirected output")

    def records() -> Iterator[tuple[str, str, bytes]]:
        for path in destinations:
            if path.is_file():
                yield from inputs(path)
        for path in sources:
            if not path.exists():
                raise FileNotFoundError(path)
            yield from inputs(path)

    for key, name, raw in records():
        if key == "IP-011":
            blocked.add(f"IP-011 REFUSED {name} | quarantine only in {QUARANTINE.as_posix()}/")
            continue
        if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-4096:]:
            raise ValueError(f"{key}: invalid PDF envelope")
        digest = sha256(raw).hexdigest()
        if (key in locks and locks[key] != digest) or (
            key in found and found[key]["sha256"] != digest
        ):
            raise ValueError(f"{key}: conflicting PDF bytes, review before replacement")
        if digest in hashes:
            owner = hashes[digest]
            if (
                owner != key
                or name.casefold() != ALL_DOCUMENTS[key][0].casefold()
                and name != target(key).name
            ):
                duplicates.append(dict(id=key, name=name, duplicate_of=owner, sha256=digest))
            continue
        dest = root / target(key)
        hashes[digest] = key
        found[key] = dict(
            id=key,
            path=target(key).as_posix(),
            sha256=digest,
            bytes=len(raw),
            status="PRESENT" if execute or dest.is_file() else "WOULD_COPY",
        )
        if execute and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as out:
                out.write(raw)
    rows = [found.get(k, dict(id=k, status="MISSING", path=target(k).as_posix())) for k in CATALOG]
    rows.extend(found.get(k, dict(id=k, status="MISSING_OPTIONAL")) for k in OPTIONAL)
    required_count = len(found.keys() & CATALOG.keys())
    report = dict(
        namespace="RUN8_LOCAL",
        expected=len(CATALOG),
        available=required_count,
        missing=len(CATALOG) - required_count,
        optional_expected=len(OPTIONAL),
        optional_available=len(found) - required_count,
        total_available=len(found),
        documents=rows,
        duplicates=duplicates,
        quarantine=sorted(blocked),
    )
    if execute:
        missing_locks = locks.keys() - found.keys()
        if missing_locks:
            raise ValueError(f"missing previously locked PDFs: {sorted(missing_locks)}")
        report_path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile("w", encoding="utf8", dir=report_path.parent, delete=False) as tmp:
            json.dump(report, tmp, indent=2)
            tmp.write("\n")
        Path(tmp.name).replace(report_path)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, action="append")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true")
    mode.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    result = ingest(args.source or discover(ROOT), execute=args.execute)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
