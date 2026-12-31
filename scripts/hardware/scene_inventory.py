"""Summarize saved IndiaScene365 v2 folder listings offline, without resolving any URLs."""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from scripts.hardware.indian_data import PENDING, Row


def inventory(folders: dict[str, list[Row]]) -> tuple[bytes, Row]:
    """Keep publisher file IDs distinct even when content or basenames repeat."""
    records: dict[str, Row] = {}
    hashes: dict[str, list[str]] = {"png": [], "xml": [], "txt": []}
    for folder_id, listing in folders.items():
        if str(UUID(folder_id)) != folder_id:
            raise ValueError("invalid folder ID")
        for item in listing:
            file_id, name, content = item["id"], item["filename"], item["content_details"]
            suffix = Path(name).suffix[1:]
            size, digest = content["size"], content["sha256_hash"]
            if (
                item["folder_id"] != folder_id
                or str(UUID(file_id)) != file_id
                or file_id in records
                or suffix not in hashes
                or Path(name).name != name
                or "\\" in name
                or type(size) is not int
                or size < 0
                or (size == 0 and (suffix != "txt" or digest != sha256(b"").hexdigest()))
                or not re.fullmatch("[a-f0-9]{64}", digest)
            ):
                raise ValueError("invalid or duplicate publisher metadata")
            records[file_id] = dict(
                id=file_id, name=name, folder_id=folder_id, bytes=size, sha256=digest
            )
            hashes[suffix].append(digest)
    if not records:
        raise ValueError("empty inventory")
    raw = json.dumps(
        [records[k] for k in sorted(records)], sort_keys=True, separators=(",", ":")
    ).encode()
    return raw, dict(
        status=PENDING,
        folders=len(folders),
        files=len(records),
        empty_text_files=sum(r["bytes"] == 0 for r in records.values()),
        published_bytes=sum(r["bytes"] for r in records.values()),
        by_type={
            suffix: dict(files=len(items), distinct_published_sha256=len(set(items)))
            for suffix, items in hashes.items()
        },
        metadata_sha256=sha256(raw).hexdigest(),
        content_verified=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="folders.json and <folder UUID>.json per listing")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    ids = [f["id"] for f in json.loads((args.folder / "folders.json").read_bytes())]
    if len(ids) != len(set(ids)) or any(str(UUID(k)) != k for k in ids):
        raise ValueError("duplicate or invalid folder ID")
    data, report = inventory({k: json.loads((args.folder / f"{k}.json").read_bytes()) for k in ids})
    with args.out.open("xb") as stream:
        stream.write(data)
    print(json.dumps(report, indent=2))
