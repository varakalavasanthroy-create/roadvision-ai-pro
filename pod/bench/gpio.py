"""Linux GPIO chardev v2 for little-endian Pi 5. Keep kernel monotonic edge times."""

import os
import select
import struct
from dataclasses import dataclass
from typing import Self

from pod.bench.platform_io import linux_driver


@dataclass(frozen=True)
class Edge:
    timestamp_ns: int
    line_offset: int
    global_seqno: int


class Lines:
    def __init__(self, chip: str, rising: tuple[int, ...], falling: tuple[int, ...]):
        ioctl = linux_driver("fcntl").ioctl

        self.pins = rising + falling
        if not 1 <= len(self.pins) <= 64 or len(set(self.pins)) != len(self.pins):
            raise ValueError("exclusive GPIO inputs required")
        req = bytearray(592)
        for i, pin in enumerate(self.pins):
            struct.pack_into("<I", req, 4 * i, pin)
        # gpio_v2_line_config default INPUT | EDGE_RISING. FLAGS override for ALERT_N.
        mask = ((1 << len(falling)) - 1) << len(rising)
        struct.pack_into("<32sQ I 20x I 4x Q Q", req, 256, b"roadvision", 20, 1, 1, 36, mask)
        struct.pack_into("<I", req, 560, len(self.pins))
        with open(chip, "rb", buffering=0) as device:
            ioctl(device, 0xC250B407, req, True)
        self.fd = struct.unpack_from("<i", req, 588)[0]

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        os.close(self.fd)

    def get_value(self, pin: int) -> int:
        ioctl = linux_driver("fcntl").ioctl

        mask = 1 << self.pins.index(pin)
        values = ioctl(self.fd, 0xC010B40E, struct.pack("<QQ", 0, mask))
        return int(bool(struct.unpack_from("<Q", values)[0] & mask))

    def wait_edge_events(self, timeout: float) -> bool:
        return bool(select.select([self.fd], [], [], timeout)[0])

    def read_edge_events(self) -> list[Edge]:
        buf = os.read(self.fd, 48 * 32)
        if not buf or len(buf) % 48:
            raise OSError("short GPIO event")
        return [Edge(*e) for e in struct.iter_unpack("<Q4xII28x", buf)]
