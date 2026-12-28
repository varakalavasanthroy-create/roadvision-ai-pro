"""Read just the pinned MIT test sample, never deserialize the object array."""

import hashlib
import pickletools
import struct
import sys
import urllib.request
import zlib
from pathlib import Path

import numpy as np

BASE = "https://huggingface.co/datasets/filipberanek/pandar128-lane-line-detection/resolve/3366842fa701e4e5ec313f9124acb84b502f11ee/"
START = 0x8A0AA0A03  # ZIP64 central directory offset of the final video member


def fetch(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for file in ("LICENSE", "Configuration.json"):
        with urllib.request.urlopen(BASE + file, timeout=45) as res:
            (dest / file).write_bytes(res.read(1000000))
    request = urllib.request.Request(
        BASE + "test.zip", headers={"Range": f"bytes={START}-{START + 5000000}"}
    )
    with urllib.request.urlopen(request, timeout=60) as res:
        if res.status != 206 or not res.headers["Content-Range"].startswith(f"bytes {START}-"):
            raise ValueError("expected bounded response")
        data = res.read(5000001)
    if b"Veh01_20231110_131951_005_video_list.npz" not in data[:150]:
        raise ValueError("unexpected trace")
    pos = data.index(b"PK\x03\x04", 4)
    begin = pos + 30 + sum(struct.unpack_from("<HH", data, pos + 26))
    stream = zlib.decompressobj(-15).decompress(data[begin:], 10000000)
    # genops scans opcodes without calling pickle.load or executing constructors.
    for op, arg, _ in pickletools.genops(stream[128:]):
        if op.name == "BINBYTES" and isinstance(arg, bytes) and len(arg) == 1080 * 1920 * 3:
            image = np.frombuffer(arg, dtype=np.uint8).reshape(1080, 1920, 3)
            if (
                hashlib.sha256(arg).hexdigest()
                != "789461471b85fb6840cb4255e5b800b66f4db3d87ba1b24122312e342bfdcd3c"
            ):
                raise ValueError("unexpected sample")
            np.save(dest / "frame.npy", image, allow_pickle=False)
            return
    raise ValueError("no frame")


if __name__ == "__main__":
    fetch(Path(sys.argv[1]))
