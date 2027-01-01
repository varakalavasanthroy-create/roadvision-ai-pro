"""Lumped RC screen, electrical turn-off and head-fixed luminance budget."""

import math
import re
import shutil
import subprocess
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from glasses.hud_desktop_sim import SURFACE_STROKES, DesktopHud
from glasses.optics.night import Pupil, psf_radius_mm, transmission_map, validate_lens
from mechanical.ansys.thermal_cfd.prepost import ROOT
from pod.bench.companion import HEIGHT, PX_PER_DEG, WIDTH, peripheral
from pod.bench.sensors import ThermalGuard
from protocol.hazard_packet import SURFACE_KINDS, HazardPacket, Kind, State, Threat
from protocol.link_transport import Receiver, SimulatedLink
from sim.physics.temple_network import steady_ears, study_rise_reductions
from virtual_gates import result


def transient(cabin: float, sun: float, *, regulated: bool, dt: float = 0.25) -> dict[str, Any]:
    """Brow and temple contact nodes, coupled through the sleeve. Integrate 15 minutes."""
    cfg = yaml.safe_load((ROOT / "thermal_boundary_conditions.yaml").read_bytes())
    alloy, resin = (cfg["materials"][name] for name in ("AZ91D", "TR90"))
    rb = cfg["brow_length_m"] / (cfg["brow_area_m2"] * alloy["k_w_mk"])
    rt = cfg["sleeve_thickness_m"] / (cfg["contact_area_m2"] * resin["k_w_mk"])
    ga = 1 / (rb + 1 / cfg["air_conductance_w_k"])
    cb = 0.015 * alloy["cp_j_kgk"]
    ct = 0.008 * resin["cp_j_kgk"]
    solar = sun * cfg["contact_area_m2"] * 0.25
    power = max(cfg["power_w"])
    brow = contact = 38.0
    peak = contact
    ladder = ThermalGuard()
    transitions: dict[str, float] = {}
    for i in range(round(900 / dt)):
        mode = ladder.update(round(i * dt * 1e6), (contact, contact))
        transitions.setdefault(mode, i * dt)
        # Separate the full-power counterfactual from the C supervisor's ambient veto.
        watts = power
        if regulated:
            watts = min(
                power,
                (41 - cabin - cfg["uncertainty_c"]) / (rb + rt + 1 / cfg["air_conductance_w_k"]),
            )
            if contact >= 40.5:
                watts = min(watts, 0.50)
            if mode == "audio":
                watts = 0.19
            if mode == "off" or cabin > 38:
                watts = 0.0
        transfer = (brow - contact) / rt
        brow += dt * (watts + solar - ga * (brow - cabin) - transfer) / cb
        contact += dt * (transfer - 0.06 * (contact - 36)) / ct
        peak = max(peak, contact)
    return dict(
        cabin_c=cabin,
        solar_w_m2=sun,
        contact_peak_c=peak,
        upper_c=peak + cfg["uncertainty_c"],
        transitions_s=transitions,
        final_w=watts,
    )


def cutoff() -> dict[str, Any]:
    # RC gate discharge to Voff, then 1% rail and independent light-decay reserve.
    rc_ms = 1000 * (10000 * 47e-9 * math.log(3.3 / 0.9) + 100 * 4.7e-6 * math.log(100))
    spice = shutil.which("ngspice")
    measured = None
    rail_ms = 1000 * 100 * 4.7e-6 * math.log(100)
    if spice:
        proc = subprocess.run(
            [spice, "-n", "-b", str(Path(__file__).with_name("cutoff.cir"))],
            text=True,
            capture_output=True,
            check=True,
            timeout=15,
        )
        match = re.search(r"^cutoff\s*=\s*([.0-9eE+-]+)", proc.stdout, re.M)
        rail = re.search(r"^rail_trip\s*=\s*([.0-9eE+-]+)", proc.stdout, re.M)
        if not rail or not math.isclose(float(rail[1]) * 1000, rail_ms, rel_tol=0.01):
            raise ValueError("rail-fault blanking differs from circuit estimate")
        rail_ms = float(rail[1]) * 1000
        if not match:
            raise ValueError("missing ngspice turn-off measurement")
        measured = float(match[1]) * 1000
        if not math.isclose(measured, rc_ms, rel_tol=0.01):
            raise ValueError("turn-off circuit differs from RC estimate")
    return dict(
        rail_trip_ms=rail_ms,
        rc_ms=rc_ms,
        spice_ms=measured,
        worst_ms=max(rc_ms * 1.1 * 1.2, measured or 0) + 2,
    )


def radii(bitmap: bytes) -> np.ndarray[Any, np.dtype[np.float64]]:
    y, x = np.nonzero(np.unpackbits(np.frombuffer(bitmap, np.uint8)).reshape(HEIGHT, WIDTH))
    distances: np.ndarray[Any, np.dtype[np.float64]] = (
        np.hypot(x - WIDTH / 2, y - HEIGHT / 2) / PX_PER_DEG
    )
    return distances


def disk_leak(pupil_mm: float, mask_radius_mm: float) -> float:
    """Centered opaque disk, uniform defocus PSF. Analysis only, no active dimmer.

    Hu et al., eqs. 7–8 https://arxiv.org/pdf/2304.07013
    Integrating the unmasked part of the disk gives the residual fraction.
    """
    if not (math.isfinite(pupil_mm) and pupil_mm > 0 and 0 <= mask_radius_mm < math.inf):
        raise ValueError("invalid aperture")
    return 1 - min(1.0, 2 * mask_radius_mm / pupil_mm) ** 2


def retinal_acr(
    pupil_mm: float, ambient_nits: float, transmittance: float, *, reference_nits: float
) -> float:
    """Rutz eq. 17, https://arxiv.org/pdf/2412.00831.

    Constant captured scan flux, referenced to a 4 mm pupil. Limit this
    comparison to the paper's pupil range. It does not qualify a waveguide.
    """
    if not (
        2.5 <= pupil_mm <= 4
        and 0 < ambient_nits < math.inf
        and 0 < transmittance <= 1
        and 0 <= reference_nits < math.inf
    ):
        raise ValueError("outside retinal comparison range")
    return reference_nits * (4 / pupil_mm) ** 2 / (transmittance * ambient_nits)


def visual_permitted(*, display: str, light: str, vlt: float, yellow_tint: bool) -> bool:
    """Candidate screening only. Model 515 restriction applies even at full VLT.

    See docs/ARCH_C_FIELD_READINESS.md and https://pubmed.ncbi.nlm.nih.gov/31369054/
    """
    if yellow_tint is not False or not 0.85 <= vlt <= 1:
        return False
    if display == "Z100-515":
        return light == "day"
    return display == "gen2-sil" and light in {"day", "twilight", "night"}


def optics() -> dict[str, Any]:
    rings = []
    for n in range(1, 5):
        for signs in product((-1, 1), repeat=n):
            objects = tuple(Threat(Kind.FCW, 99, s * 500, 500, 1200, 3200) for s in signs)
            frame = peripheral(
                HazardPacket(
                    1, 0, State.NOMINAL_FUSION, threats=objects, session_id=42, observed_us=0
                )
            )
            ring = radii(frame)
            if len(ring) != 58 * len(set(signs)):
                raise ValueError("missing peripheral glyph")
            rings.append(ring)
    # The desktop receiver uses the C stroke geometry, separate from the
    # FCW-only companion. Rasterize each real layout at the same resolution.
    surface_rings = []
    for kind, sign in product(SURFACE_KINDS, (-1, 1)):
        link = SimulatedLink()
        hud = DesktopHud(Receiver(link.session))
        packet = HazardPacket(
            1,
            0,
            State.NOMINAL_FUSION,
            threats=(Threat(kind, 99, sign * 500, 100, 0, 0),),
            session_id=link.session.session_id,
            observed_us=0,
        )
        rx = link.transmit(packet)
        if rx is None or not hud.receiver.accept(rx, rx.at_us):
            raise ValueError("missing surface packet")
        (glyph,) = hud.tick(rx.at_us, 37, 37, 200).glyphs
        points = SURFACE_STROKES[glyph.name]
        mask = np.zeros((HEIGHT, WIDTH), dtype=np.uint8)
        for a, b in zip(points[:-1], points[1:], strict=True):
            offsets = np.linspace(a, b, 64) + [glyph.x_deg, glyph.y_deg]
            x, y = np.rint(offsets * PX_PER_DEG).astype(int).T
            mask[HEIGHT // 2 + y, WIDTH // 2 + x] = 1
        surface_rings.append(radii(np.packbits(mask).tobytes()))
    all_pixels = np.concatenate(rings + surface_rings)
    vlt = 0.97 * 0.94 * 0.95
    # Weber contrast of a 15 nit glyph. Scatter coefficient is assumed, not measured.
    contrast = [
        15 / (vlt * 2 + lux * 1.0e-4 * (pupil / 5) ** 2)
        for pupil, lux in product((5, 5.5, 6, 6.5), (0, 50000))
    ]
    return dict(
        layouts=len(rings),
        centered_psf_leak=disk_leak(3.8, 0.95),
        retinal_acr=[retinal_acr(p, 2, vlt, reference_nits=15) for p in (2.5, 3, 3.5, 4)],
        model515_evening_block=all(
            not visual_permitted(display="Z100-515", light=t, vlt=vlt, yellow_tint=False)
            for t in ("twilight", "night")
        ),
        tint_rejected=not visual_permitted(
            display="gen2-sil", light="night", vlt=vlt, yellow_tint=True
        ),
        surface_layouts=len(surface_rings),
        vlt=vlt,
        min_weber=min(contrast),
        foveal_px=int(np.sum(all_pixels <= 5)),
        inner_deg=float(all_pixels.min()),
        outer_deg=float(all_pixels.max()),
    )


def run() -> dict[str, Any]:
    grid = list(product((38, 41, 43, 45), (800, 900, 1000)))
    governed = [transient(c, s, regulated=True) for c, s in grid]
    full = [transient(c, s, regulated=False) for c, s in grid]
    upper = max(case["upper_c"] for case in full if case["cabin_c"] == 38)
    guard = ThermalGuard()
    modes = [guard.update(i, (v, v)) for i, v in enumerate((41.49, 41.5, 42.3, 43, 36))]
    circuit, light = cutoff(), optics()
    cfg = ROOT / "thermal_boundary_conditions.yaml"
    dual = max(steady_ears(cfg, 38, 1000))
    unilateral = max(steady_ears(cfg, 38, 1000, left_fraction=1))
    metal = max(steady_ears(cfg, 38, 1000, conductive_temple=True))
    reference = study_rise_reductions()
    validate_lens(light["vlt"], "clear_waveguide", "neutral")
    hotspot = np.zeros((65, 65))
    hotspot[32, 32] = 1
    minimum = float(transmission_map(hotspot).min())
    blur = psf_radius_mm(3.8, 20, 100000)
    contrast = [Pupil(0, d, 1).acr(0, 15, 1, light["vlt"]) for d in (3.8, 5, 6.5)]
    return result(
        dict(
            resistance=dual < min(unilateral, metal)
            and dual <= 41
            and tuple(round(x, 1) for x in reference) == (51.4, 65.3),
            night=minimum >= 0.85
            and 1.89 < blur <= 1.9
            and contrast[0] > contrast[1] > contrast[2] > 0,
            nominal=upper <= 41.1,
            ambient_inhibit=all(case["final_w"] == 0 for case in governed if case["cabin_c"] > 38),
            d2=modes == ["normal", "dim", "audio", "off", "off"]
            and "off" in full[-1]["transitions_s"],
            cutoff=0 < circuit["worst_ms"] <= 8 and 0 < circuit["rail_trip_ms"] <= 8,
            vlt=light["vlt"] >= 0.85,
            visibility_floor=light["vlt"] >= 0.75,
            optical_restrictions=light["model515_evening_block"] and light["tint_rejected"]
            and 0 < light["centered_psf_leak"] < 1
            and min(light["retinal_acr"]) > 0,
            glyphs=6 <= light["inner_deg"] <= light["outer_deg"] <= 10
            and light["min_weber"] >= 1
            and light["foveal_px"] == 0,
        ),
        steady_c=dict(dual=dual, unilateral=unilateral, metal=metal),
        published_rise_reductions_pct=reference,
        psf_radius_mm=blur,
        min_transmission=minimum,
        scan_acr=contrast,
        nominal_upper_c=upper,
        regulated=governed,
        full_power_stress=full,
        ladder=modes,
        circuit=circuit,
        optics=light,
    )
