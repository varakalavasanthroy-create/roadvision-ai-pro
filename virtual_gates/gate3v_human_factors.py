"""Headless trial controller. Supplying a CARLA world is explicit and optional."""

import json
import math
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, TextIO

import numpy as np

from glasses.hud_desktop_sim import DesktopHud
from pod.bench.companion import BLANK, HEIGHT, PX_PER_DEG, WIDTH, Companion
from pod.vision_entropy import VisionMonitor, measurement_weights, optical_score
from protocol.hazard_packet import HazardPacket, Kind, State, Threat
from protocol.link_transport import Receiver, SimulatedLink
from sim.replay.adverse_weather_sim import pothole_policy, street_image
from tools.run10c.indian_odd import WEATHER
from virtual_gates import BADGE, result

CONDITIONS = ("clear", "dense_fog", "monsoon", "glare")


def glance_screen(durations_s: tuple[float, ...]) -> bool:
    """RoadVision G3 limits supersede the broader 2 s distraction screen.

    Glances must be measured independently of brake response time.
    https://www.nhtsa.gov/sites/nhtsa.gov/files/documents/812360_humanfactorsdesignguidance.pdf
    """
    if not durations_s or not all(0 < x < 2 for x in durations_s):
        return False
    return max(durations_s) < 1.5 and math.fsum(durations_s) / len(durations_s) < 1.0


@contextmanager
def carla_trial(world: Any, condition: str) -> Iterator[None]:
    """Own a dedicated simulator world only for the trial. Restore even on abort."""
    if condition not in CONDITIONS:
        raise ValueError("unknown trial")
    original = world.get_weather()
    settings = world.get_settings()
    current = world.get_settings()
    weather = world.get_weather()
    controls = dict(
        precipitation=0, wetness=0, precipitation_deposits=0, fog_density=0, sun_altitude_angle=45
    )
    if condition in WEATHER:
        controls.update(WEATHER[condition][0])
    for key, value in controls.items():
        setattr(weather, key, value)
    current.synchronous_mode = True
    current.fixed_delta_seconds = 0.025
    try:
        world.apply_settings(current)
        world.set_weather(weather)
        yield
    finally:
        try:
            world.set_weather(original)
        finally:
            world.apply_settings(settings)


def reaction(
    stream: TextIO,
    slot: int,
    trial: int,
    onset_us: int,
    response_us: int | None,
    *,
    simulated: bool,
    licensed: bool = False,
    consent: bool = False,
    glance_s: float | None = None,
) -> float | None:
    """Pseudonymous seat and trial numbers only. Timestamp misses explicitly."""
    if not simulated and not (licensed and consent):
        raise PermissionError("pilot enrollment required")
    if (
        slot <= 0
        or trial <= 0
        or onset_us < 0
        or response_us is not None
        and response_us < onset_us
    ):
        raise ValueError("invalid reaction event")
    if glance_s is not None and (not math.isfinite(glance_s) or glance_s < 0):
        raise ValueError("invalid glance duration")
    delta = None if response_us is None else (response_us - onset_us) / 1000
    stream.write(
        json.dumps(
            dict(
                slot=slot,
                trial=trial,
                onset_us=onset_us,
                response_us=response_us,
                reaction_ms=delta,
                glance_s=glance_s,
                glance_ok=None if glance_s is None else glance_s < 2,
                simulated=simulated,
                badge=BADGE if simulated else "PHYSICAL_GATE_OPEN",
            ),
            allow_nan=False,
        )
        + "\n"
    )
    return delta


def trial(condition: str, speed: float) -> dict[str, Any]:
    if condition not in CONDITIONS:
        raise ValueError("unknown trial")
    clear = street_image()
    image = clear.copy()
    if condition == "dense_fog":
        image = np.rint(130 + 0.03 * (image.astype(float) - 130)).astype(np.uint8)
    elif condition == "glare":
        image[:, :110] = 255
    elif condition == "monsoon":
        image[:, ::8] = 225
    drop, degraded = VisionMonitor(optical_score(clear)).update(image)
    # Synthetic range/Doppler intensity grid, independent of the optical glare patch.
    radar = np.zeros((32, 32), dtype=np.uint8)
    radar[2:5, 12:16] = 200
    weights = measurement_weights(image, radar, optical_blocked=degraded)
    visual, _ = pothole_policy(
        speed, visual_detection=True, gps_map_hit=False, heavy_rain=condition == "monsoon"
    )
    objects = (Threat(Kind.POTHOLE, 96, 500, 150, 1000, 1500),) if visual else ()
    link = SimulatedLink()
    hud = DesktopHud(Receiver(link.session))
    packet = HazardPacket(
        1,
        100000,
        State.VISION_DEGRADED if degraded else State.NOMINAL_FUSION,
        threats=objects,
        session_id=link.session.session_id,
        observed_us=100000,
    )
    delivery = link.transmit(packet)
    if delivery is None or not hud.receiver.accept(delivery, delivery.at_us):
        raise RuntimeError("missing pilot packet")
    frame = hud.tick(delivery.at_us, 38, 38, 50000 if condition == "glare" else 60)
    # Conservative circular two-degree-radius footprint for each rendered icon or label.
    rows, columns = np.ogrid[:HEIGHT, :WIDTH]
    x = (columns - WIDTH / 2) / PX_PER_DEG
    y = (rows - HEIGHT / 2) / PX_PER_DEG
    occupied = np.zeros((HEIGHT, WIDTH), dtype=bool)
    for glyph in frame.glyphs:
        occupied |= (x - glyph.x_deg) ** 2 + (y - glyph.y_deg) ** 2 <= 4
    return dict(
        condition=condition,
        speed_kmh=speed,
        quality_drop=drop,
        information_weights=weights,
        nits=frame.green_nits,
        glyphs=[g.name for g in frame.glyphs],
        foveal_px=int(np.count_nonzero(occupied & (x * x + y * y <= 25))),
    )


def run() -> dict[str, Any]:
    import io

    rows = [trial(c, speed) for c in CONDITIONS for speed in (35, 45, 45.01, 80)]
    log = io.StringIO()
    for seat in range(1, 41):
        for i in range(4):
            onset = (i + 1) * 5000000
            reaction(
                log,
                seat,
                (seat + i) % 4 + 1,
                onset,
                onset + 500000 + seat * 1000,
                simulated=True,
                glance_s=0.3 + seat / 100,
            )
    events = [json.loads(line) for line in log.getvalue().splitlines()]
    # Synthetic dual-channel check. Day permit withdrawal must blank even between packets.
    day = [True]
    audio: list[int] = []
    frames: list[bytes] = []
    link = SimulatedLink()
    peer = Companion(link.session, frames.append, z100_daylight=lambda: day[0], pwm=audio.append)
    pkt = HazardPacket(
        1,
        100000,
        State.NOMINAL_FUSION,
        threats=(
            Threat(Kind.POTHOLE, 96, 500, 150, 1000, 1500),
            Threat(Kind.FCW, 98, 500, 100, 1000, 1000),
        ),
        session_id=link.session.session_id,
        observed_us=100000,
    )
    wire = pkt.encode()
    paired = (
        peer.consume(wire, link.session.tag(wire), 104000) and peer.visible and audio[-1] == 2000
    )
    day[0] = False
    peer.tick(105000)
    limited = sum(r["quality_drop"] > 0.4 for r in rows)
    forbidden = [r for r in rows if r["speed_kmh"] > 45 or r["condition"] == "monsoon"]
    return result(
        dict(
            glance=all(e["glance_ok"] for e in events),
            redundancy=paired and frames[-1] == BLANK and audio[-1] == 2000,
            entropy=all(
                r["information_weights"]["rgb"] == 0 for r in rows if r["quality_drop"] > 0.4
            ),
            glance_boundaries=glance_screen((0.5, 1.49))
            and not any(glance_screen(x) for x in ((1.0,), (0.4, 1.5), (2.0,), ())),
            vision=limited > 0
            and all(("VISION LIMITED" in r["glyphs"]) == (r["quality_drop"] > 0.4) for r in rows),
            pothole=all("POTHOLE" not in r["glyphs"] for r in forbidden)
            and "POTHOLE" in rows[1]["glyphs"],
            fovea=all(r["foveal_px"] == 0 for r in rows),
            logging=len(events) == 160
            and all(math.isclose(e["reaction_ms"], 500 + e["slot"]) for e in events),
        ),
        trials=rows,
        limited=limited,
        suppressed=len(forbidden),
        participants=0,
        synthetic_events=events,
    )
