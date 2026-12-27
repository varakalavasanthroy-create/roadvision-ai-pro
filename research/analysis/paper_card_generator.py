"""Create bounded extractive engineering cards from local sources. No remote calls."""

import argparse
import json
import re
from hashlib import sha256
from html import escape
from importlib import import_module
from pathlib import Path

from research.scripts.fetch_research_corpus import CORPUS, ROOT, catalog, fetch

IDS = {
    *(f"C-{i:02}" for i in range(1, 15)),
    *(f"D{i}" for i in range(1, 7)),
    *(f"RV-{i:02}" for i in range(1, 11)),
}
HEADINGS = ("Method", "Result", "Limitation")
PATTERNS = (
    r"\b(model|method|propose|using|approach|architecture|algorithm|design)\b",
    r"\b(result|achieve\w*|accuracy|improve\w*|error|measur\w+|performance)\b|\d+%",
    r"\b(however|limit\w*|failure|uncertain\w*|assum\w*|degrad\w*|cannot|risk)\b",
)


def pages(path: Path) -> list[str]:
    if path.suffix.lower() == ".txt":
        return [path.read_text("utf8")]
    if path.suffix.lower() != ".pdf":
        raise ValueError("only local text or PDF")
    try:
        reader = import_module("pypdf").PdfReader(path)
    except ModuleNotFoundError as exc:
        raise RuntimeError("use the local Python interpreter containing pypdf") from exc
    return [str(page.extract_text() or "") for page in reader.pages]


def local_targets(path: Path, root: Path = ROOT) -> list[str]:
    """Resolve the Run 8 ID by canonical path and digest, never by legacy ID."""
    index = root.parent / "docs/evidence_register_v2.json"
    report = root / "analysis/corpus_coverage_report.json"
    if not index.is_file() or not report.is_file() or not path.is_relative_to(root):
        return []
    data = json.loads(index.read_text("utf8"))
    inventory = json.loads(report.read_text("utf8"))
    if data["namespace"] != inventory["namespace"]:
        raise ValueError("corpus namespace mismatch")
    for record in inventory["documents"]:
        if record.get("path") != path.relative_to(root.parent).as_posix():
            continue
        source_id = record["id"]
        digest = sha256(path.read_bytes()).hexdigest()
        if digest != record.get("sha256") or data["source_locks"].get(source_id, digest) != digest:
            raise ValueError("local source lock mismatch")
        return list(data["card_targets"].get(source_id, []))
    return []


def card(path: Path, identifiers: list[str], out: Path) -> Path:
    if not identifiers or set(identifiers) - IDS or path.is_symlink():
        raise ValueError("invalid trace links or input")
    items = catalog()
    item = items.get(path.stem) if path.parent.resolve() == CORPUS.resolve() else None
    if item and fetch(item) != "LOCKED":
        raise ValueError("missing source lock")
    extracted = pages(path)
    sentences = [
        (i, s)
        for i, page in enumerate(extracted, 1)
        for s in re.split(r"(?<=[.!?])\s+", " ".join(page.split()))
        if len(s) > 18
    ]
    scanned = path.suffix.lower() == ".pdf" and not any(page.strip() for page in extracted)
    if not sentences and not scanned:
        raise ValueError("no extractable content, manual review needed")
    title = item.title if item else path.stem
    digest = sha256(path.read_bytes()).hexdigest()
    lines = [
        "# " + escape(title[:90]),
        "**Extractive review · unverified · no training clearance**",
        " · ".join(dict.fromkeys(identifiers)),
        f"SHA-256 `{digest}`",
    ]
    if scanned:
        lines.extend(
            [
                'extraction_mode: "SCANNED_IMAGE_PDF_METADATA_ONLY"',
                f"Pages {len(extracted)} · {path.stat().st_size} bytes",
                "No text layer. Visual review or locally approved OCR required before use.",
            ]
        )
    for heading, pattern in zip(HEADINGS, PATTERNS, strict=True):
        if scanned:
            break
        line = "Review source manually."
        for i, (page, text) in enumerate(sentences):
            if re.search(pattern, text, re.I):
                sentences.pop(i)
                excerpt = escape(text[:220]).replace("[", "&#91;").replace("]", "&#93;")
                line = f"> {excerpt}{'…' if len(text) > 220 else ''} (p. {page})"
                break
        lines.extend(["## " + heading, line])
    lines += [
        "## Engineering check",
        "Compare scope, operating conditions and uncertainty with the linked requirements. Record independent evidence before credit.",
    ]
    out.mkdir(exist_ok=True, parents=True)
    target = out / (path.stem + "-" + digest[:12] + ".md")
    target.write_text("\n\n".join(lines) + "\n", encoding="utf8")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--map", nargs="+", choices=sorted(IDS))
    args = parser.parse_args()
    files = args.files or sorted(CORPUS.rglob("*.pdf"))
    if not files:
        print("No local PDFs. Supply a text or PDF file and --map.")
    for path in files:
        item = catalog().get(path.stem) if path.parent.resolve() == CORPUS.resolve() else None
        targets = local_targets(path.absolute()) or (list(item.requirements) if item else [])
        if not targets and not args.map:
            print(f"Manual mapping needed for {path.name}. Supply --map.")
            continue
        print(card(path, args.map or targets, ROOT / "summary_cards"))
