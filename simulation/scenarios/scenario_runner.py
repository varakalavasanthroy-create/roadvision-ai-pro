"""Emit canonical input, ground truth and simulated results with python -m."""
import hashlib
from dataclasses import asdict, dataclass
from itertools import product
from math import isfinite, sqrt
from pathlib import Path
from typing import Any

import yaml

from datasets.pipelines.ontology import load_ontology
from pod.fusion_kalman import KalmanTracker, RadarDetection, alert_allowed
from pod.radar_fmcw import radar_health
from protocol.hazard_packet import Kind, State
from sim.replay.adverse_weather_sim import calibrated_fixture
from validation.hil.evidence_schema import SIL, canonical, digest, source_revision
from validation.hil.hil_replay_harness import Observation, Trace, bridge, replay

LIBRARY = Path(__file__).with_name("indian_odd_library.yaml")
MODES = ("nominal", "degraded", "injected")
N, V, R, F = tuple(State)


@dataclass(frozen=True)
class ScenarioResult:
    case: str
    mode: str
    label: str
    risks: tuple[str, ...]
    inputs: dict[str, Any]
    ground_truth: dict[str, Any]
    configuration_digest: str
    actual: Observation
    advisory: str | None
    evidence_type: str = SIL


def hydroplaning_speed_kmh(tire_psi: float) -> float:
    """RoadVision's deliberately early SIL trigger in km/h, independent of lift."""
    if not isfinite(tire_psi) or tire_psi <= 0:
        raise ValueError("positive finite tire pressure required")
    return 10.35 * sqrt(tire_psi)


def nasa_reference_kmh(tire_psi: float) -> float:
    """TN D-2056, eq. (5), statute mph to km/h under the stated test assumptions."""
    if not isfinite(tire_psi) or tire_psi <= 0:
        raise ValueError("positive finite tire pressure required")
    return 10.35 * sqrt(tire_psi) * 1.609344


def braking_friction(case: dict[str, Any], speed: float, *, heavy_rain: bool = False) -> float:
    if not isfinite(speed) or speed < 0:
        raise ValueError("nonnegative finite speed required")
    if not (case.get("wet") or heavy_rain):
        return 0.70
    # Analytical sensitivity only. Keep the ODD range inhibit above 150 m.
    return 0.32 if speed >= hydroplaning_speed_kmh(float(case.get("tire_psi", 32))) else 0.35


def transitions() -> tuple[tuple[State, State], ...]:
    path = [s for pair in product(State, repeat=2) for s in pair]
    outputs = replay([Trace(1_000_000 + i*1000, i+1, camera_bad=s in (V, F),
                            radar_blocked=s in (R, F)) for i, s in enumerate(path)])
    states = [row.output.state for row in outputs]
    if states != path:
        raise AssertionError("C FSM transition mismatch")
    return tuple(zip(states[::2], states[1::2], strict=True))


def prepare(case: dict[str, Any], mode: str, hz: int
            ) -> tuple[Trace, dict[str, Any], str | None]:
    speed = float(case.get("speed", 60))
    distance = float(case.get("range_m", 30))
    fault = case.get("fault") if mode == "injected" else None
    vision = mode == "degraded" or bool(case.get("glare_k") or case.get("spray"))
    radar = radar_health(0, -case.get("film_db", 0), True).blocked
    mount = calibrated_fixture()
    yaw = 2.0 if fault == "remount" else case.get("yaw")
    if yaw is not None:
        mount.verify(mount.generation, yaw, 0, certain=True)
    tracker = KalmanTracker(frame_rate_hz=hz, mount=mount)
    detection = case.get("detection", "matched")
    in_path = case.get("in_path", True)
    # Independent samples. The swapped identity jumps outside the azimuth gate.
    for k in range(3):
        seen = not radar and detection != "missed" and (
            detection != "single_false_track" or k == 2)
        measurement = RadarDetection(distance - k * speed / 3.6 / hz, speed / 3.6,
                                     15 if detection == "swap" and k == 2 else 2,
                                     in_ego_path=in_path or detection == "single_false_track")
        tracker.step(k * tracker.period_us, (measurement,) if seen else ())
    friction = braking_friction(case, speed)
    risk = friction == 0.32
    if "hydroplaning_risk" in case and case["hydroplaning_risk"] is not risk:
        raise ValueError("hydroplaning tag does not match pressure and speed")
    alerts = tracker.alerts(speed, friction=friction)
    kind: Kind | None = Kind.FCW if alerts else None
    if case["label"] == "pothole":
        kind = Kind.POTHOLE if alert_allowed(
            Kind.POTHOLE, speed, heavy_rain=bool(case.get("spray")),
            standing_water=case["condition"] == "waterlogged") else None
    if case["label"] == "speed_breaker":
        # ICD-07 has no speed-breaker glyph. Exercise lane eligibility in this scene.
        kind = None if case.get("markings") == "missing" else Kind.LANE
    row = Trace(2_000_000, 1, camera_bad=vision or fault == "dual_loss",
                radar_blocked=radar or fault == "dual_loss", hazard=kind, speed_kmh=speed,
                ttc_ms=alerts[0].ttc_ms if alerts else 0, remount_deg=yaw,
                heavy_rain=bool(case.get("spray")), left_c=43 if fault == "hot" else 38,
                brownout=fault == "brownout",
                ota="incompatible" if fault == "incompatible" else "none",
                delay_us={"link_loss": 150001, "camera_timeout": 1}.get(str(fault), 0),
                capture_age_us=150000 if fault == "camera_timeout" else 0)
    truth = {"hydroplaning_risk": risk, "friction": friction, "in_path": in_path, "range_m": distance, "speed_kmh": speed,
             "target_present": detection != "single_false_track",
             "class": case["label"], "condition": case["condition"]}
    if case.get("wet"):
        psi = float(case.get("tire_psi", 32))
        reference = nasa_reference_kmh(psi)
        if "nasa_reference_exceeded" in case and case["nasa_reference_exceeded"] is not (
            speed >= reference
        ):
            raise ValueError("inconsistent NASA reference, verify speed units")
        truth.update(early_trigger_kmh=hydroplaning_speed_kmh(psi),
                     nasa_reference_kmh=reference, nasa_reference_exceeded=speed >= reference)
    return row, truth, tracker.advisory


def run_library() -> list[ScenarioResult]:
    config = yaml.safe_load(LIBRARY.read_text("utf8"))
    ontology = load_ontology()
    if (config["ontology"], config["version"], config["profile_hz"]) != ("IN-1", "ODD-IN-1", 40):
        raise ValueError("unsupported scenario profile")
    identity = digest([config, ontology, hashlib.sha256(bridge().read_bytes()).hexdigest(),
                       source_revision("simulation/scenarios/scenario_runner.py",
                                       "validation/hil/hil_replay_harness.py",
                                       "pod/fusion_kalman.py", "pod/mount.py",
                                       "pod/radar_fmcw.py", "sim/physics/geometry_ssd.py")])
    results = []
    for case in config["cases"] + config["compound"]:
        label = case["label"]
        if case["condition"] not in ontology[label]:
            raise ValueError("unknown IN-1 condition")
        for mode in (MODES if "fault" in case else ("compound",)):
            row, truth, advisory = prepare(case, mode, config["profile_hz"])
            actual, = replay([row])
            if mode == "compound":
                state, cue = State[case["expected"]], case["cue"]
            else:
                state = {"nominal": N, "degraded": V, "injected": F}[mode]
                cue = {"pothole": "POTHOLE", "speed_breaker": "LANE"}.get(label, "FCW")
                if state == F or (state == V and cue != "FCW"):
                    cue = "none"
            truth.update(expected_state=state.name, expected_cue=cue,
                         expected_advisory=case.get("advisory"))
            wanted = () if cue == "none" else (Kind[cue],)
            if (actual.output.state != state or actual.output.hazards != wanted
                    or advisory != case.get("advisory") or (state == F and actual.enabled)):
                raise AssertionError((case["id"], mode, truth, actual, advisory))
            inputs = {"case": case, "trace": asdict(row), "hardware": config["hardware"]}
            results.append(ScenarioResult(case["id"], mode, label, tuple(case.get("risks", [])),
                                          inputs, truth, identity, actual, advisory))
    return results


if __name__ == "__main__":
    print(canonical({"runs": [asdict(r) for r in run_library()],
                     "transitions": transitions(), "evidence_type": SIL}).decode())
