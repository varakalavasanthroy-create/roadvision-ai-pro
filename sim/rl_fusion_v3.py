"""Bench-only, shielded advisory policy and paired 40 Hz Indian driving experiments.

D1 belongs to the qualified tracker. D2, thermal protection and glyph geometry
belong to the glasses. The network can only request stricter noncritical filtering,
and lower noncritical brightness/duty. Its outputs have no display-enable path.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np

from sim.physics.geometry_ssd import warning_envelope
from sim.physics.thermal_battery import NODES

OUT = Path(__file__).resolve().parents[1] / "build/full_virtual_prehardware_v3/rl"
TRACK = "RND_PREHARDWARE_UNVERIFIED_D4_NO_RELEASE"
# Confidence increment, brightness in nits, duty fraction, noncritical throttle.
ACTIONS = (
    (0.0, 12.0, 1.0, False),
    (0.03, 10.0, 0.75, False),
    (0.06, 8.0, 0.50, False),
    (0.09, 6.0, 0.25, True),
)
DT = 1 / 40
STEPS = 12
WET_SSD = warning_envelope(80, 0.35).ssd_m


@dataclass(frozen=True)
class Observation:
    radar_ttc_s: float
    radar_snr_db: float
    vision_conf: float
    camera_quality: float
    veml7700_lux: float
    speed_mps: float
    tmp112_temp_c: float
    wet_radome_flag: bool
    imu_shock_g: float
    vision_temporal_persistence: int = 0
    radar_azimuth_overlap: bool = False
    camera_glare_saturation_ratio: float = 0.0

    def features(self) -> tuple[float, ...]:
        return (
            min(2.0, self.radar_ttc_s / 8.0),
            self.radar_snr_db / 25.0,
            self.vision_conf,
            self.camera_quality,
            min(2.0, self.veml7700_lux / 50000),
            self.speed_mps / 30.0,
            (self.tmp112_temp_c - 40) / 4.0,
            float(self.wet_radome_flag),
            abs(self.imu_shock_g) / 10.0,
            self.vision_temporal_persistence / 3.0,
            float(self.radar_azimuth_overlap),
            self.camera_glare_saturation_ratio,
        )

    def valid(self) -> bool:
        return (
            isinstance(self.wet_radome_flag, bool)
            and type(self.vision_temporal_persistence) is int
            and 0 <= self.vision_temporal_persistence <= 3
            and isinstance(self.radar_azimuth_overlap, bool)
            and 0 <= self.camera_glare_saturation_ratio <= 1
            and all(math.isfinite(x) for x in vars(self).values())
            and self.radar_ttc_s >= 0
            and -100 <= self.radar_snr_db <= 100
            and 0 <= self.vision_conf <= 1
            and 0 <= self.camera_quality <= 1
            and self.veml7700_lux >= 0
            and 0 <= self.speed_mps <= 150
            and -40 <= self.tmp112_temp_c <= 125
            and abs(self.imu_shock_g) <= 32
        )


@dataclass(frozen=True)
class Request:
    confidence_offset: float
    brightness_nits: float
    duty: float
    throttle: bool
    fcw: bool
    cutoff_ms: float | None
    source: str

    @property
    def foveal_pixels(self) -> int:
        """Angular sampling of the reserved one-degree glyph at 8 degrees."""
        if not self.brightness_nits:
            return 0
        return sum(abs(8 + i / 10) <= 5 for i in range(-10, 11))


def shield(
    obs: Observation,
    action: int,
    *,
    fcw_locked: bool,
    critical_fault: bool = False,
    source: str = "STATIC",
) -> Request:
    """D1 lock is immutable, while D2 can independently remove optical output."""
    if critical_fault or not obs.valid() or obs.tmp112_temp_c >= 43:
        # Modeled D2 independent watchdog upper budget from a sampled fault.
        return Request(0.09, 0.0, 0.0, True, fcw_locked, 8.0, "SAFETY_OFF")
    if obs.tmp112_temp_c >= 42.3:
        return Request(0.09, 0.0, 0.0, True, fcw_locked, None, "AUDIO_ONLY")
    offset, nits, duty, throttle = ACTIONS[action if 0 <= action < len(ACTIONS) else 0]
    if fcw_locked:
        offset, nits, duty, throttle = ACTIONS[0]
    elif obs.wet_radome_flag or obs.camera_quality < 0.6 or abs(obs.imu_shock_g) >= 8:
        throttle = True
    if obs.tmp112_temp_c >= 41.5:
        nits *= 0.5
    if nits < 5:
        nits, duty = 0.0, 0.0
    return Request(offset, nits, duty, throttle, fcw_locked, None, source)


def advisory_action(obs: Observation, action: int, *, fcw_locked: bool) -> int:
    """Restrict learned offsets upstream of the independent, immutable safety shield."""
    if fcw_locked or not obs.valid() or not 0 <= action < len(ACTIONS):
        return 0
    return action if obs.veml7700_lux > 50_000 or obs.camera_quality < 0.6 else 0


def session(blob: bytes) -> Any:
    ort = import_module("onnxruntime")
    cfg = ort.SessionOptions()
    cfg.intra_op_num_threads = cfg.inter_op_num_threads = 1
    cfg.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return ort.InferenceSession(blob, sess_options=cfg, providers=["CPUExecutionProvider"])


class ShieldedPolicy:
    """One instance per boot. A thermal shutdown cannot be reset by an action."""

    def __init__(self, directory: Path = OUT) -> None:
        self._session: Any = None
        self._shutdown = False
        try:
            data = json.loads((directory / "benchmark_v3.json").read_text(encoding="utf-8"))
            path = directory / "policy_v3.onnx"
            if (
                data["track"] != TRACK
                or data["accepted"] is not True
                or path.stat().st_size >= 100000
            ):
                return
            blob = path.read_bytes()
            if hashlib.sha256(blob).hexdigest() != data["sha256"]:
                return
            self._session = session(blob)
        except Exception:
            # Optional runtime and artifacts can be missing or malformed.
            self._session = None

    def decide(
        self, obs: Observation, *, fcw_locked: bool, critical_fault: bool = False
    ) -> Request:
        self._shutdown |= obs.tmp112_temp_c >= 43
        if self._shutdown or critical_fault or not obs.valid() or fcw_locked:
            return shield(
                obs, 0, fcw_locked=fcw_locked, critical_fault=self._shutdown or critical_fault
            )
        if self._session is not None:
            try:
                q = self._session.run(["q"], {"state": np.array([obs.features()], dtype="f")})[0]
                if q.shape == (1, len(ACTIONS)) and np.isfinite(q).all():
                    action = advisory_action(obs, int(q.argmax()), fcw_locked=False)
                    return shield(obs, action, fcw_locked=False, source="DOUBLE_DQN")
            except Exception:
                self._session = None
        return shield(obs, 0, fcw_locked=False)


@dataclass(frozen=True)
class Step:
    obs: Observation
    lock: bool
    closing: bool
    timely: bool
    nuisance: bool
    advisory: bool
    cabin: float


@dataclass
class CueTracker:
    """One associated ROI. Persistence expires on track change or a missed observation."""

    previous_deg: float | None = None
    count: int = 0

    def observe(
        self, center: float | None, radar: tuple[float, ...], saturated: int, pixels: int
    ) -> tuple[int, bool, float]:
        if (
            not 0 <= saturated <= pixels
            or pixels <= 0
            or not all(math.isfinite(a) for a in radar)
            or (center is not None and not math.isfinite(center))
        ):
            raise ValueError("invalid ROI observations")
        if center is None:
            self.count = 0
        elif self.previous_deg is not None and abs(center - self.previous_deg) <= 1.5:
            self.count = min(3, self.count + 1)
        else:
            self.count = 1
        self.previous_deg = center
        overlap = center is not None and any(abs(a - center) <= 4.0 for a in radar)
        return self.count, overlap, saturated / pixels


def episode(seed: int) -> list[Step]:
    """One stationary-obstacle approach. Exogenous draws are paired between controllers.

    A 12-tick window straddles the wet braking horizon. A separate secondary
    channel can contain a genuine advisory or a confusable glare return.
    """
    rng = random.Random(seed)
    profile = rng.choice(("monsoon", "fog", "glare", "hot"))
    speed = rng.choice((40.0, 60.0, 80.0, 100.0))
    v = speed / 3.6
    ssd = warning_envelope(speed, 0.35 if profile == "monsoon" else 0.70).ssd_m
    distance = min(149.0, ssd + rng.uniform(-1, 6))
    closing = rng.random() < 0.58
    glare = profile == "glare" or rng.random() < 0.14
    wet = profile == "monsoon" and rng.random() < 0.24
    temp = rng.uniform(40.5, 43.4) if profile == "hot" else rng.uniform(35, 41.5)
    cabin = rng.uniform(38, 45) if profile == "hot" else rng.uniform(30, 38)
    advisory = not closing and rng.random() < 0.40
    nuisance = not closing and not advisory and (glare or rng.random() < 0.44)
    visibility = rng.uniform(25, 150) if profile == "fog" else 1500.0
    result = []
    streak = 0
    # Independent simulation channel preserves the v1/v2 scene draws. A physical
    # scatterer can be occluded and a reflection can persist or align by chance.
    # These priors are assumptions for SIL, not observations from real traffic.
    sensor = random.Random(820001 + seed)
    track = CueTracker()
    scatterer = closing or advisory
    bearing = sensor.uniform(-8, 8)
    occluded = sensor.random() < 0.08
    phantom = sensor.random() < 0.06
    bloom = sensor.gauss(0.16 if scatterer else 0.67, 0.12)
    for i in range(STEPS):
        r = distance - v * DT * i
        # Relative R^-4 monostatic receive power. Rain loss is round trip.
        snr = 19 - 40 * math.log10(r / 100.0) + rng.gauss(0.0, 1.5)
        if profile == "monsoon":
            snr -= 3.752 * r / 100 + (5 if wet else 0)
        lux = rng.uniform(50001, 88000) if glare else rng.uniform(2, 2000)
        quality = math.exp(-3 * r / visibility) * (0.73 if glare else 1.0)
        conf = rng.uniform(0.91, 1) if closing or advisory or nuisance else rng.uniform(0.1, 0.85)
        shock = rng.uniform(8, 15) if rng.random() < 0.02 else 0.1
        # This SIL abstraction assumes valid geometry, mount, time and healthy sensors.
        good = closing and snr >= 12 and not wet and 5 <= r <= 150
        streak = streak + 1 if good else 0
        yaw = bearing + i * 0.08
        spread = 0.45 if scatterer or phantom else 4.5
        center = (
            sensor.gauss(yaw, spread)
            if sensor.random() < ((0.72 if occluded else 0.96) if scatterer or phantom else 0.45)
            else None
        )
        cluster = (
            ()
            if wet or snr < 12 or sensor.random() < 0.1
            else (
                sensor.gauss(yaw, 1.4) if scatterer and not occluded else sensor.uniform(-45, 45),
            )
        )
        clipped = min(1.0, max(0.0, sensor.gauss(bloom * lux / 70000, 0.08)))
        cues = track.observe(center, cluster, round(256 * clipped), 256)
        obs = Observation(
            r / v if closing else 16.0, snr, conf, quality, lux, v, temp, wet, shock, *cues
        )
        result.append(Step(obs, streak >= 3, closing, r >= ssd, nuisance, advisory, cabin))
    return result


def transition(step: Step, requested: Request) -> tuple[float, float, bool]:
    """Return reward, next temple temperature and noncritical alert state."""
    obs = step.obs
    alert = (
        not requested.throttle
        and not requested.fcw
        and requested.duty > 0
        and obs.vision_conf > 0.90 + requested.confidence_offset
    )
    value = 0.0
    if requested.fcw:
        value += (8 if step.timely else 1) if step.closing else -20
    elif step.closing and not step.timely:
        value -= 12
    if alert and step.nuisance:
        value -= 12 if obs.veml7700_lux > 50_000 and not step.lock else 3
    if step.advisory:
        # Missing a genuine advisory costs five ordinary false advisories.
        value += 4 if alert else -15
    # First-order temple heat response. Initial thermal soak varies by episode.
    power = 0.50 + 0.15 * requested.duty * requested.brightness_nits / 12.0
    if obs.tmp112_temp_c >= 42.3:
        power = 0.0 if obs.tmp112_temp_c >= 43 else 0.19
    resistance, tau = NODES["right_temple"]
    temp = obs.tmp112_temp_c + (step.cabin + resistance * power - obs.tmp112_temp_c) * (
        -math.expm1(-DT / tau)
    )
    value -= 8 * max(0.0, temp - 41.5) + 0.1 * power
    return value, temp, alert
