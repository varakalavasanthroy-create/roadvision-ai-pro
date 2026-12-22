from pathlib import Path

import yaml

CLASSES = ("tractor_trolley", "cattle_dog", "two_three_wheeler", "speed_breaker",
           "temp_barrier", "pothole", "stalled_truck", "pedestrian")


def load_ontology() -> dict[str, tuple[str, ...]]:
    path = Path(__file__).with_name("indian_ontology_v1.yaml")
    doc = yaml.safe_load(path.read_text("utf8"))
    labels = doc["classes"]
    if doc["version"] != "IN-1" or tuple(labels) != CLASSES:
        raise ValueError("unapproved ontology or class order")
    for values in labels.values():
        if not isinstance(values, list) or not values or not all(
                isinstance(v, str) and v.strip() for v in values):
            raise ValueError("invalid scenario")
    return {k: tuple(v) for k, v in labels.items()}
