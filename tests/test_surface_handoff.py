"""ICD-07 mixed-priority snapshots, paired hot standby and lab privileges."""

import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from glasses.hud_desktop_sim import GLYPHS, DesktopHud
from protocol.hazard_packet import SURFACE_KINDS, HazardPacket, Kind, State, Threat, surface_kind
from protocol.link_transport import Bearer, Receiver, RegulatoryComplianceError, SimulatedLink
from scripts.prepare_road_datasets import validate_surface_annotation, validate_surface_labels
from virtual_gates.gate1v_optics_heat import optics


def snapshot(link: SimulatedLink, seq: int, *kinds: Kind) -> HazardPacket:
    t = seq * 40000
    return HazardPacket(
        seq,
        t,
        State.NOMINAL_FUSION,
        threats=tuple(Threat(k, 99, -400 if k == Kind.FCW else 400, 50, 500, 1000) for k in kinds),
        session_id=link.session.session_id,
        observed_us=t,
    )


@pytest.mark.parametrize("kind", SURFACE_KINDS)
@pytest.mark.parametrize("order", ["first", "last", "alone"])
def test_surface_yields_both_modalities(kind: Kind, order: str) -> None:
    link = SimulatedLink()
    hud = DesktopHud(Receiver(link.session))
    kinds = {"first": (kind, Kind.FCW), "last": (Kind.FCW, kind), "alone": (kind,)}[order]
    rx = link.transmit(snapshot(link, 1, *kinds))
    assert rx and hud.receiver.accept(rx, rx.at_us)
    frame = hud.tick(rx.at_us, 38, 38, 500)
    (glyph,) = frame.glyphs
    assert (glyph.name, frame.chime) == (
        (GLYPHS[kind], "surface-soft") if order == "alone" else ("❯", "left")
    )
    assert hud.tick(rx.at_us, 43, 38, 500).hard_shutdown


def test_surface_mask_and_metadata_contract() -> None:
    report = optics()
    assert report["surface_layouts"] == 6 and report["foveal_px"] == 0
    assert 6 <= report["inner_deg"] <= report["outer_deg"] <= 10
    assert validate_surface_labels({"D40": 3, "D20": 2}) == {
        "pothole": (Kind.POTHOLE, 3),
        "alligator_crack": (Kind.GLYPH_SURFACE_CRACK_D20, 2),
    }
    assert surface_kind("speed_breaker") == Kind.GLYPH_SPEED_BREAKER
    with pytest.raises(ValueError):
        surface_kind("D00")
    invalid_cases: list[dict[str, int]] = [{"D10": 1}, {"D40": True}, {"D20": -1}, {}]
    for invalid in invalid_cases:
        with pytest.raises(ValueError):
            validate_surface_labels(invalid)


@pytest.mark.parametrize("code,wire_id", [("D20", 7), ("D40", 3)])
def test_unapproved_proposals_stay_outside_training(code: str, wire_id: int) -> None:
    record = validate_surface_annotation(code, [10, 20, 90, 30], 100, 50)
    assert record["glyph_id"] == wire_id and record["advisory_only"] == (code == "D20")
    assert record["included_in_corpus"] is False and "category_id" not in record
    for bad in ([0, 0, 0, 2], [10, 20, 91, 30], [1, float("nan"), 2, 2]):
        with pytest.raises(ValueError):
            validate_surface_annotation(code, bad, 100, 50)
    with pytest.raises(ValueError):
        validate_surface_annotation(code, [0, 0, 2, 2], -1, 50)


def test_central_hysteresis_and_continuous_urgent_fcws() -> None:
    link = SimulatedLink()
    rx = Receiver(link.session)
    for n in range(1, 251):
        # A brief recovery probe, then renewed loss before three good opportunities.
        online = n < 40 or n == 50 or n >= 60
        packet = snapshot(link, n, *SURFACE_KINDS, Kind.FCW)
        delivery = link.transmit(packet, wifi=online)
        assert delivery and delivery.at_us - packet.tx_us < 10000
        assert delivery.bearer == (Bearer.BLE if 40 <= n < 62 else Bearer.WIFI)
        assert link.central.on_ble == (41 <= n < 62)
        assert not rx.accept(replace(delivery, tag=bytes(32)), delivery.at_us)
        assert rx.accept(delivery, delivery.at_us) and rx.packet == packet
        assert not rx.accept(delivery, delivery.at_us)
    assert link.meter.delivered == 250


def test_inhibited_or_illegal_bearers_cannot_rescue() -> None:
    link = SimulatedLink()
    rx = Receiver(link.session)
    first = link.transmit(snapshot(link, 1, Kind.FCW))
    assert first and rx.accept(first, first.at_us)
    assert not link.transmit(snapshot(link, 2, Kind.FCW), ble_only=True, ble=False, usb=True)
    assert not link.transmit(snapshot(link, 3, Kind.FCW), wifi=False, ble=False)
    assert link.inhibited and rx.stale(first.at_us + 150001)
    link.wifi_center_mhz = 6115
    with pytest.raises(RegulatoryComplianceError):
        link.transmit(snapshot(link, 4, Kind.FCW), wifi=False)


@pytest.mark.parametrize("platform,code", [("win32", 1314), ("win32", 5), ("linux", 1314)])
def test_only_lab_privilege_error_skips(
    platform: str,
    code: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    file_symlink: Callable[[Path, Path], None],
) -> None:
    def denied(*args: object) -> None:
        class LabError(PermissionError):
            winerror = code

        raise LabError()

    monkeypatch.setattr(Path, "symlink_to", denied)
    monkeypatch.setattr(sys, "platform", platform)
    if platform == "win32" and code == 1314:
        with pytest.raises(pytest.skip.Exception, match="1314"):
            file_symlink(tmp_path, tmp_path)
    else:
        with pytest.raises(PermissionError):
            file_symlink(tmp_path, tmp_path)
