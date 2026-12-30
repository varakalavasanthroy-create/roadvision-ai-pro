"""Acquire a reviewed image-only COCO release. Never follow links from discovery results."""

import argparse
import os
import tempfile
from hashlib import file_digest, sha256
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile

from datasets.commercial.public_detection import SPLITS, bind_annotations, reviewed_sources


class DirectOnly(HTTPRedirectHandler):
    # A change in the delivery endpoint requires review.
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def acquire(registry: Path, pin: str, dest: Path, local: Path | None = None) -> None:
    grants = reviewed_sources(registry.read_bytes(), pin)
    packages = {
        (g["package_url"], g["package_sha256"], g["package_bytes"]) for g in grants.values()
    }
    if len(packages) != 1 or dest.exists():
        raise ValueError("require one package and a fresh destination")
    url, expected, size = packages.pop()
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)
        archive = stage / "release.zip"
        if local is None:
            with (
                build_opener(DirectOnly()).open(Request(url), timeout=60) as response,
                archive.open("xb") as out,
            ):
                while chunk := response.read(1024 * 1024):
                    if out.tell() + len(chunk) > size:
                        raise ValueError("oversized delivery")
                    out.write(chunk)
        else:
            archive = local
        with archive.open("rb") as stream:
            if (
                os.fstat(stream.fileno()).st_size != size
                or file_digest(stream, "sha256").hexdigest() != expected
            ):
                raise ValueError("unreviewed archive")
            stream.seek(0)
            with ZipFile(stream) as z:
                docs = {s: z.read(f"{s}/annotations.json") for s in SPLITS}
                data = bind_annotations(grants, docs)
                target = stage / "data"
                seen: set[str] = set()
                for split, doc in data.items():
                    folder = target / split
                    folder.mkdir(parents=True)
                    (folder / "annotations.json").write_bytes(docs[split])
                    for row in doc["images"]:
                        name = row["file_name"]
                        if (
                            not name.isascii()
                            or Path(name).name != name
                            or ":" in name
                            or "\\" in name
                            or Path(name).suffix.lower() not in {".jpg", ".jpeg", ".png"}
                        ):
                            raise ValueError("invalid image name")
                        image = z.read(f"{split}/{name}")
                        digest = sha256(image).hexdigest()
                        if digest != row["sha256"] or digest in seen:
                            raise ValueError("changed or repeated image")
                        seen.add(digest)
                        with (folder / name).open("xb") as dest_file:
                            dest_file.write(image)
                # Never extract arbitrary archive paths or publish non-image sidecars.
                if len([i for i in z.infolist() if not i.is_dir()]) != len(seen) + 3:
                    raise ValueError("unexpected archive contents")
                target.rename(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registry", type=Path)
    parser.add_argument("pin")
    parser.add_argument("dest", type=Path)
    parser.add_argument("--local", type=Path)
    args = parser.parse_args()
    acquire(args.registry, args.pin, args.dest, args.local)
