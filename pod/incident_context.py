"""Local, coarse research projection of eDAR road and weather concepts.

See https://edardemo.parivahan.gov.in/downloads/iRAD_MANUAL_May_2024.pdf#page=33.
No accident determination, identifier, media, coordinates or filing interface.
"""

from collections.abc import Mapping
from typing import Any

from pod.bench.streams import Fix


def incident_context(fix: Fix, weather: str, *, permitted: bool) -> dict[str, Any]:
    """Consume Navigation's 50 m map match, without persisting the fix."""
    if permitted is not True:
        raise PermissionError("unauthorized incident context")
    match = ("nh_blackspot" in fix.near) if fix.valid else None
    data = {"schema": "rv.road_context.v1", "weather": weather, "near_nh_blackspot": match}
    validate_context(data)
    return data


def validate_context(data: Mapping[str, object]) -> None:
    if (
        set(data) != {"schema", "weather", "near_nh_blackspot"}
        or data["schema"] != "rv.road_context.v1"
        or data["weather"] not in ("clear", "rain", "fog", "unknown")
        or (data["near_nh_blackspot"] is not None and type(data["near_nh_blackspot"]) is not bool)
    ):
        raise ValueError("unexpected incident metadata")
