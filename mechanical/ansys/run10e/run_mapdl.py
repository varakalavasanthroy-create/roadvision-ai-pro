"""Run the available assembly surrogate and explicitly block unsupported full-product claims."""

from __future__ import annotations

import argparse
import csv
import re
import shutil
import subprocess
from pathlib import Path

from mechanical.ansys.run10e.common import EXES, OUT, PHYSICAL, ROOT, sha, write


def main(work: Path) -> None:
    work.mkdir(parents=True, exist_ok=False)
    source = ROOT / "mechanical/ansys/structural_fea/pod_mount_120kmh_full_assembly.mac"
    original = source.read_text("ascii")
    # Repair the known reserved-parameter collision and enable meaningful SOLU/CNVG.
    deck = re.sub(r"\bmid\b", "matid", original)
    deck = deck.replace("ANTYPE,STATIC", "ANTYPE,STATIC\nNLGEOM,ON\nAUTOTS,ON\nNSUBST,5,50,1")
    input_file = work / "input.mac"
    input_file.write_text(deck, encoding="ascii", newline="\n")
    shutil.copyfile(Path(__file__), work / "driver.py")
    output = work / "assembly.out"
    command = [str(EXES["mapdl"]), "-b", "-smp", "-np", "2", "-j", "assembly",
               "-i", str(input_file), "-o", str(output)]
    with (work / "launcher.log").open("w", encoding="utf8") as log:
        result = subprocess.run(command, cwd=work, stdout=log, stderr=subprocess.STDOUT, check=False,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    transcript = output.read_text(errors="replace") if output.exists() else ""
    error = re.search(r"NUMBER OF ERROR\s+MESSAGES ENCOUNTERED=\s*(\d+)", transcript)
    warning = re.search(r"NUMBER OF WARNING MESSAGES ENCOUNTERED=\s*(\d+)", transcript)
    version = re.search(r"Release: (.*?)\s+Platform: WINDOWS x64", transcript)
    rows = []
    table = work / "assembly_fos.csv"
    if table.exists():
        with table.open(newline="") as handle:
            rows = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(handle)]
    passed = (result.returncode == 0 and error is not None and int(error[1]) == 0
              and "RUN COMPLETED" in transcript and version is not None
              and "2026 R1" in version[1] and "26.1" in version[1]
              and len(rows) == 10 and {(r["step"], r["mat"]) for r in rows}
              == {(s, m) for s in (1, 2) for m in range(1, 6)})
    report = {
        "schema_version": 1, "status": "NATIVE_SOLVER_PASS" if passed else "NATIVE_SOLVER_FAIL",
        "requirements_status": "OPEN_MODEL_SCOPE", "full_scope_gate": "BLOCKED_MISSING_INPUT",
        "native_run_attempted": True, "exit_code": result.returncode,
        "software_version": version[1].strip() if version else None,
        "error_count": int(error[1]) if error else None, "warning_count": int(warning[1]) if warning else None,
        "native_execution_scope": "Inherited pod/mount/strap shared-node surrogate; no glasses, PCB or solder joints",
        "requested_native_scope": "Full Architecture C pod + glasses assembly",
        "factor_of_safety_min": min((r["fos"] for r in rows), default=None), "cases": rows,
        "modal_10_2000hz_verified": False, "random_vibration_verified": False,
        "thermal_stress_verified": False, "optical_datum_0p05mm_verified": False,
        "blockers": [
            "Native full-pod CAD meshing is available separately; reviewed assembly joints, fasteners, contacts and complete material stackups remain missing.",
            "The supplied macro covers only an ideal bonded pod/mount surrogate; its road PSD is provisional and 5-500 Hz.",
            "User supplied 50 g/11 ms half-sine shock; approved 1000-2000 Hz PSD amplitudes, load directions and damping remain unqualified.",
            "AWR2944 BOM is FCBGA-266 12x12 mm, 0.65 mm pitch, but its land pattern/PCB stackup is UNASSIGNED.",
            "A BGA pitch alone does not specify solder geometry, fatigue/plasticity models or package allowables.",
            "No qualified thermal field or optical coupler datums/constraints exist for a 0.05 mm alignment verdict.",
        ],
        "source_sha256": sha(source), "executed_input_sha256": sha(input_file),
        "transcript_sha256": sha(output) if output.exists() else None,
        "native_csv_sha256": sha(table) if table.exists() else None,
        "work_local_only": work.relative_to(ROOT).as_posix(), "physical_gates": PHYSICAL,
    }
    write(OUT / "mapdl_summary.json", report)
    print(report["status"], report["software_version"], "diagnostic FoS", report["factor_of_safety_min"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    main(args.work.resolve())
