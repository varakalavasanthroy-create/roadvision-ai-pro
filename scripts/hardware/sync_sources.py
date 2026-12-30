"""Replay pinned documentation and package metadata, without installing or accepting anything."""

import argparse
import hashlib
import json
import re
import urllib.request
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.parse import urlsplit

from scripts.hardware.validate_pinmux import CONFIG

ALLOWED = {"Apache-2.0", "MIT", "BSD-2-Clause", "BSD-3-Clause", "ISC", "CC0-1.0"}
HOSTS = {
    "pypi.org",
    "raw.githubusercontent.com",
    "huggingface.co",
    "www.ti.com",
    "dr-download.ti.com",
    "www.vishay.com",
    "content.u-blox.com",
}


def records() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = json.loads(CONFIG.with_name("bench_sources.json").read_bytes())
    seen = set()
    for item in items:
        url = urlsplit(item["url"])
        if (
            url.scheme != "https"
            or url.netloc not in HOSTS
            or item["name"] in seen
            or item["scope"]
            not in {"FACTS_ONLY", "API_REFERENCE", "GRANT_REFERENCE", "DISTRIBUTION_METADATA"}
            or (item["scope"] != "FACTS_ONLY" and item["license"] not in ALLOWED)
            or not re.fullmatch("[0-9a-f]{64}", item["sha256"])
            or not 0 < item["bytes"] < 250_000_000
        ):
            raise ValueError("unreviewed source")
        if url.netloc in {"raw.githubusercontent.com", "huggingface.co"} and (
            not re.fullmatch("[0-9a-f]{40}", item["commit"])
            or item["commit"] not in url.path.split("/")
        ):
            raise ValueError("floating reference")
        seen.add(item["name"])
    return items


def verify(item: dict[str, Any], raw: bytes) -> None:
    if item["scope"] == "DISTRIBUTION_METADATA":
        (release,) = [v for v in json.loads(raw)["urls"] if v["filename"] == item["filename"]]
        if (
            release["digests"]["sha256"] != item["sha256"]
            or release["size"] != item["bytes"]
            or release.get("yanked", False)
        ):
            raise ValueError("changed distribution metadata")
    elif len(raw) != item["bytes"] or hashlib.sha256(raw).hexdigest() != item["sha256"]:
        raise ValueError("reference content changed")


def sync(folder: Path, online: bool = False) -> dict[str, str]:
    out = {}
    for item in records():
        name = item["name"]
        path = folder / item["sha256"]
        if path.is_symlink():
            raise ValueError("unexpected cache link")
        if path.exists():
            verify(item, path.read_bytes())
        elif online:
            try:
                with urllib.request.urlopen(item["url"], timeout=20) as response:
                    if urlsplit(response.geturl()).scheme != "https":
                        raise ValueError("insecure redirect")
                    data = response.read(32 * 1024 * 1024)
            except OSError:
                out[name] = "UNAVAILABLE"
                continue
            verify(item, data)
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=folder, delete=False) as handle:
                handle.write(data)
            Path(handle.name).replace(path)
        else:
            out[name] = "OFFLINE_MISSING"
            continue
        out[name] = "VERIFIED_REFERENCE"
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--online", action="store_true")
    args = parser.parse_args()
    print(json.dumps(sync(args.cache, args.online), indent=2))
