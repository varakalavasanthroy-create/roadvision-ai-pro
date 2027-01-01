"""Ephemeral keys only. Signatures are checked by the production verifier."""

import hashlib
import os
from pathlib import Path
from typing import Any

import pytest
from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from pod.ota.signed_bundle_verifier import DOMAIN, Updater, canonical, verify
from pod.telemetry.incident_ring_buffer import Event, IncidentRing


def signed(
    key: Ed25519PrivateKey, files: dict[str, bytes], version: int = 1, target: str = "rpi5"
) -> tuple[bytes, bytes, dict[str, bytes]]:
    manifest = canonical(
        dict(
            version=version,
            target=target,
            sha256={name: hashlib.sha256(v).hexdigest() for name, v in files.items()},
        )
    )
    return manifest, key.sign(DOMAIN + manifest), files


@pytest.mark.parametrize(
    ("kind", "name"),
    [
        ("cpuapp", "app.signed.bin"),
        ("rpi5", "detector.onnx"),
        ("rpi5", "detector.hef"),
        ("rpi5", "roadvision.service"),
    ],
)
def test_signature(kind: str, name: str) -> None:
    key = Ed25519PrivateKey.generate()
    pub = key.public_key()
    msg, sig, files = signed(key, {name: b"fixture"}, target=kind)
    assert verify(pub, msg, sig, files, target=kind, floor=0) == 1
    for bad in (msg + b" ", msg.replace(b'"version":1', b'"version":2')):
        with pytest.raises(InvalidSignature):
            verify(pub, bad, sig, files, target=kind, floor=0)
    with pytest.raises(InvalidSignature):
        verify(pub, msg, bytes(64), files, target=kind, floor=0)
    with pytest.raises(ValueError):
        verify(pub, msg, sig, {name: b"changed"}, target=kind, floor=0)
    with pytest.raises(ValueError):
        verify(pub, msg, sig, files, target=kind, floor=1)
    with pytest.raises(ValueError):
        verify(pub, msg, sig, files, target="unknown", floor=0)
    with pytest.raises(ValueError):
        verify(pub, *signed(key, {"../" + name: b"x"}, target=kind), target=kind, floor=0)


def test_ab(tmp_path: Path) -> None:
    key = Ed25519PrivateKey.generate()
    u = Updater(tmp_path, key.public_key())
    (tmp_path / "A").mkdir()
    u.provision(0)
    name = "detector.hef"
    assert u.install(*signed(key, {name: b"new"}), lambda d: (d / name).read_bytes() == b"new")
    assert u.recover().name == "B"
    assert not u.install(*signed(key, {name: b"bad"}, 3), lambda d: False)
    assert (u.recover() / name).read_bytes() == b"new"
    with pytest.raises(ValueError):
        u.install(*signed(key, {name: b"older"}, 2), lambda d: True)

    def fail(path: Path) -> bool:
        raise TimeoutError

    with pytest.raises(TimeoutError):
        u.install(*signed(key, {name: b"later"}, 4), fail)
    assert u.recover().name == "B"
    u._select("A", 5, True)  # power removed between activation and health response
    assert Updater(tmp_path, key.public_key()).recover().name == "B"
    with pytest.raises(ValueError):
        u.install(*signed(key, {name: b"replay"}, 5), lambda d: True)


@pytest.mark.parametrize(("g", "decision"), [(-0.61, 0), (0.0, 2)])
def test_freeze(g: float, decision: int) -> None:
    key = os.urandom(32)
    recorder = IncidentRing(key, authorised=True)
    for i in range(2600):
        assert recorder.append(Event(i * 25000, 15, -0.6, (), "ALIGNED", 1, False)) is None
    event = Event(65_000_000, 15, g, ((12.5, 1.1, 2.3),), "CAL_DEGRADED", decision, True)
    blob = recorder.append(event)
    assert blob and b"CAL_DEGRADED" not in blob and b"ALIGNED" not in blob
    assert recorder.append(event) is None and recorder.snapshot == blob
    frames = IncidentRing(key, authorised=True).read(blob)
    assert len(frames) == 2400 and frames[0].at_us == 5_025_000 and frames[-1] == event
    with pytest.raises(InvalidTag):
        recorder.read(blob[:-1] + bytes([blob[-1] ^ 1]))
    with pytest.raises(InvalidTag):
        IncidentRing(os.urandom(32), authorised=True).read(blob)


def test_no_raw_data() -> None:
    key = os.urandom(32)
    with pytest.raises(ValueError):
        IncidentRing(key, authorised=False)
    with pytest.raises(ValueError):
        IncidentRing(key[:16], authorised=True)
    ring = IncidentRing(key, authorised=True)
    with pytest.raises(ValueError):
        ring.append(Event(0, 1, 0, (), "license plate", 0, True))
    pixels: Any = b"raw image"
    with pytest.raises(ValueError):
        ring.append(Event(1, 2, 3, pixels, "ALIGNED", 1, False))


def test_icd_freeze() -> None:
    from protocol.hazard_packet import HazardPacket, Kind, State, Threat

    recorder = IncidentRing(os.urandom(32), authorised=True)
    for i, ttc in enumerate([2001, 2000]):
        packet = HazardPacket(
            i + 1,
            1000 + i * 25000,
            State.NOMINAL_FUSION,
            threats=(Threat(Kind.FCW, 98, 0, 200, 1000, ttc),),
            session_id=42,
            observed_us=1000 + i * 25000,
        )
        blob = recorder.record(
            packet,
            speed_mps=20,
            longitudinal_g=0,
            tracks=((20, 0, 10),),
            calibration="ALIGNED",
            glare=True,
        )
        if i == 0:
            assert blob is None
        else:
            assert blob and [e.fcw for e in recorder.read(blob)] == [1, 2]
