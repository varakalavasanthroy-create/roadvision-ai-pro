"""Acquire a reviewed image-only COCO release. Never follow links from discovery results."""

import argparse
import os
import tempfile
from hashlib import file_digest, sha256
from io import BytesIO
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile

from PIL import Image

from datasets.commercial.public_detection import SPLITS, Row, active_review, bind_annotations


class DirectOnly(HTTPRedirectHandler):
    # A change in the delivery endpoint requires review.
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def pixel_hash(raw: bytes, row: Row) -> str:
    """Reject mislabelled or metadata-bearing images before any cloud upload."""
    fmt = "PNG" if row["file_name"].lower().endswith(".png") else "JPEG"
    with Image.open(BytesIO(raw), formats=[fmt]) as image:
        if image.size != (row["width"], row["height"]) or getattr(image, "n_frames", 1) != 1:
            raise ValueError("image shape mismatch")
        image.load()
        if (
            image.getexif()
            or any(k in image.info for k in ("exif", "xmp", "comment"))
            or getattr(image, "text", {})
        ):
            raise ValueError("remove embedded image metadata before review")
        return sha256(image.convert("RGB").tobytes()).hexdigest()


def acquire(registry: Path, pin: str, dest: Path, local: Path | None = None) -> None:
    grants = active_review(registry.read_bytes(), pin)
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
                pixels: set[str] = set()
                for split, doc in data.items():
                    folder = target / split
                    folder.mkdir(parents=True)
                    (folder / "annotations.json").write_bytes(docs[split])
                    for row in doc["images"]:
                        name = row["file_name"]
                        image = z.read(f"{split}/{name}")
                        digest = sha256(image).hexdigest()
                        if digest != row["sha256"] or digest in seen:
                            raise ValueError("changed or repeated image")
                        seen.add(digest)
                        rgb = pixel_hash(image, row)
                        if rgb in pixels:
                            raise ValueError("repeated decoded image")
                        pixels.add(rgb)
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
