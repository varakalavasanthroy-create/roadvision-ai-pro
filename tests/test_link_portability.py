"""Host timers measure scheduling pauses too. Never discard a slow observation."""

import asyncio
import hmac
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from pod.bench import edge, linux, platform_io
from pod.bench.companion import send
from pod.bench.gpio import Lines
from protocol.hazard_packet import HazardPacket, Kind, State, Threat
from protocol.link_transport import PacketBuffer, Session, fifo_priority
from scripts.hardware.validate_pinmux import load, serial_paths


def test_repeat_packets() -> None:
    raw = subprocess.check_output([sys.executable, "-m", "pod.bench.loop"], text=True, timeout=30)
    print(raw)
    data = json.loads(raw)
    assert data["count"] == 1000 and data["over_10ms"] == 0
    assert 0 < data["mean_ms"] <= data["max_ms"]
    assert 0 < data["p95_ms"] <= data["p99_ms"] <= data["max_ms"] < 10


def test_auth_padding_storage_and_reuse() -> None:
    session = Session(42)
    slot = PacketBuffer()
    backing = slot.data.obj
    for i, n in enumerate([4, 0, 1, 3, 2]):
        hazards = (Threat(Kind.FCW, 99, -500, 500, 1200, 3200),) * n
        snap = HazardPacket(
            i, i, State.NOMINAL_FUSION, threats=hazards, session_id=42, observed_us=i
        )
        slot.pack(snap, session)
        assert slot.data.obj is backing and slot.wire == snap.encode()
        assert not any(slot.wire[20 + 10 * n : 60])
        assert HazardPacket.decode(slot.wire) == snap
        assert (
            hmac.digest(session.key, b"RoadVision/ICD07/v2" + snap.encode(), "sha256") == slot.tag
        )


def test_inflight_write_guard_and_failure_release() -> None:
    slot = PacketBuffer()
    session = Session(42)
    packet = HazardPacket(1, 1, State.CRITICAL_FAULT, session_id=42, observed_us=1)

    class FailingPeer:
        async def write_gatt_char(self, char: str, data: bytes, *, response: bool) -> None:
            assert response and len(data) == 96
            with pytest.raises(ValueError, match="busy"):
                await send(self, session, packet, slot)
            raise TimeoutError

    with pytest.raises(TimeoutError):
        asyncio.run(send(FailingPeer(), session, packet, slot))
    assert not slot.busy


def test_windows_sil_and_guarded_live(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(platform_io, "sys", SimpleNamespace(platform="win32"))
    assert load()["uart"]["gnss"][0] == "/dev/ttyAMA0"
    with pytest.raises(ValueError):
        serial_paths("/dev/ttyAMA0", "/dev/ttyUSB1", "/dev/ttyUSB1")
    with pytest.raises(OSError, match="requires Linux"):
        Lines("/dev/gpiochip0", (1,), ())
    with pytest.raises(OSError, match="requires Linux"):
        edge.exposure("/dev/video0", "night", True)
    with pytest.raises(OSError, match="requires Linux"):
        linux.serial_probe(None, None, "/dev/ttyAMA0", 9600, 1)
    with pytest.raises(OSError, match="requires Linux"):
        platform_io.linux_driver("spidev")
    with fifo_priority() as active:
        assert not active
