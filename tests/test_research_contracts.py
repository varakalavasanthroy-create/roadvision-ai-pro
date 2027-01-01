"""Synthetic arrays only. No ML imports or acquisition from research datasets."""

import io
import json
import math
import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from cryptography.exceptions import InvalidTag

from glasses.hud_desktop_sim import DesktopHud
from glasses.optics.night import Pupil, psf_radius_mm, transmission_map, validate_lens
from mechanical.ansys.thermal_cfd.prepost import ROOT
from pod.bench.companion import BLANK, Companion
from pod.bench.loop import scenario
from pod.bench.streams import Landmark, Navigation
from pod.fusion_kalman import ODD_RANGE, warning_policy
from pod.perception_interfaces import (
    ReviewedModel,
    ThermalCamera,
    WindshieldTrial,
    uncertainty_score,
    wet_depth_advisory,
)
from pod.telemetry.incident_ring_buffer import Event, IncidentRing
from pod.vision_entropy import measurement_weights
from protocol.hazard_packet import HazardPacket, Kind, State, Threat, Weather
from protocol.link_transport import Receiver, Session, SimulatedLink
from sim.physics.atmosphere import radiation_fog, rain_loss_db
from sim.physics.geometry_ssd import wet_lead_s
from sim.physics.temple_network import steady_ears, study_rise_reductions
from virtual_gates.gate3v_human_factors import reaction


@pytest.mark.parametrize("psi", [20, 32, 40])
def test_horne_units_and_range_veto(psi: int) -> None:
    boundary = 0.8 * (10.35 * math.sqrt(psi) * 1.609344)
    assert wet_lead_s(boundary, True, psi) == 0
    assert wet_lead_s(boundary + 0.01, True, psi) == 0.8
    assert wet_lead_s(100, False, psi) == 0
    assert warning_policy(100, 0.35, rain_or_film=True, pressure_psi=psi).advisory == ODD_RANGE
    assert warning_policy(80, 0.35, rain_or_film=True, pressure_psi=32).horizon_s == pytest.approx(
        7.832, abs=0.005
    )
    assert wet_lead_s(70, True, None) == 1
    with pytest.raises(ValueError):
        wet_lead_s(80, True, 0)


def test_fusion_advisory_never_overrides_wet_veto() -> None:
    fusion, frames = scenario()
    for i, s in enumerate(frames):
        data = replace(
            s, profile="monsoon", pressure_psi=32, fix=replace(s.fix, speed_mps=80 / 3.6)
        )
        packet, hazards = fusion.step(data, data.at_us + 300)
        assert fusion.wet_advisory == "WET_HYDROPLANE_RISK"
        if i < 2:
            assert not packet.threats
        elif i == 4:
            assert packet.weather & Weather.WET_RADOME and not packet.threats
        else:
            assert packet.threats and all("WET_HYDROPLANE_RISK" in h.source_flags for h in hazards)


@pytest.mark.parametrize("m", [10, 100, 1000])
def test_spectral_fog(m: int) -> None:
    sd, md = (radiation_fog(m, d, m) for d in ("small", "medium"))
    assert sd[0] == md[0] == pytest.approx(0.05)
    assert 0 < sd[1] < md[1]
    assert rain_loss_db(50, m) == pytest.approx(2 * m * 1.132 * 50**0.7177 / 1000)
    with pytest.raises(ValueError):
        radiation_fog(m, "arbitrary", 100)


def test_thermal_literature_is_not_a_design_coefficient() -> None:
    assert study_rise_reductions() == pytest.approx((51.4, 65.3), abs=0.05)
    config = ROOT / "thermal_boundary_conditions.yaml"
    left, right = steady_ears(config, 38, 1000)
    assert left == pytest.approx(right) and left < 41
    assert steady_ears(config, 38, 1000, left_fraction=1)[0] > left
    assert max(steady_ears(config, 45, 1000)) > 43


@pytest.mark.parametrize(
    "medium,tint,vlt",
    [
        ("polarized_lcd", "neutral", 0.1),
        ("polarized_lcd", "neutral", 0.21),
        ("polarized_lcd", "neutral", 0.9),
        ("clear_waveguide", "yellow", 0.95),
        ("polarizer_free_lc", "neutral", 0.749),
        ("clear_waveguide", "neutral", 0.84),
    ],
)
def test_neutral_lens_budget(medium: str, tint: str, vlt: float) -> None:
    with pytest.raises(ValueError):
        validate_lens(vlt, medium, tint)
    validate_lens(0.85, "clear_waveguide", "neutral")


def test_psf_and_acr() -> None:
    assert psf_radius_mm(3.8, 20, 20) == 0
    assert psf_radius_mm(3.8, 20, 100000) == pytest.approx(1.9, abs=0.001)
    hotspot = np.zeros((65, 65))
    hotspot[32, 32] = 1.0
    mask = transmission_map(hotspot)
    assert 0.85 <= mask.min() < mask[32, 53] < mask[32, 60] <= 1
    for x in (0.25, 0.5, 0.75):
        t = transmission_map(np.full((65, 65), x))[32, 32]
        assert x * t == pytest.approx(x - 0.15 * x**2)
    pupil = Pupil(10, 3.8, 1)
    assert pupil.acr(100, 9, 1, 0.9) == pytest.approx(10)
    assert replace(pupil, diameter_mm=6.5).acr(100, 9, 1, 0.9) < 10
    with pytest.raises(ValueError):
        pupil.acr(40010, 9, 1, 0.9)


def test_z100_day_permit_and_independent_sound_timeout() -> None:
    session = Session()
    light = [True]
    pixels: list[bytes] = []
    hz: list[int] = []
    peer = Companion(session, pixels.append, z100_daylight=lambda: light[0], pwm=hz.append)
    msg = HazardPacket(
        1,
        1000,
        State.NOMINAL_FUSION,
        threats=(Threat(Kind.FCW, 99, 20, 110, 1000, 1100),),
        session_id=session.session_id,
        observed_us=1000,
    )
    raw = msg.encode()
    assert peer.consume(raw, session.tag(raw), 5000) and hz[-1] == 2000 and pixels[-1] != BLANK
    light[0] = False
    peer.tick(5100)
    assert pixels[-1] == BLANK and hz[-1] == 2000
    peer.tick(156000)
    assert hz[-1:] == [0]
    later = replace(msg, seq=2, tx_us=200000, observed_us=200000)
    other = Companion(session, pixels.append, z100_daylight=lambda: False, pwm=hz.append)
    raw = later.encode()
    assert other.consume(raw, session.tag(raw), 201000) and pixels[-1] == BLANK and hz[-1] == 2000
    assert not other.consume(raw, session.tag(raw), 202000) and hz[-1:] == [0]


@pytest.mark.parametrize(
    ("code", "expected", "glyph"),
    [
        ("D20", Kind.GLYPH_SURFACE_CRACK_D20, "CRACK D20"),
        ("D40", Kind.POTHOLE, "POTHOLE"),
        ("speed_breaker", Kind.GLYPH_SPEED_BREAKER, "SPEED BREAKER"),
    ],
)
def test_surface_uses_existing_low_priority_slot(code: str, expected: Kind, glyph: str) -> None:
    fusion, frames = scenario()
    for s in frames[:3]:
        mapped = tuple(replace(b, label=code) for b in s.objects)
        data = replace(
            s, objects=mapped, profile="highway", light="day", fix=replace(s.fix, speed_mps=8)
        )
        packet, _ = fusion.step(data, s.at_us + 100)
    assert packet.threats and all(t.kind == expected for t in packet.threats)
    surface = packet.threats[0]
    for alerts in [(surface,), (surface, replace(surface, kind=Kind.FCW))]:
        link = SimulatedLink()
        hud = DesktopHud(Receiver(link.session))
        rx = link.transmit(replace(packet, session_id=link.session.session_id, threats=alerts))
        assert rx and hud.receiver.accept(rx, rx.at_us)
        frame = hud.tick(rx.at_us, 37, 37, 200)
        assert (frame.chime == "surface-soft") == (len(alerts) == 1)
        assert len(frame.glyphs) == 1
        assert (frame.glyphs[0].name == glyph) == (len(alerts) == 1)


def test_no_flat_image_or_wet_radar_weight() -> None:
    textured = np.arange(256, dtype=np.uint8).reshape(16, 16)
    flat = np.zeros_like(textured)
    assert measurement_weights(np.stack([textured] * 3, axis=2), textured)["rgb"] == 0.5
    assert measurement_weights(textured, textured, flat) == {"rgb": 0.5, "radar": 0.5, "lwir": 0}
    assert measurement_weights(flat, textured, textured, radar_blocked=True)["lwir"] == 1
    assert sum(measurement_weights(flat, flat).values()) == 0
    assert measurement_weights(textured, flat, textured, optical_blocked=True)["rgb"] == 0


def test_thermal_contract_and_review_only_depth(tmp_path: Path) -> None:
    ThermalCamera(640, 512, 24, 30).validate(80)
    with pytest.raises(ValueError):
        ThermalCamera(160, 120, 50, 8.7).validate(40.1)
    p = tmp_path / "fixture"
    p.touch()
    model = ReviewedModel("Depth-Anything-V2-Small", p, "rgb", (1, 3, 640, 640), "synthetic-test")
    assert wet_depth_advisory(model, 2, blocked=True, metric_scale_m=None) is None
    assert wet_depth_advisory(model, 2, blocked=True, metric_scale_m=8) == 4
    assert wet_depth_advisory(model, 2, blocked=False, metric_scale_m=8) is None
    with pytest.raises(ValueError, match="unrepresentable"):
        wet_depth_advisory(model, 1e-320, blocked=True, metric_scale_m=8)


def test_mask_glare_and_glance() -> None:
    a = np.array([[True, False]])
    assert uncertainty_score(a, ~a, ~a) == 1
    assert uncertainty_score(a, ~a, a) == 0
    assert WindshieldTrial(50000, 9.9, 100, 72).recall() == 0.72
    with pytest.raises(ValueError):
        WindshieldTrial(50000, -0.1, 0, 1).recall()
    f = io.StringIO()
    for glance in (1.999, 2, None):
        reaction(f, 1, 1, 100, 500000, simulated=True, glance_s=glance)
    assert [json.loads(x)["glance_ok"] for x in f.getvalue().splitlines()] == [True, False, None]


def test_encrypted_reporting_and_local_geofence() -> None:
    ring = IncidentRing(os.urandom(32), authorised=True)
    frozen = ring.append(Event(100, 20, -0.7, (), "ALIGNED", 2, False))
    assert frozen
    message = ring.envelope(frozen)
    assert b"ALIGNED" not in message and ring.report(message)["vehicle_speed_kmh"] == 72
    schema = json.loads(Path("pod/telemetry/incident.schema.json").read_text())
    assert (
        set(json.loads(message)) == set(schema["required"]) and not schema["additionalProperties"]
    )
    with pytest.raises(ValueError):
        ring.report(message[:-1] + b',"route":[]}')
    with pytest.raises(InvalidTag):
        ring.report(message[:-4] + (b"1" if message[-4] != 49 else b"0") + message[-3:])
    nav = Navigation((Landmark(12, 77, "nh_blackspot"),))
    assert not nav.lookup(13, 77)
    fusion, frames = scenario()
    s = frames[0]
    data = replace(s, fix=replace(s.fix, near=nav.lookup(12, 77)), light="day")
    packet, _ = fusion.step(data, s.at_us + 100)
    assert not packet.threats and fusion.geofence_advisory == "NH_BLACKSPOT_AHEAD"
