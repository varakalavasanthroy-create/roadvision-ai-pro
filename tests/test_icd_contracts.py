"""Execute the machine-readable examples in all twelve interface contracts."""
import json
import re
from pathlib import Path
from typing import Any

import pytest

from pod.fusion_kalman import KalmanTracker, alert_allowed
from pod.time_sync import holdover_error_ms
from protocol.hazard_packet import HazardPacket, Kind, State, Threat

DOCS = Path(__file__).resolve().parents[1] / "docs" / "icd"
FIELDS = ("Producer", "Consumer", "Units", "Clock domain", "Validity flags",
          "Failure/inhibition behavior", "Version/compatibility policy", "Traceability")


def evaluate(number: int, args: list[Any]) -> object:
    # Reference predicates cover interfaces still awaiting hardware or later-stage software.
    if number == 1:
        previous, current, valid = args
        if not valid or current <= previous:
            return "reject"
        return "accept" if current == previous + 1 else "gap"
    if number == 2:
        hz, samples, blocked, ambiguous = args
        assert samples == 3
        return None if blocked or ambiguous else KalmanTracker(frame_rate_hz=hz).confirmation_ms
    if number == 3:
        e0, drift, elapsed = args
        return holdover_error_ms(e0, drift, elapsed) < 1
    if number == 4:
        age, skew, valid = args
        return valid and 0 <= age <= 10_000 and abs(skew) < 1000
    if number == 5:
        probability, age, healthy = args
        return healthy and 0 <= probability <= 1 and 0 <= age <= 150_000
    if number == 6:
        kind, speed, imminent = args
        return alert_allowed(Kind[kind], speed, imminent=imminent)
    if number == 7:
        seq, tx, observed, active = args
        threats = (Threat(Kind.FCW, 100, 0, 100, 200, 500),) if active else ()
        packet = HazardPacket(seq, tx, State.NOMINAL_FUSION, threats=threats,
                              session_id=0x01020304, observed_us=observed)
        return packet.encode().hex()
    if number == 8:
        return 0 <= args[0] < 15_000
    if number == 9:
        left, right = args
        hot = max(left, right)
        if abs(left - right) > 8 or hot >= 43:
            return "off"
        if hot >= 42.3:
            return "audio"
        return "ble_dim" if hot >= 41.5 else "normal"
    if number == 10:
        verified, compatible, version, floor, healthy = args
        if not verified or not compatible or version < floor:
            return "reject"
        return "commit" if healthy else "recover"
    if number == 11:
        authorized, current, redacted, audio = args
        return authorized and current and redacted and not audio
    if number == 12:
        keyed, retained, current, yaw, pitch = args
        return keyed and retained and current and max(abs(yaw), abs(pitch)) <= 0.5
    raise AssertionError(number)


@pytest.mark.parametrize("number", range(1, 13), ids=[f"ICD-{n:02}" for n in range(1, 13)])
def test_frozen_contract(number: int) -> None:
    path, = DOCS.glob(f"ICD-{number:02}_*.md")
    text = path.read_text("utf8")
    for field in FIELDS:
        assert re.search(rf"^\| {re.escape(field)} \| \S.+ \|$", text, re.M), field
    block, = re.findall(r"```json\n(.*?)\n```", text, re.S)
    cases = json.loads(block)
    assert len(cases) >= 2
    for case in cases:
        assert evaluate(number, case["input"]) == case["expected"], case
