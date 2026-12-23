"""Bounded public document fetcher. No dataset, software, portal or model downloads."""

import argparse
import json
import os
import re
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.request import HTTPRedirectHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "corpus"
MAX_SIZE = 32 * 1024 * 1024
# Fixed public endpoints only. An unverified register entry alone cannot authorize a URL.
URLS = {
    "OA-001": "https://www.ti.com/lit/ds/symlink/tmp112.pdf",
    "OA-002": "https://www.vishay.com/docs/84286/veml7700.pdf",
    "OA-005": "https://www.ti.com/lit/ds/symlink/awr2944.pdf",
    "PAPER-001": "https://arxiv.org/pdf/2107.08430",
    "PAPER-002": "https://arxiv.org/pdf/2304.08069",
    "PAPER-003": "https://arxiv.org/pdf/2004.11757",
}
PAPERS = {
    "PAPER-001": "YOLOX",
    "PAPER-002": "RT-DETR",
    "PAPER-003": "Ultra Fast Structure-aware Deep Lane Detection",
}


@dataclass(frozen=True)
class Source:
    id: str
    title: str
    url: str
    requirements: tuple[str, ...]
    access: str = "open-access"
    expected_mime: str = "application/pdf"


def catalog() -> dict[str, Source]:
    entries = json.loads((ROOT / "manifest/evidence_register_v2.json").read_text("utf8"))["entries"]
    result = {}
    for row in entries:
        if (
            row["id"] in URLS
            and row["access"] == "open-access"
            and row["expected_mime"] == "application/pdf"
        ):
            key = row["id"]
            result[key] = Source(
                key, row["source"], URLS[key], tuple(row["supported_requirements"])
            )
    for key, title in PAPERS.items():
        result[key] = Source(key, title, URLS[key], ("D3", "C-06", "RV-02"))
    return result


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        raise ValueError("redirect denied, review direct URL")


def download(item: Source) -> tuple[str, bytes]:
    with build_opener(NoRedirect()).open(item.url, timeout=30) as response:
        if response.status != 200 or response.geturl() != item.url:
            raise ValueError("unexpected source")
        return response.headers.get_content_type(), response.read(MAX_SIZE + 1)


def atomic(path: Path, data: bytes) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


def fetch(item: Source, root: Path = CORPUS, *, execute: bool = False) -> str:
    if (
        item.id not in catalog()
        or catalog()[item.id] != item
        or item.access != "open-access"
        or not re.fullmatch(r"(OA|PAPER)-\d{3}", item.id)
    ):
        raise ValueError("public catalog mismatch")
    target = root / (item.id + ".pdf")
    lock = root / "sha256.lock.json"
    if any(p.is_symlink() for p in (root, target, lock)):
        raise ValueError("unsafe path")
    entries = json.loads(lock.read_text("utf8")) if lock.exists() else {}
    saved = entries.get(item.id)
    if target.exists():
        if (
            not saved
            or saved["sha256"] != sha256(target.read_bytes()).hexdigest()
            or saved["url"] != item.url
            or saved["expected_mime"] != item.expected_mime
        ):
            raise ValueError("untrusted local copy or digest mismatch")
        return "LOCKED"
    if not execute:
        return "DRY_RUN"
    mime, body = download(item)
    if (
        mime != item.expected_mime
        or not body.startswith(b"%PDF-")
        or b"%%EOF" not in body[-1024:]
        or len(body) > MAX_SIZE
        or b"<html" in body[:512].lower()
    ):
        raise ValueError("invalid MIME, size or PDF envelope")
    digest = sha256(body).hexdigest()
    if saved and (digest != saved["sha256"] or saved["url"] != item.url):
        raise ValueError("locked source changed")
    root.mkdir(parents=True, exist_ok=True)
    entries[item.id] = {**asdict(item), "sha256": digest}
    atomic(lock, json.dumps(entries, sort_keys=True, indent=2).encode())
    atomic(target, body)
    return "FETCHED"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--id", choices=sorted(catalog()))
    args = parser.parse_args()
    for source in catalog().values():
        if not args.id or source.id == args.id:
            print(source.id, fetch(source, execute=args.execute), source.title)
