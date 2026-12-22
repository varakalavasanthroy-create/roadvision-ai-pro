from collections.abc import Mapping, Sequence


def validate_splits(splits: Mapping[str, Sequence[Mapping[str, str]]]) -> None:
    if set(splits) != {"train", "calibration", "evaluation"}:
        raise ValueError("require independent train, calibration and evaluation")
    seen: dict[tuple[str, str], str] = {}
    for split, rows in splits.items():
        if not rows:
            raise ValueError("empty split")
        for row in rows:
            for key in ("route_id", "vehicle_id", "capture_session_id"):
                value = row.get(key)
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"missing {key}")
                group = (key, value.strip().casefold())
                if seen.setdefault(group, split) != split:
                    raise ValueError(f"{key} leakage into {split}")
