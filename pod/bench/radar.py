"""TDM profile patches on a reviewed EVM configuration. No RF start command."""

import hashlib
import math
import socket
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from typing import Protocol

from pod.bench.platform_io import linux_driver as import_module
from pod.bench.streams import MAX_PACKET, RadarFrame, RadarStream, radar_frame
from pod.radar_fmcw import CFG_BAUD, ChirpProfile


@dataclass(frozen=True)
class Mode:
    chirp: ChirpProfile
    clutter: bool
    minimum_db: float


MODES = {
    "highway": Mode(ChirpProfile(start_ghz=77.1, bandwidth_ghz=0.8), False, 10),
    "fog": Mode(ChirpProfile(start_ghz=77.1, bandwidth_ghz=1.6), False, 12),
    "monsoon": Mode(ChirpProfile(start_ghz=77.1, bandwidth_ghz=1.6), True, 14),
}


CLI_COMMANDS = frozenset(
    {
        "sensorStop",
        "enetStreamCfg",
        "flushCfg",
        "dfeDataOutputMode",
        "channelCfg",
        "adcCfg",
        "adcbufCfg",
        "profileCfg",
        "chirpCfg",
        "frameCfg",
        "lowPower",
        "guiMonitor",
        "cfarCfg",
        "clutterRemoval",
        "aoaFovCfg",
        "cfarFovCfg",
        "multiObjBeamForming",
        "calibDcRangeSig",
        "extendedMaxVelocity",
        "bpmCfg",
        "lvdsStreamCfg",
        "compRangeBiasAndRxChanPhase",
        "measureRangeBiasAndRxChanPhase",
        "CQRxSatMonitor",
        "CQSigImgMonitor",
        "analogMonitor",
        "calibData",
        "dataPathClkCfg",
        "antennaCalibParams",
        "compressionCfg",
        "intfMitigCfg",
        "localMaxCfg",
        "rangeSelCfg",
        "multiObjBeamFormingCfg",
        "procChainCfg",
        "rxGainPhaseMismatchCfg",
    }
)


def _validate_arguments(fields: list[str]) -> None:
    if not fields or fields[0] not in CLI_COMMANDS:
        raise ValueError("unsupported TDM command")
    # Python accepts numeric underscores and Unicode digits. Do not forward
    # a value the board can truncate to a different frequency or slope.
    if any(not arg.isascii() or "_" in arg or not math.isfinite(float(arg)) for arg in fields[1:]):
        raise ValueError("invalid CLI argument")


def validate_sweep(fields: list[str]) -> None:
    """Apply RF-001 before rewriting a profile and again at the serial boundary."""
    if len(fields) != 15 or fields[1] != "0":
        raise ValueError("expected one reviewed TDM profile")
    ramp = float(fields[5])
    ChirpProfile(
        start_ghz=float(fields[2]), bandwidth_ghz=ramp * float(fields[8]) / 1000, ramp_us=ramp
    )


def commands(name: str, base: bytes, digest: str) -> list[str]:
    """Single profile / subframe TDM only. Preserve the SDK's processing chain."""
    if hashlib.sha256(base).hexdigest() != digest:
        raise ValueError("unreviewed board configuration")
    mode = MODES[name]
    chirp = mode.chirp
    rows = []
    for line in base.decode("ascii").splitlines():
        fields = line.partition("%")[0].split()
        if not fields:
            continue
        key = fields[0]
        if key == "sensorStart":
            continue
        _validate_arguments(fields)
        if key == "chirpCfg" and (len(fields) != 9 or fields[3:8] != ["0"] * 5):
            raise ValueError("profile 0 with no chirp overrides required")
        if key == "enetStreamCfg" and (
            len(fields) != 6
            or fields[1] not in ("0", "1")
            or any(not 0 <= int(o) <= 255 for o in fields[2:])
        ):
            raise ValueError("invalid reviewed ethernet destination")
        if key == "profileCfg":
            validate_sweep(fields)
            if (
                len(fields) != 15
                or fields[1] != "0"
                or min(int(fields[10]), int(fields[11])) <= 0
                or float(fields[3]) < 0
                or float(fields[4]) < 0
                or not (
                    0 < float(fields[4]) + 1000 * int(fields[10]) / int(fields[11]) <= chirp.ramp_us
                )
            ):
                raise ValueError("ADC outside ramp")
            fields[2], fields[5], fields[8] = map(
                str, (chirp.start_ghz, chirp.ramp_us, chirp.slope_mhz_per_us)
            )
        if key == "frameCfg":
            if (
                len(fields) not in (8, 9)
                or not 0 <= int(fields[1]) <= int(fields[2]) <= 511
                or not 1 <= int(fields[3]) <= 255
            ):
                raise ValueError("invalid frame")
            fields[-3] = "25"
        if key == "clutterRemoval":
            fields = [key, "-1", str(int(mode.clutter))]
        rows.append(fields)
    names = [row[0] for row in rows]
    if (
        names[:2] != ["sensorStop", "flushCfg"]
        or "chirpCfg" not in names
        or [r for r in rows if r[0] == "dfeDataOutputMode"] != [["dfeDataOutputMode", "1"]]
        or any(
            names.count(k) != 1
            for k in (
                "profileCfg",
                "frameCfg",
                "clutterRemoval",
                "flushCfg",
                "sensorStop",
                "guiMonitor",
            )
        )
    ):
        raise ValueError("missing mandatory TDM settings")
    frame = rows[names.index("frameCfg")]
    profile = rows[names.index("profileCfg")]
    configured: set[int] = set()
    for row in rows:
        if row[0] != "chirpCfg":
            continue
        first, last = int(row[1]), int(row[2])
        if not 0 <= first <= last <= 511 or int(row[8]) not in (1, 2, 4, 8):
            raise ValueError("expected one transmitter per chirp")
        indices = set(range(first, last + 1))
        if configured & indices:
            raise ValueError("overlapping chirps")
        configured.update(indices)
    if not set(range(int(frame[1]), int(frame[2]) + 1)) <= configured:
        raise ValueError("unconfigured chirp")
    if len(frame) == 9 and frame[5] != profile[10]:
        raise ValueError("frame and profile sample mismatch")
    if (int(frame[2]) - int(frame[1]) + 1) * int(frame[3]) * (
        chirp.ramp_us + float(profile[3])
    ) > 12500 or rows[names.index("guiMonitor")][1:3] != ["-1", "1"]:
        raise ValueError("frame budget or missing side information")
    return [" ".join(r) for r in rows]


class Cli(Protocol):
    def write(self, data: bytes) -> int: ...
    def readline(self) -> bytes: ...


def configure(port: Cli, name: str, base: bytes, digest: str) -> None:
    write_commands(port, commands(name, base, digest))


def write_commands(port: Cli, rows: list[str]) -> None:
    # Validate exactly the immutable wire commands before any I/O.
    commands_to_send = tuple(rows)
    if any(not cmd.isascii() or not cmd.isprintable() for cmd in commands_to_send):
        raise ValueError("configuration only")
    profiles = 0
    for row in commands_to_send:
        fields = row.split()
        _validate_arguments(fields)
        if fields[0] == "profileCfg":
            validate_sweep(fields)
            profiles += 1
        if fields[0] == "chirpCfg" and (len(fields) != 9 or fields[3:8] != ["0"] * 5):
            raise ValueError("unreviewed frequency override")
    if profiles != 1:
        raise ValueError("single profile required")
    for cmd in commands_to_send:
        wire = cmd.encode("ascii") + b"\n"
        if port.write(wire) != len(wire):
            raise OSError("short CLI write")
        for _ in range(12):
            reply = port.readline().strip()
            if reply == b"Done":
                break
            if b"error" in reply.lower() or b"not recognized" in reply.lower():
                raise OSError("board rejected TDM configuration")
        else:
            raise TimeoutError("CLI acknowledgement missing")


def uart_configure(path: str, name: str, base: Path, digest: str) -> None:
    with import_module("serial").Serial(
        path, CFG_BAUD, timeout=0.2, write_timeout=0.5, exclusive=True
    ) as port:
        port.reset_input_buffer()
        configure(port, name, base.read_bytes(), digest)


def receive_udp(sock: socket.socket, source: str, stream: RadarStream) -> list[RadarFrame]:
    """Only a reviewed bridge sending one complete OOB datagram per packet."""
    data, peer = sock.recvfrom(MAX_PACKET + 1)
    if peer[0] != source:
        raise ValueError("unexpected radar peer")
    radar_frame(data)
    return stream.feed(data)


def ethernet_frames(
    listener: socket.socket, source: str, seconds: float | None, *, udp: bool = False
) -> Iterator[RadarFrame]:
    """Bounded capture from a single source. Do not retain a whole live run in memory."""
    end = monotonic() + seconds if seconds is not None else None
    listener.settimeout(seconds if seconds is not None else 1.0)
    stream = RadarStream()
    if not udp:
        conn, peer = listener.accept()
        if peer[0] != source:
            conn.close()
            raise ValueError("unexpected radar host")
    else:
        conn = listener
    try:
        while (remaining := end - monotonic() if end is not None else 0.1) > 0:
            conn.settimeout(remaining)
            try:
                if udp:
                    frames = receive_udp(conn, source, stream)
                else:
                    data = conn.recv(16384)
                    if not data:
                        break
                    frames = stream.feed(data)
            except TimeoutError:
                break
            if stream.rejected or stream.gaps:
                raise ValueError("corrupt Ethernet radar stream")
            yield from frames
    finally:
        if not udp:
            conn.close()
    if stream.last is None:
        raise TimeoutError("missing complete Ethernet TLV frame")
