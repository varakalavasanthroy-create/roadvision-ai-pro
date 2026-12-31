"""Validate the custodian-pinned consent receipt. No PII is copied to training output."""

import re
from datetime import UTC, datetime, timedelta
from typing import Any


def validate_privacy(plan: dict[str, Any]) -> None:
    r = plan.get("privacy")
    flags = {
        "standalone_notice",
        "plain_language_reviewed",
        "affirmative",
        "withdrawal_available",
        "processor_deletion",
        "automated_face_plate_redaction",
        "independent_redaction_review",
    }
    fields = {
        "notice_sha256",
        "receipt_sha256",
        "granted_utc",
        "withdrawn",
        "retention_days",
        "purposes",
        "data_categories",
        "rights_contact",
        "breach_board_hours",
    }
    if (
        not isinstance(r, dict)
        or set(r) != fields | flags
        or not all(r.get(k) is True for k in flags)
        or r.get("withdrawn") is not False
        or plan.get("consent_active") is not True
        or not all(
            isinstance(r[k], str) and re.fullmatch("[0-9a-f]{64}", r[k])
            for k in ("notice_sha256", "receipt_sha256")
        )
        or r["notice_sha256"] == r["receipt_sha256"]
        or r["purposes"] != ["edge_redaction", "commercial_training", "private_kaggle"]
        or r["data_categories"] != ["road_video", "redacted_frames", "hazard_labels"]
        or not isinstance(r["rights_contact"], str)
        or not r["rights_contact"].strip()
        or type(r["breach_board_hours"]) is not int
        or not 0 < r["breach_board_hours"] <= 72
        or type(r["retention_days"]) is not int
        or not 0 < r["retention_days"] <= 30
    ):
        raise ValueError("incomplete consent, redaction or erasure terms")
    granted = datetime.fromisoformat(r["granted_utc"])
    expires = datetime.fromisoformat(plan["expires_utc"])
    if (
        granted.tzinfo is None
        or expires.tzinfo is None
        or not granted
        <= datetime.now(UTC)
        < expires
        <= granted + timedelta(days=r["retention_days"])
    ):
        raise ValueError("inactive privacy window")
