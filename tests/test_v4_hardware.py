"""Laptop-only radio, update, privacy and chime regressions with synthetic inputs."""

import hashlib
import os
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from pod.bench.companion import BLANK, Companion
from pod.bench.radar import write_commands
from pod.ota.signed_bundle_verifier import DOMAIN, Updater, canonical
from pod.radar_fmcw import ChirpProfile, data_baud
from pod.telemetry.incident_ring_buffer import Event, IncidentRing
from protocol.hazard_packet import HazardPacket, Kind, State, Threat
from protocol.link_transport import WATCHDOG_US, RegulatoryComplianceError, Session
from scripts.hardware import validate_radar_profiles as profiles
from validation.hardware_v4 import chirp_screen, uart_screen, vehicle_radio


def test_gate2v_chirp_edges() -> None:
    check = chirp_screen()
    assert check["passed"] and check["programmed_ghz"] == [77, 81]
    assert check["rejected_ghz"] == [[76.5, 77.5], [80.5, 81.5]]
    bins = {row["name"]: row["range_bin_m"] for row in check["bench_profiles"]}
    assert bins["highway_long_range_150m"] == pytest.approx(0.798, abs=0.001)
    assert bins["monsoon_wet_clutter"] == bins["highway_long_range_150m"]
    assert bins["urban_dense_2w"] == pytest.approx(0.319, abs=0.001)


def test_candidate_mask_survives_a_bad_template(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    name = "highway_long_range_150m"
    rows = [line.replace("77.1", "76.5") for line in profiles.template(name)]
    candidate = tmp_path / f"{name}.cfg"
    candidate.write_text("\n".join(rows), encoding="ascii")
    monkeypatch.setattr(profiles, "template", lambda _: rows)
    with pytest.raises(ValueError, match="budget"):
        profiles.validate(candidate)


@pytest.mark.parametrize("start", [76.5, 80.99])
def test_illegal_profile_cannot_write_any_cli_bytes(start: float) -> None:
    class NoDevice:
        def write(self, data: bytes) -> int:
            pytest.fail(f"rejected command reached serial port: {data!r}")

        def readline(self) -> bytes:
            pytest.fail("no command should have been issued")

    profile = f"profileCfg 0 {start} 6 4 24 0 0 11 0 512 30000 0 0 30"
    with pytest.raises(RegulatoryComplianceError):
        write_commands(NoDevice(), ["sensorStop", profile])


@pytest.mark.parametrize("width", [True, 1e-25, float("inf")])
def test_chirp_invalid_or_unresolvable_bandwidth(width: float) -> None:
    with pytest.raises(RegulatoryComplianceError):
        ChirpProfile(bandwidth_ghz=width)


def test_gate2v_radio_and_fragmented_ti_stream() -> None:
    radio = vehicle_radio()
    assert radio["wifi_center_mhz"] == 5745
    assert radio["overlap_rejections"] == 3 * (6435 - 5915 + 1)
    assert radio["fallback"] and radio["no_6ghz"]
    assert radio["stale_inhibited"] and radio["capacity_inhibited"]
    uart = uart_screen()
    assert uart["passed"] and uart["malformed_rejections"] == 1
    assert (uart["header_bytes"], uart["side_info_bytes"], uart["packet_bytes"]) == (40, 8, 96)
    assert uart["cfg_baud"] == 115200 and uart["data_baud"] == [3125000, 921600]
    with pytest.raises(ValueError):
        data_baud(115200)


def test_signed_ota_failed_health_burns_version_across_restart(tmp_path: Path) -> None:
    key = Ed25519PrivateKey.generate()
    payload = {"roadvision.service": b"test service"}
    digests = {name: hashlib.sha256(body).hexdigest() for name, body in payload.items()}
    manifest = canonical(dict(target="rpi5", version=2, sha256=digests))
    signature = key.sign(DOMAIN + manifest)
    original = tmp_path / "A"
    original.mkdir()
    updater = Updater(tmp_path, key.public_key())
    updater.provision(1)
    with pytest.raises(InvalidSignature):
        updater.install(manifest, signature[:-1], payload, lambda _: True)
    assert not updater.install(manifest, signature, payload, lambda _: False)
    restarted = Updater(tmp_path, key.public_key())
    assert restarted.recover() == original
    with pytest.raises(ValueError, match="rollback"):
        restarted.install(manifest, signature, payload, lambda _: True)
    next_manifest = canonical(dict(target="rpi5", version=3, sha256=digests))
    assert restarted.install(
        next_manifest, key.sign(DOMAIN + next_manifest), payload, lambda _: True
    )
    assert restarted.recover() == tmp_path / "B"


def test_incident_seal_requires_authority_and_authenticates_the_snapshot() -> None:
    key = os.urandom(32)
    with pytest.raises(ValueError, match="authority"):
        IncidentRing(key, authorised=False)
    ring = IncidentRing(key, authorised=True)
    trigger = Event(100000, 11, -0.75, (), "ALIGNED", 0, False)
    frozen = ring.append(trigger)
    assert frozen and ring.read(frozen) == [trigger]
    with pytest.raises(InvalidTag):
        ring.read(frozen[:-1] + bytes([frozen[-1] ^ 1]))
    with pytest.raises(InvalidTag):
        IncidentRing(os.urandom(32), authorised=True).read(frozen)
    assert ring.snapshot == frozen


@pytest.mark.parametrize("ttc_ms,hz,on_us", [(2001, 1000, 100000), (2000, 2000, 125000)])
def test_chime_with_visual_inhibited_and_watchdog(ttc_ms: int, hz: int, on_us: int) -> None:
    session = Session()
    tones: list[int] = []
    images: list[bytes] = []
    peer = Companion(session, images.append, z100_daylight=lambda: False, pwm=tones.append)
    for seq, now in enumerate((100000, 140000), start=1):
        packet = HazardPacket(
            seq,
            now,
            State.NOMINAL_FUSION,
            threats=(Threat(Kind.FCW, 99, -500, 500, 1200, ttc_ms),),
            session_id=session.session_id,
            observed_us=now,
        )
        wire = packet.encode()
        assert peer.consume(wire, session.tag(wire), now)
        assert tones[-1] == hz
    # Refreshing the same alert must not restart the PWM cadence.
    peer.tick(100000 + on_us - 1)
    assert tones[-1] == hz
    peer.tick(100000 + on_us)
    assert tones[-1] == 0
    peer.tick(140000 + WATCHDOG_US + 1)
    assert not peer.accepted and tones[-1] == 0 and all(frame == BLANK for frame in images)


def test_board_inventory_without_kicad(monkeypatch: pytest.MonkeyPatch) -> None:
    """The source parser and audit cross-check must run even on headless CI."""
    import json
    import shutil

    from scripts.hardware import kicad_audit_v4 as audit

    monkeypatch.setattr(shutil, "which", lambda _: None)
    with pytest.raises(SystemExit, match="KiCad CLI required"):
        audit.main()
    report = json.loads((audit.ROOT / "docs/reports/twin_v4/kicad.json").read_bytes())
    assert report["fabrication_authorized"] is False
    assert report["physical_gate"] == "PHYSICAL_GATE_OPEN"
    for board in audit.BOARDS:
        path = audit.ROOT / "hardware/kicad" / board / f"{board}.kicad_pcb"
        counts, names = audit.pcb_inventory(path)
        assert counts == report["boards"][board]["pcb"]
        assert len(names) == counts["named_nets"]


def test_kicad_missing_exclusions_are_unknown() -> None:
    from scripts.hardware.kicad_audit_v4 import ignored_checks

    assert ignored_checks({"kicad_version": "9.0.2"}) is None
    assert ignored_checks({"ignored_checks": []}) == []
    assert ignored_checks({"ignored_checks": [{"key": "footprint_filter"}]}) == [
        "footprint_filter"
    ]
