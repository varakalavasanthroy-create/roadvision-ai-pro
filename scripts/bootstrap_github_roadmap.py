"""Create or reconcile the thirty milestone-backed RoadVision backlog issues."""
import argparse
import json
import os
import re
import subprocess
from dataclasses import dataclass
from typing import Any, cast

LABELS = {
    "phase-1-mvp": "1967d2", "phase-2-dvt": "174a7c", "phase-3-pvt": "4338a8",
    "safety-sotif": "b91c1c", "rf-radar": "632ca8", "optics-hud": "147d55",
    "edge-ai": "035d7b", "mechanical-thermal": "935d00", "regulatory-india": "1e5a3c",
    "ip-fto": "7a354f",
}
MILESTONES = ("M1: 6-Month MVP", "M2: 12-Month DVT & ARAI Track",
              "M3: 24-Month BIS/WPC & PVT 1k Units")


@dataclass(frozen=True)
class Task:
    phase: int
    title: str
    scope: str
    acceptance: str


# Order in this list is cross-team execution priority; IDs survive title edits.
TASKS = (
    Task(1, "Stage 1 patent FTO search", "ip-fto", "Record jurisdictions, claims and counsel review."),
    Task(1, "Apply for DST NIDHI-PRAYAS 2.0", "regulatory-india", "Archive eligibility and application receipt."),
    Task(1, "Freeze Architecture C SRS", "safety-sotif", "Approve limits, exceptions and test traceability."),
    Task(1, "Enforce Commercial License Firewall", "edge-ai", "CI rejects restricted packages and artifacts."),
    Task(1, "Procure MVP hardware", "mechanical-thermal", "Record supplier revisions and incoming inspection."),
    Task(1, "Bench-test waveguide straylight and VLT", "optics-hud", "Demonstrate Gate 1 on reference builds."),
    Task(1, "Validate AWR2944 chirp configuration", "rf-radar", "Measure occupied band and all EIRP limits."),
    Task(1, "Implement 1 PPS time synchronization", "rf-radar", "Capture less than 1 ms hardware alignment."),
    Task(1, "Exercise 5 GHz 64-byte link and BLE fallback", "rf-radar", "Verify on-air profile, CRC and timeout."),
    Task(1, "Load-test 120 km/h dual-lock pod mount", "mechanical-thermal", "Retain pod and verify independent locks."),
    Task(1, "Port RT-DETR and UFLD to INT8", "edge-ai", "Record checkpoint provenance and NPU parity."),
    Task(1, "Calibrate camera-radar extrinsics", "edge-ai", "Publish residuals and recalibration conditions."),
    Task(1, "Measure optical entropy degradation", "edge-ai", "Validate threshold over controlled fog and glare."),
    Task(1, "Validate dual-IMU head/chassis decoupling", "safety-sotif", "Pass mirror-check and mount-slip cases."),
    Task(1, "Prepare IPO provisional patent filings", "ip-fto", "Record counsel approval and filing receipt."),
    Task(1, "Implement minimal HUD firmware", "optics-hud", "Scope hardware blanking and foveal exclusion."),
    Task(2, "Run CARLA adverse-weather pilot", "edge-ai", "Archive deterministic fault-injection results."),
    Task(2, "Pilot consented shadow-mode fleet logging", "safety-sotif", "Audit consent, redaction and withdrawal."),
    Task(2, "Run IndiaAI compute training", "edge-ai", "Track approved datasets, metrics and reproducibility."),
    Task(2, "Run pod and glasses thermal CFD/FEA", "mechanical-thermal", "Correlate model to thermal chamber data."),
    Task(2, "Qualify photonics suppliers", "optics-hud", "Measure yield, VLT, uniformity and straylight."),
    Task(2, "Fabricate Rev-A Rogers radar PCB", "rf-radar", "Record stack-up, bring-up and emissions evidence."),
    Task(2, "Run fog, rain and vibration validation", "mechanical-thermal", "Pass Gate 2 including blockage detection."),
    Task(2, "Run pre-compliance RF and optical tests", "regulatory-india", "Archive spectra, exposure and optical reports."),
    Task(2, "Complete ARAI Pune closed-track validation", "regulatory-india", "Obtain Gate 4 report and disposition."),
    Task(2, "Sign off DFMEA, PFMEA and SOTIF", "safety-sotif", "Close unacceptable hazards with reviewed evidence."),
    Task(3, "Submit BIS CRS filing", "regulatory-india", "Obtain category decision and submission evidence."),
    Task(3, "Submit WPC ETA filings", "regulatory-india", "Cover radar and approved 5 GHz/BLE equipment."),
    Task(3, "Secure three anchor fleet pilot MOUs", "regulatory-india", "Record three signed MOUs and data terms."),
    Task(3, "Run 1,000-unit PVT and 10,000 km shadow gate", "mechanical-thermal", "Archive PVT yields and Gate 5 sign-off."),
)


class Github:
    def __init__(self, repo: str, executable: str) -> None:
        if not re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", repo):
            raise ValueError("expected OWNER/REPO")
        self.repo, self.executable = repo, executable

    def api(self, endpoint: str, payload: dict[str, Any] | None = None) -> Any:
        command = [self.executable, "api", f"repos/{self.repo}{endpoint}"]
        if payload is None:
            command.extend(["--paginate", "--slurp"])
        else:
            command.extend(["--method", "POST", "--input", "-"])
        result = subprocess.run(
            command, input=json.dumps(payload) if payload is not None else None,
            capture_output=True, text=True, encoding="utf-8", check=True,
        )
        return json.loads(result.stdout)

    def list(self, endpoint: str) -> list[dict[str, Any]]:
        return [item for page in self.api(endpoint) for item in page]


def bootstrap(github: Github) -> tuple[int, int, int]:
    labels = {entry["name"] for entry in github.list("/labels?per_page=100")}
    existing_milestones = {m["title"]: m for m in github.list("/milestones?state=all&per_page=100")}
    issues = github.list("/issues?state=all&per_page=100")
    by_id = {
        marker: issue for issue in issues if "pull_request" not in issue
        for marker in re.findall(r"<!-- roadvision-roadmap:(RV-[0-9]{2}) -->", issue["body"] or "")
    }
    created = [0, 0, 0]
    for name, color in LABELS.items():
        if name not in labels:
            github.api("/labels", {"name": name, "color": color})
            created[0] += 1
    for title in MILESTONES:
        if title not in existing_milestones:
            existing_milestones[title] = github.api("/milestones", {"title": title})
            created[1] += 1
    phases = ("phase-1-mvp", "phase-2-dvt", "phase-3-pvt")
    for priority, task in enumerate(TASKS, 1):
        work_id = f"RV-{priority:02}"
        milestone = existing_milestones[MILESTONES[task.phase - 1]]
        if work_id in by_id:
            actual = by_id[work_id]
            actual_labels = {label["name"] for label in actual["labels"]}
            if not {task.scope, phases[task.phase - 1]} <= actual_labels or (
                not actual.get("milestone") or actual["milestone"]["number"] != milestone["number"]
            ):
                raise ValueError(f"{work_id} already exists with drifted roadmap metadata")
            continue
        created_issue = github.api("/issues", {
            "title": f"{work_id} | {task.title}",
            "body": (f"<!-- roadvision-roadmap:{work_id} -->\n"
                     f"## Scope\n\n{task.title}\n\n"
                     f"## Acceptance\n\n- [ ] {task.acceptance}\n\n"
                     f"Priority {priority} of {len(TASKS)}."),
            "labels": [phases[task.phase - 1], task.scope], "milestone": milestone["number"],
        })
        print(f"{work_id}: #{created_issue['number']}", flush=True)
        created[2] += 1
    return cast(tuple[int, int, int], tuple(created))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", help="OWNER/REPO")
    args = parser.parse_args()
    counts = bootstrap(Github(args.repo, os.environ.get("ROADVISION_GH", "gh")))
    print(f"Created labels/milestones/issues: {counts[0]}/{counts[1]}/{counts[2]}")
    print(f"Managed labels/milestones/issues: {len(LABELS)}/{len(MILESTONES)}/{len(TASKS)}")


if __name__ == "__main__":
    main()
