"""Use a separately supplied, reviewed registry. No self-attested clearance."""
import re
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256


@dataclass(frozen=True)
class Approval:
    dataset: str
    release: str
    source_sha256: str
    training_run: str
    edge_redacted: bool
    synthetic_asset_rights: bool = False


def validate_manifest(manifest: Mapping[str, object], artifact: bytes,
                      registry: Mapping[str, Approval]) -> None:
    # Closed schema: no paths, free-form metadata, credentials or alternate parents.
    digest = sha256(artifact).hexdigest()
    if not artifact or manifest.get("sha256") != digest:
        raise ValueError("IP-009 artifact mismatch")
    if set(manifest) != {"sha256", "dataset_lineage", "training_lineage"}:
        raise ValueError("IP-012 unexpected field")
    parent = manifest["dataset_lineage"]
    if not isinstance(parent, dict) or set(parent) != {
        "dataset", "release", "sha256", "edge_redacted"
    }:
        raise ValueError("IP-010 invalid ancestry")
    dataset = parent["dataset"]
    if dataset not in ("N-RDD2024", "proprietary_fleet", "CARLA-synthetic"):
        raise ValueError("IP-011 dataset outside D4 allowlist")
    if dataset == "proprietary_fleet" and parent["edge_redacted"] is not True:
        raise ValueError("fleet data must be edge redacted")
    approval = registry.get(digest)
    if dataset == "CARLA-synthetic" and (
        approval is None or approval.synthetic_asset_rights is not True
    ):
        raise ValueError("IP-016 synthetic assets require separate rights review")
    if (approval is None or not re.fullmatch("[a-f0-9]{64}", approval.source_sha256)
            or not all(re.fullmatch("[A-Za-z0-9][A-Za-z0-9._-]{0,95}", value)
                       for value in (approval.release, approval.training_run))
            or dataset != approval.dataset or parent["release"] != approval.release
            or parent["sha256"] != approval.source_sha256
            or parent["edge_redacted"] is not approval.edge_redacted
            or manifest["training_lineage"] != approval.training_run):
        raise ValueError("IP-010 missing or mismatched reviewed lineage")
