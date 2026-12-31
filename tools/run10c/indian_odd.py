"""Generate scenario requests for a licensed CARLA installation, no simulator launch."""

import json
from collections.abc import Iterator
from itertools import product

WEATHER = {
    "dense_fog": ({"fog_density": 95, "fog_distance": 0}, {"mor_m": 50}),
    "monsoon": (
        {"precipitation": 100, "wetness": 100, "precipitation_deposits": 85},
        {"rain_mm_h": 50},
    ),
    "glare": ({"sun_altitude_angle": -20}, {"oncoming_high_beam": True, "intensity_cd": 40000}),
}
HAZARDS = ("two_wheeler", "three_wheeler", "cow", "dog", "pothole", "unpainted_speed_breaker")


def scenarios() -> Iterator[dict[str, object]]:
    for seed, (condition, hazard) in enumerate(product(WEATHER, HAZARDS), 1000):
        weather, target = WEATHER[condition]
        yield dict(
            seed=seed,
            traffic_side="left",
            fixed_delta_seconds=0.025,
            hazard=hazard,
            condition=condition,
            weather_parameters=weather,
            calibration_target=target,
            required_labels=["lane_polylines", "actor_id", "camera_time_us", "radar_time_us"],
            status="PENDING_ASSET_AND_WEATHER_VALIDATION",
        )


if __name__ == "__main__":
    print(json.dumps(list(scenarios()), indent=2))
