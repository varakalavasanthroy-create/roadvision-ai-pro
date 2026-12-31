"""Closed-track hypotheses. No alteration of the production TTC horizon."""

from math import atan2, degrees, hypot
from typing import Any

from pod.bench.sensors import lighting
from pod.fusion_kalman import KalmanTracker, RadarDetection, warning_policy
from pod.vision_entropy import VisionMonitor, optical_score
from sim.replay.adverse_weather_sim import calibrated_fixture, street_image, weather_replay
from virtual_gates import result


def encounter(
    label: str,
    metres: float,
    speed: float,
    *,
    lateral: float = 0,
    cross_mps: float = 0,
    horizon: float = 4,
    glare_lux: float = 0,
    frames: int = 12,
) -> dict[str, Any]:
    tracker = KalmanTracker(critical_ttc_s=horizon, mount=calibrated_fixture())
    history = []
    glare = glare_lux > 0
    if glare:
        if lighting(glare_lux, 5) != "glare":
            raise ValueError("headlight spike was not recognized")
        # A saturated image plus two transient radar returns must not confirm an FCW.
        image = street_image()
        monitor = VisionMonitor(optical_score(image))
        image[:, :110] = 255
        if not monitor.update(image)[1]:
            raise ValueError("unexpected optical quality")
    for i in range(-4 if glare else 0, frames):
        at = (i + 4) * tracker.period_us
        elapsed = i / tracker.frame_rate_hz
        x = max(0.0, lateral - cross_mps * elapsed)
        y = metres - speed * elapsed
        path = x <= 1.5
        slant = hypot(x, y)
        closing = (x * cross_mps + y * speed) / slant
        radar = RadarDetection(slant, closing, degrees(atan2(x, y)), in_ego_path=path, label=label)
        if i < 0:
            detections = (
                (RadarDetection(16, 10, in_ego_path=True, label="reflection"),) if i < -2 else ()
            )
        else:
            detections = (radar,)
        tracker.step(at, detections)
        alerts = tracker.alerts(80, friction=0.35)
        history.append(
            dict(
                ms=elapsed * 1000,
                range_m=y,
                lateral_m=x,
                ego_path=path and i >= 0,
                alarm=bool(alerts),
                ttc_ms=alerts[0].ttc_ms if alerts else None,
            )
        )
    first = next((row for row in history if row["alarm"]), None)
    return dict(
        target=label,
        first=first,
        trace=history,
        unconfirmed=sum(bool(row["alarm"] and not row["ego_path"]) for row in history),
    )


def run() -> dict[str, Any]:
    truck = weather_replay(mor_m=10, rain_mm_h=50, speed_kmh=80, start_range_m=80, frame_rate_hz=40)
    lock = next(i for i, row in enumerate(truck) if row.packet.threats)
    lock_ms = (truck[lock].time_us - truck[0].time_us) / 1000
    ttc = [r.packet.threats[0].ttc_ms for r in truck if r.packet.threats]
    distance = 80 - (80 / 3.6) * lock_ms / 1000
    ssd = warning_policy(80, 0.35).ssd_m
    # A separate early acquisition sensitivity study. No change to the default alert logic.
    standard = encounter("early_truck", 150, 80 / 3.6, frames=60)
    control = encounter("early_truck", 150, 80 / 3.6, horizon=7)
    auto = encounter("2w_3w", 25, 10, lateral=2.1, cross_mps=4)
    person = encounter("pedestrian", 34, 18, lateral=1.8, cross_mps=2, glare_lux=50000)
    obstructions = [encounter(name, 38, 80 / 3.6) for name in ("cattle", "barricade")]
    checks = dict(
        radar=lock == 2
        and lock_ms == 50
        and ttc[0] == 3550
        and ttc[-1] == 3500
        and all(r.entropy_drop > 0.4 for r in truck),
        stopping_margin=distance >= ssd,
        default_early_margin=standard["first"] is not None and standard["first"]["range_m"] >= ssd,
        early_control=control["first"] is not None and control["first"]["range_m"] >= ssd,
        cut_in=bool(auto["first"]) and auto["unconfirmed"] == 0,
        pedestrian=bool(person["first"]) and person["unconfirmed"] == 0,
        unlit=all(r["first"] and r["first"]["ttc_ms"] <= 2000 for r in obstructions),
    )
    return result(
        checks,
        lock_ms=lock_ms,
        lock_range_m=distance,
        ttc_ms=ttc,
        ssd_m=ssd,
        margin_m=distance - ssd,
        required_detection_m=ssd + 80 / 3.6 * lock_ms / 1000,
        default_150m=standard,
        experimental_7s=control,
        cut_in=auto,
        glare_lux=50000,
        pedestrian=person,
        unlit=obstructions,
    )
