"""Offline trace from the Architecture C master plan to issues and review inputs.

This is a coverage check. It cannot grant a data right or mark a gate passed.
"""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from scripts.bootstrap_github_roadmap import TASKS
from tools.verify_india_compliance_gates import verify

ROOT = Path(__file__).resolve().parents[2]
PLAN = "docs/ROADVISION_AI_PRO_MASTER_PLAN_V2.0.md"
REPORT = "docs/MANOJ_STAGE_HANDOFF.md"

# These are issue IDs from the roadmap, not the identically numbered hazard IDs.
# Several reviews provide input for more than one stage.
COVERAGE = {
    "0": ((3,), "docs/GOVERNANCE_REVIEW_CHECKLIST.md"),
    "0.25": ((3,), "docs/DISCREPANCY_REGISTER_V2.md docs/RTM_V2.csv"),
    "0.5": ((3, 9), "docs/icd/ICD-*.md"),
    "0.75": ((26,), "docs/HARA_FMEA_SOTIF.md docs/CYBERSECURITY_TARA_21434.md"),
    "1": ((1, 15, 21), "docs/ip/PATENT_FTO_MATRIX_V2.md docs/evidence_register_v2.json"),
    "1.25": ((2, 27, 28), "docs/REGULATORY_INDIA.md docs/filings/*.md"),
    "1.5": ((5, 6, 7), "docs/STAGE_1_5_BENCH_PACKAGE.md validation/bench_stage1_5/sheets.md"),
    "2": ((20,), "tests/test_stage2_models.py docs/RUN_9_COMBINED_VIRTUAL_SIGN_OFF.md"),
    "2.5": ((20, 21), "docs/STAGE_2_5_FEASIBILITY_REVIEW.md"),
    "3": ((4, 18), "scripts/check_license_firewall.py tests/test_dpdp_privacy.py"),
    "3.5": ((4, 18, 19), "docs/DATASET_PROVENANCE_AUDIT.md tests/test_mixed_private.py"),
    "4": (
        (11, 19),
        "docs/R34_MIXED_TRAINING.md ml/training/R34_PREFLIGHT.md scripts/hardware/mixed.py",
    ),
    "4.5": ((11,), "scripts/hardware/compile_r34.py scripts/hardware/export_hailo_calib_set.py"),
    "5": (
        (7, 8, 12, 13, 14),
        "pod/time_sync.py pod/bench/fusion.py tests/test_pod_fusion_and_imu.py",
    ),
    "5.5": ((10, 12, 14), "docs/ARCH_C_FIELD_READINESS.md tests/test_field_readiness.py"),
    "6": (
        (9,),
        "protocol/hazard_packet.c protocol/hazard_packet.py tests/test_protocol_and_rf_compliance.py",
    ),
    "6.5": ((9,), "pod/bench/loaded.py tests/test_link_portability.py"),
    "7": (
        (16,),
        "glasses/phase2_reference/src/main.c glasses/firmware_c/tests/test_glasses_safety.c",
    ),
    "7.5": ((16, 24), "validation/hil/hil_replay_harness.py tests/test_hil_replay.py"),
    "8": (
        (5, 22),
        "hardware/pcb/carrier/BOM.csv hardware/pcb/carrier/pod_carrier.net hardware/pcb/carrier/placement_review.csv",
    ),
    "8.5": ((23, 24), "hardware/pcb/POWER_HOLDUP.md docs/filings/ICAT_MANESAR_CTL_TEST_PLAN.md"),
    "9": (
        (10, 20, 21),
        "hardware/mechanical/pod_tether_retention_spec.yaml tests/test_run9b_college_solvers.py",
    ),
    "9.5": ((5, 22, 26), "docs/DAY1_DEPLOYMENT_CHECKLIST.md tests/test_day1.py"),
    "10A": (
        (17, 23),
        "tests/test_stage10a_scenarios.py tests/integration/test_hardware_realworld_stress.py",
    ),
    "10B": ((17,), "docs/G3_HFE_PREREGISTERED_PROTOCOL.md"),
    "11-G1": ((6, 20, 21), "virtual_gates/gate1v_optics_heat.py"),
    "11-G2": ((7, 9, 10, 23, 24), "virtual_gates/gate2v_pod_radio.py"),
    "11-G3": ((17,), "virtual_gates/gate3v_human_factors.py docs/G3_HFE_PREREGISTERED_PROTOCOL.md"),
    "11-G4": ((25,), "virtual_gates/gate4v_arai_track.py"),
    "11-G5": ((18, 29, 30), "virtual_gates/gate5v_shadow_fleet.py docs/DAY1_FLEET.md"),
    "11.5": ((26,), "docs/SIM_TO_REAL_GAP_LEDGER.md docs/HARA_FMEA_SOTIF.md"),
    "12": (
        (27, 28, 30),
        "docs/compliance/india_regulatory_dossier_2026.md validation/eol/unit_traceability_bundle.py tests/test_eol_stations.py",
    ),
    "12.5": (
        (29, 30),
        "docs/VALIDATION_5GATES.md validation/virtual_lab/test_release_acceptance.py",
    ),
}


def stages(plan: str) -> dict[str, str]:
    section = plan.split("| Stage | Change | Scope | Exit artifact |", 1)[-1].split("### 5.2", 1)[0]
    rows = [
        line.strip("|").split("|")
        for line in section.splitlines()
        if line.startswith("| ") and "[" in line
    ]
    if any(len(r) != 4 or not r[-1].strip() for r in rows) or [r[0].strip() for r in rows] != list(
        COVERAGE
    ):
        raise ValueError("missing, reordered or untracked plan stage")
    return {r[0].strip(): r[3].strip() for r in rows}


def inventory(root: Path = ROOT) -> dict[str, Any]:
    exits = stages((root / PLAN).read_text(encoding="utf8"))
    refs: dict[str, str] = {}
    entries = []
    mapped: set[int] = set()
    for stage, (ids, patterns) in COVERAGE.items():
        paths = []
        for pattern in patterns.split():
            files = sorted(root.glob(pattern))
            if not files or (stage == "0.5" and len(files) != 12):
                raise ValueError(f"missing review input {pattern}")
            for file in files:
                if file.resolve() != file or not file.is_file() or not file.stat().st_size:
                    raise ValueError(f"invalid review input {file.name}")
                key = file.relative_to(root).as_posix()
                refs[key] = hashlib.sha256(file.read_bytes()).hexdigest()
                paths.append(key)
        mapped.update(ids)
        entries.append(
            dict(stage=stage, exit_artifact=exits[stage], tasks=ids, review_inputs=paths)
        )
    if mapped != set(range(1, len(TASKS) + 1)):
        raise ValueError("unmapped roadmap task")
    return dict(
        stages=entries,
        tasks=[dict(id=i, **vars(task)) for i, task in enumerate(TASKS, 1)],
        sha256=refs,
        commercial_release=False,
        hef="BLOCKED_SDK_UNAVAILABLE",
        physical_gates=verify()["gates"],
        release_allowed=False,
    )


def markdown(data: dict[str, Any]) -> str:
    lines = [
        "# Manoj’s Architecture C handoff",
        "",
        "This index connects the [master plan](ROADVISION_AI_PRO_MASTER_PLAN_V2.0.md) to the shared backlog. The project issues have no individual assignee. Issue numbers here refer to GitHub tasks. The risk register uses a separate numbering system.",
        "",
        "Every link is a review input. Exit artifacts still require the stated measurements, approvals or records. All physical gates remain **PHYSICAL_GATE_OPEN**. HEF remains **BLOCKED_SDK_UNAVAILABLE**. Keep field activation and commercial use disabled.",
        "",
        "Run `python -m scripts.ci.stage_readiness --check` for the current SHA-256 inventory. Use `--write` to regenerate this index after an approved plan change. Neither command contacts GitHub or changes task states.",
        "",
        "| Stage | Required exit artifact | Related issues | Review inputs |",
        "|---|---|---|---|",
    ]
    for row in data["stages"]:
        issues = ", ".join(f"[#{k}](#task-{k})" for k in row["tasks"])
        files = ", ".join(f"[{Path(path).name}](../{path})" for path in row["review_inputs"])
        lines.append(f"| {row['stage']} | {row['exit_artifact']} | {issues} | {files} |")
    lines.extend(
        [
            "",
            "## Backlog acceptance criteria",
            "",
            "| Task | Phase | Scope | Evidence needed |",
            "|---|---|---|---|",
        ]
    )
    for task in data["tasks"]:
        k = task["id"]
        url = f"https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/{k}"
        lines.append(
            f'| <a id="task-{k}"></a>[#{k}]({url}) | {task["phase"]} | {task["title"]} | {task["acceptance"]} |'
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--write", action="store_true")
    action.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = inventory()
    path = ROOT / REPORT
    if args.write:
        path.write_text(markdown(report), encoding="utf8", newline="\n")
    elif path.read_text(encoding="utf8") != markdown(report):
        parser.error("stage index differs from the plan or issue definitions")
    print(json.dumps(report, indent=2))
