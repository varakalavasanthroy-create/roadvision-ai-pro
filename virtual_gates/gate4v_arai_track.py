"""Closed-track hypotheses. Preserve late arrivals as independent emergency controls."""

from math import atan2, degrees, hypot
from typing import Any

from pod.bench.sensors import lighting
from pod.fusion_kalman import MIN_RESERVE_M, KalmanTracker, RadarDetection, warning_policy
from pod.vision_entropy import VisionMonitor, optical_score
from sim.replay.adverse_weather_sim import calibrated_fixture, street_image, weather_replay
from virtual_gates import result

WET = 0.35
HIGHWAY = 80 / 3.6


def encounter(
    label: str,
    metres: float,
    speed: float,
    *,
    lateral: float = 0,
    cross_mps: float = 0,
    glare_lux: float = 0,
    frames: int = 12,
    ego_kmh: float | None = None,
) -> dict[str, Any]:
    """Longitudinal closing speed in m/s. Default to a stationary obstacle along the road."""
    ego = speed * 3.6 if ego_kmh is None else ego_kmh
    policy = warning_policy(ego, WET)
    tracker = KalmanTracker(mount=calibrated_fixture())
    history: list[dict[str, Any]] = []
    glare = glare_lux > 0
    if glare:
        if lighting(glare_lux, 5) != "glare":
            raise ValueError("headlight spike was not recognized")
        image = street_image()
        monitor = VisionMonitor(optical_score(image))
        image[:, :110] = 255
        if not monitor.update(image)[1]:
            raise ValueError("unexpected optical quality")
    legacy_first = None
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
            # Two transient reflections and two empty frames before pedestrian entry.
            detections = (
                (RadarDetection(16, 10, in_ego_path=True, label="reflection"),) if i < -2 else ()
            )
        else:
            detections = (radar,) if slant <= 150 else ()
        tracker.step(at, detections)
        alerts = tracker.alerts(ego, friction=WET)
        # Paired 03bf707 reference on the exact same truck measurements.
        if label == "truck" and legacy_first is None:
            for track in tracker.tracks.values():
                if (
                    track.closing_frames >= 3
                    and track.in_ego_path
                    and track.probability(max(4, policy.ssd_m / speed)) > 0.90
                ):
                    legacy_first = dict(ms=i * 25, range_m=y, margin_m=y - policy.ssd_m)
        history.append(
            dict(
                ms=elapsed * 1000,
                range_m=y,
                lateral_m=x,
                ego_path=path and i >= 0,
                alarm=bool(alerts),
                ttc_ms=alerts[0].ttc_ms if alerts else None,
                confidence_pct=alerts[0].confidence_pct if alerts else None,
            )
        )
    first = next((row for row in history if row["alarm"]), None)
    return dict(
        target=label,
        start_m=metres,
        ego_kmh=ego,
        closing_mps=speed,
        ssd_m=policy.ssd_m,
        horizon_s=policy.horizon_s,
        margin_m=first["range_m"] - policy.ssd_m if first else None,
        first=first,
        legacy_first=legacy_first,
        trace=history,
        unconfirmed=sum(bool(row["alarm"] and not row["ego_path"]) for row in history),
    )


def truck_replay(start: float) -> dict[str, Any]:
    rows = weather_replay(mor_m=10, rain_mm_h=50, speed_kmh=80, start_range_m=start)
    alerts = [row for row in rows if row.packet.threats]
    lock_ms = (alerts[0].time_us - rows[0].time_us) / 1000 if alerts else None
    remaining = start - HIGHWAY * lock_ms / 1000 if lock_ms is not None else None
    return dict(
        start_m=start,
        lock_ms=lock_ms,
        lock_range_m=remaining,
        margin_m=remaining - warning_policy(80, WET).ssd_m if remaining is not None else None,
        fog=all(r.entropy_drop > 0.4 for r in rows),
        ttc_ms=[r.packet.threats[0].ttc_ms for r in alerts],
    )


def timely(case: dict[str, Any], ms: int) -> bool:
    return bool(
        case["first"]
        and case["first"]["ms"] == ms
        and case["first"]["confidence_pct"] > 90
        and case["margin_m"] >= MIN_RESERVE_M
        and case["unconfirmed"] == 0
    )


def run() -> dict[str, Any]:
    truck = truck_replay(150)
    paired = encounter("truck", 150, HIGHWAY, frames=60)
    auto = encounter("2w_3w", 60, 10, lateral=2.1, cross_mps=4)
    person = encounter("pedestrian", 114, 18, lateral=1.8, cross_mps=2, glare_lux=50000)
    obstructions = [encounter(name, 150, HIGHWAY) for name in ("cattle", "barricade")]
    # These original ranges are already inside SSD. Test urgency, never claim
    # that braking after a late appearance can recover the missing distance.
    late = truck_replay(80)
    cut = encounter("2w_3w", 25, 10, lateral=2.1, cross_mps=4, ego_kmh=80)
    jay = encounter("pedestrian", 34, 18, lateral=1.8, cross_mps=2, glare_lux=50000, ego_kmh=80)
    urgent = [encounter(name, 38, HIGHWAY) for name in ("cattle", "barricade")]
    checks = dict(
        radar=truck["fog"] and truck["lock_ms"] == 50 and truck["ttc_ms"] == [6700, 6675, 6650],
        stopping_margin=timely(paired, 50)
        and truck["lock_range_m"] is not None
        and truck["lock_range_m"] >= 140
        and truck["margin_m"] >= MIN_RESERVE_M,
        cut_in=timely(auto, 150)
        and bool(cut["first"])
        and cut["first"]["ms"] == 150
        and cut["unconfirmed"] == 0,
        pedestrian=timely(person, 150)
        and bool(jay["first"])
        and jay["first"]["ms"] == 150
        and jay["unconfirmed"] == 0,
        unlit=all(timely(r, 50) for r in obstructions)
        and all(
            r["first"] and r["first"]["ms"] == 50 and r["first"]["ttc_ms"] <= 2000 for r in urgent
        ),
        late_control=late["fog"]
        and late["lock_ms"] == 50
        and late["ttc_ms"] == [3550, 3525, 3500]
        and late["margin_m"] < 0
        and all(r["first"] and r["margin_m"] < 0 for r in (cut, jay, *urgent)),
    )
    return result(
        checks,
        **truck,
        ssd_m=paired["ssd_m"],
        horizon_s=paired["horizon_s"],
        required_detection_m=paired["ssd_m"] + MIN_RESERVE_M + HIGHWAY * 0.05,
        default_150m=paired,
        cut_in=auto,
        glare_lux=50000,
        pedestrian=person,
        unlit=obstructions,
        late_controls=dict(truck=late, cut_in=cut, pedestrian=jay, unlit=urgent),
    )
