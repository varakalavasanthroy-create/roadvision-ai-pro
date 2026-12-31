"""Compare nine timestamped ICD-07 controls on the C host and Zephyr 4.5.1 bridge."""

import argparse
import subprocess

from protocol.hazard_packet import HazardPacket, Kind, State, Threat
from validation.hil.hil_replay_harness import bridge


def vectors():
    def packet(seq, tx, alert=True):
        threats = (Threat(Kind.FCW, 99, -40, 300, 1500, 2000),) if alert else ()
        return HazardPacket(
            seq, tx, State.NOMINAL_FUSION, threats=threats, session_id=42, observed_us=tx
        ).encode()

    corrupt = bytearray(packet(5, 222000))
    corrupt[23] ^= 1
    warn = packet(3, 185000)
    return [
        ("valid", 25000, packet(1, 25000), (1, 0, 1)),
        ("lost_but_fresh", 175000, None, (0, 0, 1)),
        ("expired", 175001, None, (0, 3, 0)),
        ("late", 180000, packet(2, 27000), (0, 3, 0)),
        ("new_after_gap", 185000, warn, (1, 0, 1)),
        ("withdraw", 210000, packet(4, 210000, False), (1, 0, 0)),
        ("late_bearer", 215000, warn, (0, 0, 0)),
        ("bad_crc", 222000, bytes(corrupt), (0, 0, 0)),
        ("fresh", 235000, packet(6, 235000), (1, 0, 1)),
    ]


def exchange(command, *, native):
    rows = []
    previous = 0
    for name, timestamp, frame, expected in vectors():
        # Keep local sensors fresh without supplying authenticated link samples.
        for tick in range(previous + 25000, timestamp, 25000):
            rows.append((None, tick, None, None))
        rows.append((name, timestamp, frame, expected))
        previous = timestamp
    payload = "".join(
        f"{t} {42 if wire else 0} 3 8 1 1 0 60 38 38 40 {(wire or bytes(64)).hex()}\n"
        for _, t, wire, _ in rows
    )
    lines = subprocess.run(
        command, input=payload, text=True, stdout=subprocess.PIPE, check=True, timeout=30
    ).stdout.splitlines()
    if native:
        header = lines.index("RV-LINK 4.5.1")
        lines = lines[header + 1 :]
    results = {}
    for (name, tick, _, expected), line in zip(rows, lines, strict=True):
        parts = line.split()
        if len(parts) < 10:
            raise ValueError(f"Short response at {tick}")
        actual = tuple(int(parts[i]) for i in (6, 0, 5))
        if name is None:
            if actual[0]:
                raise ValueError(f"Unauthenticated packet accepted at {tick}")
        elif expected != actual:
            raise ValueError(f"{name} expected {expected}, received {actual}")
        else:
            results[name] = (*actual, int(parts[1]))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", nargs=argparse.REMAINDER, help="Native ELF or WSL command")
    args = parser.parse_args()
    host = exchange([str(bridge()), "--hud"], native=False)
    if args.native and host != exchange(args.native, native=True):
        raise ValueError("Native and host replies differ")
    print("Host + native" if args.native else "Host only", len(host), "controls passed")
