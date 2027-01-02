"""Launch real SpaceClaim 2026 R1 and promote only kernel-verified CAD evidence."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import EXES, PHYSICAL, ROOT, sha, version, write
from mechanical.cad.spaceclaim.run10e_design import design
from mechanical.cad.spaceclaim.run10e_r2_design import design_r2
from mechanical.cad.spaceclaim.run10e_r3_design import design_r3
from mechanical.cad.spaceclaim.run10e_r4_design import design_r4
from mechanical.cad.spaceclaim.run10e_r5_design import design_r5

HERE = Path(__file__).resolve().parent


def run(work: Path, r2: bool = False, r3: bool = False, temple_collar: bool = False,
        left_root_rounds: bool = False, d5_edge_rounds: bool = False, r4: bool = False,
        keyway_mouth: bool = False, r5: bool = False) -> None:
    work.mkdir(parents=True, exist_ok=False)
    if r5:
        config = design_r5()
    elif r4:
        config = design_r4(keyway_mouth)
    elif r3:
        config = design_r3(temple_collar, left_root_rounds, d5_edge_rounds)
    else:
        config = design_r2() if r2 else design()
    write(work / "design-input.json", config)
    script = (HERE / "build_run10e.scscript").read_text("utf8").replace("__WORK__", repr(str(work)))
    (work / "build_run10e.scscript").write_text(script, encoding="utf8", newline="\n")
    bootstrap = ("# Python Script, API Version = V261\nimport json, traceback\n"
                 f"work = {str(work)!r}\ntry:\n    execfile(work + '/build_run10e.scscript', globals())\n"
                 "except Exception:\n    with open(work + '/native-result.json', 'w') as handle:\n"
                 "        handle.write(json.dumps({'native_script_completed':False, 'products':{}, "
                 "'errors':[traceback.format_exc()]}))\n")
    (work / "native_driver.py").write_text(bootstrap, encoding="utf8", newline="\n")
    shutil.copyfile(HERE / "run10e_design.py", work / "run10e_design.py")
    command = [str(EXES["spaceclaim"]), "/Headless=True", "/Splash=False", "/Welcome=False",
               f"/RunScript={work / 'native_driver.py'}",
               "/ScriptAPI=261", "/ExitAfterScript=True"]
    with (work / "launch.log").open("w", encoding="utf8") as log:
        result = subprocess.run(command, cwd=work, stdout=log, stderr=subprocess.STDOUT, check=False,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    raw_file = work / "native-result.json"
    raw: dict[str, Any] = json.loads(raw_file.read_text("utf8")) if raw_file.exists() else {
        "native_script_completed": False, "products": {}, "errors": ["Native result missing"]}
    products = {}
    if r2 or r3 or r4 or r5:
        shutil.copyfile(HERE / "run10e_r2_design.py", work / "run10e_r2_design.py")
    if r3 or r4 or r5:
        shutil.copyfile(HERE / "run10e_r3_design.py", work / "run10e_r3_design.py")
    if r4 or r5:
        shutil.copyfile(HERE / "run10e_r4_design.py", work / "run10e_r4_design.py")
    if r5:
        shutil.copyfile(HERE / "run10e_r5_design.py", work / "run10e_r5_design.py")
    out = work / "verified-exports" if r2 or r3 or r4 or r5 else HERE / "outputs"
    out.mkdir(exist_ok=True)
    for name, product in raw["products"].items():
        parts = product["parts"]
        geometry_mass = sum(p["mass_g"] for p in parts)
        total = geometry_mass + config["payload_allowance_g"][name]
        extent = [max(p["maximum_mm"][a] for p in parts)-min(p["minimum_mm"][a] for p in parts) for a in range(3)]
        geometry_ok = (all(p["is_closed"] and p["is_manifold"] and p["volume_mm3"] > 0
                           and p["naked_edge_count"] == 0 for p in parts)
                       and not product["interferences"] and not product["interference_check_errors"])
        mass_ok = total <= (44 if name == "glasses" else 340)
        envelope_ok = name == "glasses" or all(a <= b+1e-6 for a,b in zip(extent,[115,68,42],strict=True))
        products[name] = {**product, "geometry_mass_g": geometry_mass, "conservative_total_mass_g": total,
                          "payload_allowance_g": config["payload_allowance_g"][name], "bounding_box_mm": extent,
                          "geometry_checks_pass": geometry_ok, "mass_pass": mass_ok, "envelope_pass": envelope_ok}
        for extension in ("step", "png"):
            for path in work.glob(f"run10e_{name}*.{extension}"):
                if extension == "step" and path.name != f"run10e_{name}.step":
                    continue
                if extension == "step" and path.stat().st_size >= 10_000_000:
                    raise ValueError("STEP export exceeds compact-artifact limit")
                shutil.copyfile(path, out / path.name)
    passed = (result.returncode == 0 and raw["native_script_completed"] and not raw["errors"]
              and set(products) == set(config.get("native_products", ("glasses", "pod")))
              and all(p["geometry_checks_pass"] for p in products.values()))
    installed = version(EXES["spaceclaim"])
    exports_ok = all((work / f"run10e_{name}.{ext}").is_file()
                     for name in products for ext in ("scdocx", "step"))
    targets_pass = (passed and exports_ok and installed.get("ProductVersion") == "2026.1.0.0"
                    and all(p["mass_pass"] and p["envelope_pass"]
                            and p["named_groups"] >= len(p["parts"]) for p in products.values()))
    report = {
        "schema_version": 1, "status": "NATIVE_SOLVER_PASS" if passed else "NATIVE_SOLVER_FAIL",
        "requirements_status": "PASS" if targets_pass else "FAIL_CAD_ACCEPTANCE", "native_run_attempted": True,
        "acceptance_scope": "Native B-rep geometry, named body groups, nominal envelope and conservative mass estimate only",
        "software_version": f"ANSYS SpaceClaim {installed.get('ProductVersion')} / file {installed.get('FileVersion')} / API V261",
        "executable_metadata": installed, "exit_code": result.returncode,
        "products": products, "errors": raw["errors"], "design_targets": config["targets"],
        "limitations": config["limitations"], "physical_gates": PHYSICAL,
        "geometry_and_mass_targets_pass": targets_pass,
        "native_work_local_only": work.relative_to(ROOT).as_posix(),
        "input_sha256": {name: sha(work / name) for name in
                         ("design-input.json", "build_run10e.scscript", "native_driver.py",
                          *(p.name for p in sorted(work.glob("run10e*_design.py"))))},
        "native_result_sha256": sha(raw_file) if raw_file.exists() else None,
        "transcript_sha256": sha(work / "launch.log"),
        "local_native_exports_sha256": {p.name: sha(p) for p in work.glob("run10e_*.*")
                                         if p.suffix in {".scdoc", ".scdocx", ".step", ".igs", ".x_t"}},
        "artifacts_sha256": {p.name: sha(p) for p in out.glob("run10e_*.*") if p.suffix in {".step", ".png"}},
    }
    write(out / "run10e_cad_report.json", report)
    print(report["status"], {k: {f:p[f] for f in ("geometry_checks_pass", "conservative_total_mass_g", "bounding_box_mm")} for k,p in products.items()}, raw["errors"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    revision = parser.add_mutually_exclusive_group()
    revision.add_argument("--r2", action="store_true")
    revision.add_argument("--r3", action="store_true")
    revision.add_argument("--r4", action="store_true")
    revision.add_argument("--r5", action="store_true")
    parser.add_argument("--temple-collar", action="store_true")
    parser.add_argument("--left-root-rounds", action="store_true")
    parser.add_argument("--d5-edge-rounds", action="store_true")
    parser.add_argument("--keyway-mouth", action="store_true")
    args = parser.parse_args()
    if args.temple_collar and not args.r3:
        parser.error("--temple-collar requires --r3")
    if args.left_root_rounds and not args.temple_collar:
        parser.error("--left-root-rounds requires --temple-collar")
    if args.d5_edge_rounds and not args.r3:
        parser.error("--d5-edge-rounds requires --r3")
    if args.keyway_mouth and not args.r4:
        parser.error("--keyway-mouth requires --r4")
    run(args.work.resolve(), args.r2, args.r3, args.temple_collar, args.left_root_rounds,
        args.d5_edge_rounds, args.r4, args.keyway_mouth, args.r5)
