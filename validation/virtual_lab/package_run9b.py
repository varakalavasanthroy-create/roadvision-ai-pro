"""Assemble the offline desktop folder without launching any desktop application."""

import ast
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import yaml

from mechanical.ansys.thermal_cfd.prepost import prepare
from validation.virtual_lab.mesh import write_mesh

ROOT = Path(__file__).resolve().parents[2]
DECKS = ROOT / "mechanical/ansys"
CAD = ROOT / "mechanical/cad"
DESKTOP = Path(__file__).with_name("desktop")
BUNDLE = ROOT / "build/college_desktop_run9b"


def validate(bundle: Path) -> None:
    for src in bundle.rglob("*.py"):
        ast.parse(src.read_text("utf8"), str(src))
    for src in (bundle / "structural_fea").glob("*.mac"):
        deck = src.read_text("ascii")
        for opening, closing in [("*DO,", "*ENDDO"), ("*IF,", "*ENDIF"), ("*CFOPEN", "*CFCLOS")]:
            if deck.count(opening) != deck.count(closing):
                raise ValueError(src)
        if (
            not deck.index("/PREP7")
            < deck.index("/SOLU")
            < deck.index("SOLVE")
            < deck.index("/POST1")
        ):
            raise ValueError(src)
    thermal = bundle / "thermal_cfd"
    jou = (thermal / "glasses_thermal_fluent.jou").read_text("ascii")
    udf = (thermal / "thermal_profiles.c").read_text("ascii")
    if (
        "@" in jou
        or jou.count("(") != jou.count(")")
        or "311.15" not in jou
        or "coupon.msh" not in jou
        or "skin-38C_5625.txt" not in jou
        or any(h not in jou or h not in udf for h in ("cabin_k", "brow_generation"))
    ):
        raise ValueError("journal bindings")
    if compiler := shutil.which("clang") or shutil.which("python-zig"):
        # Syntax only. This tiny declaration header is never shipped or used in Fluent.
        include = bundle.parent / "run9a/udf_check"
        include.mkdir(parents=True, exist_ok=True)
        (include / "udf.h").write_text(
            """typedef double real;
typedef int face_t;
real RP_Get_Real(const char*);
#define DEFINE_PROFILE(a,b,c) void a(int b,int c)
#define DEFINE_SOURCE(a,b,c,d,e) real a(int b,int c,real*d,int e)
#define begin_f_loop(f,t) for(f=0;f<1;f++)
#define end_f_loop(f,t)
real sample;
#define F_PROFILE(f,t,i) sample
""",
            "ascii",
        )
        subprocess.run(
            [
                compiler,
                *(["cc"] if "zig" in compiler else []),
                "-c",
                "-o",
                str(include / "thermal_profiles.obj"),
                "-I",
                str(include),
                str(thermal / "thermal_profiles.c"),
            ],
            check=True,
        )
    if shell := shutil.which("pwsh") or shutil.which("powershell"):
        command = """Get-ChildItem -Filter '*.ps1' | ForEach-Object {
            $e=$null
            [void][System.Management.Automation.Language.Parser]::ParseFile($_.FullName,[ref]$null,[ref]$e)
            if ($e.Count) {throw $e[0]}
        }"""
        subprocess.run(
            [shell, "-NoProfile", "-NonInteractive", "-Command", command], cwd=bundle, check=True
        )


def copy_structural_decks(dest: Path) -> None:
    """Materialize the exact CRLF inputs hashed by MAPDL on the desktop."""
    structural = DECKS / "structural_fea"
    evidence = json.loads((structural / "outputs/mapdl_fea_summary.json").read_text("utf8"))
    for key, name in [
        ("glasses", "glasses_frame_fit_apdl.mac"),
        ("mount", "pod_mount_120kmh_apdl.mac"),
    ]:
        deck = (structural / name).read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        if hashlib.sha256(deck).hexdigest() != evidence["runs"][key]["input_sha256"]:
            raise ValueError(f"Unverified MAPDL input {name}")
        (dest / name).write_bytes(deck)


def render_radome(params: Path) -> str:
    """Bind the desktop TEM coupon to the same RF window and reference plane."""
    cfg = yaml.safe_load(params.read_text("utf8"))
    wall = float(cfg["asa"]["thickness_mm"])
    gap = float(cfg["d_gap_opt_mm"])
    plane = float(cfg["fixture"]["patch_reference_z_mm"])
    if wall != cfg["t_wall_opt_mm"] or not (0.9 <= wall <= 2.3 and 1.2 <= gap <= 2.6):
        raise ValueError("unverified RF geometry")
    return (
        (DESKTOP / "radome.py.tmpl")
        .read_text("ascii")
        .replace("@WALL_MM@", str(wall))
        .replace("@GAP_MM@", str(gap))
        .replace("@PLANE_MM@", str(plane))
    )


def package(dest: Path = BUNDLE) -> Path:
    for child in (
        "results_from_college_desktop",
        "rf",
        "thermal_cfd",
        "fusion360",
        "structural_fea",
    ):
        (dest / child).mkdir(parents=True, exist_ok=True)
    for file in DESKTOP.iterdir():
        if file.suffix in (".ps1", ".md"):
            shutil.copyfile(file, dest / file.name)
    copy_structural_decks(dest / "structural_fea")
    src = DECKS / "thermal_cfd"
    target = dest / "thermal_cfd"
    for name in ["coupon.geo", "thermal_profiles.c", "thermal_boundary_conditions.yaml"]:
        shutil.copyfile(src / name, target / name)
    generated = dest.parent / "run9a/thermal"
    prepare(generated, DESKTOP / "coupon_template.jou")
    template = (generated / "38C_5625.jou").read_text("ascii")
    tokens = template[template.index("(rp-var") : template.index("/solve/initialize")]
    run = template[template.index("/solve/initialize") :]
    (target / "glasses_thermal_fluent.jou").write_text(
        tokens + (DESKTOP / "bootstrap.jou").read_text("ascii") + run, "ascii"
    )
    write_mesh(target / "coupon.msh")
    rf = DECKS / "rf_hfss_openems"
    shutil.copyfile(rf / "hfss_radome_params.yaml", dest / "rf/hfss_radome_params.yaml")
    (dest / "rf/radome.py").write_text(render_radome(rf / "hfss_radome_params.yaml"), "ascii")
    cfg = yaml.safe_load((rf / "hfss_radome_params.yaml").read_text("utf8"))
    for engine in ("openems", "yee_reference"):
        flag = rf / "outputs" / (engine + "_correlation.json")
        if not flag.exists():
            continue
        report = json.loads(flag.read_text("utf8"))
        if report["status"] in ("ANALYTICAL_PASS", "NATIVE_SOLVER_PASS"):
            if any(report.get(field) != cfg[field] for field in ("t_wall_opt_mm", "d_gap_opt_mm")):
                raise ValueError(f"Geometry mismatch in {flag.name}")
            shutil.copyfile(flag, dest / "rf" / flag.name)
            table = rf / "outputs" / (engine + "_s_params.csv")
            shutil.copyfile(table, dest / "rf" / table.name)
    if not list((dest / "rf").glob("*_s_params.csv")):
        raise ValueError("missing reference table")
    fusion = dest / "fusion360"
    shutil.copyfile(CAD / "budget.json", fusion / "budget.json")
    for key, stem in [
        ("glasses", "build_glasses_arch_c_fusion360"),
        ("pod", "build_exterior_pod_fusion360"),
    ]:
        path = fusion / stem
        path.mkdir(exist_ok=True)
        script = CAD / "fusion360" / (stem + ".py")
        shutil.copyfile(script, fusion / script.name)
        wrapper = script.read_text("utf8") + (DESKTOP / "fusion_export.py.tmpl").read_text(
            "utf8"
        ).replace("@MODEL@", key)
        (path / script.name).write_text(wrapper, "utf8")
        manifest = {
            "autodeskProduct": "Fusion360",
            "type": "script",
            "id": str(uuid5(NAMESPACE_URL, stem)),
            "author": "RoadVision",
            "description": {"": "Run 9B " + key},
            "version": "1.0.0",
            "runOnStartup": False,
            "supportedOS": "windows",
        }
        (path / (stem + ".manifest")).write_text(json.dumps(manifest, indent=2), "utf8")
    shutil.copyfile(CAD / "budget.json", dest / "budget.json")
    validate(dest)
    files = {
        file.relative_to(dest).as_posix(): hashlib.sha256(file.read_bytes()).hexdigest()
        for file in sorted(dest.rglob("*"))
        if file.is_file()
        and file != dest / "manifest.json"
        and "results_from_college_desktop" not in file.parts
    }
    (dest / "manifest.json").write_text(
        json.dumps(
            dict(
                status="PENDING_COLLEGE_DESKTOP_EXECUTION",
                physical="PHYSICAL_GATE_OPEN",
                files=files,
            ),
            indent=2,
        )
        + "\n",
        "utf8",
    )
    return dest


if __name__ == "__main__":
    print(package())
