"""Offline form completeness for REG-001. No submission or approval inference."""

import argparse
import json
from pathlib import Path
from typing import Any

FORM = Path(__file__).with_name("wpc_eta_schedule.json")


def template() -> dict[str, dict[str, str]]:
    """Preserve each numbered field, expanding only the printed subparts."""
    form = json.loads(FORM.read_text(encoding="utf8"))
    out: dict[str, dict[str, str]] = {}
    for key, section in form["sections"].items():
        out[key] = {
            number + suffix: ""
            for number, item in section["items"].items()
            for suffix in item.get("parts", [""])
        }
    out["declaration"] = dict.fromkeys(form["declaration"], "")
    return out


def validate(record: Any) -> None:
    """Require a response or a reasoned exception. Never infer an ETA from a unit test."""
    required = template()
    if not isinstance(record, dict) or record.keys() != required.keys():
        raise ValueError("Expected sections A, B, C and declaration")
    for key, fields in required.items():
        replies = record[key]
        if not isinstance(replies, dict) or replies.keys() != fields.keys():
            raise ValueError(f"Incorrect fields for {key}")
        for name, value in replies.items():
            if not isinstance(value, str) or value.strip().lower() in {
                "",
                "-",
                "n/a",
                "na",
                "unknown",
                "pending",
                "tbd",
                "none",
                "not applicable",
            }:
                raise ValueError(f"Missing response for {key} {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", type=Path, help="local response JSON, never submitted")
    args = parser.parse_args()
    if args.check is None:
        print(json.dumps(template(), indent=2))
        return
    validate(json.loads(args.check.read_text("utf-8-sig")))
    print("All response fields supplied. Independent review and ETA remain open.")


if __name__ == "__main__":
    main()
