"""Offline discovery only. Do not start a driving server or any college software."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "validation/virtual_lab/laptop_solver_inventory.json"
BASES = [
    Path(s) for s in ("D:/tools", "C:/tools", "C:/Program Files", "C:/msys64", str(Path.home()))
]
NAMES = {
    "ngspice": ("ngspice_con.exe", "ngspice", "ngspice.exe"),
    "openEMS": ("openEMS", "openEMS.exe"),
    "CARLA": ("CarlaUE4.exe", "CarlaUnreal.exe", "CarlaUE4.sh"),
    "west": ("west", "west.exe"),
    "OpenSCAD": ("openscad.com", "openscad", "openscad.exe"),
    "MATLAB": ("matlab", "matlab.exe"),
    "KiCad": ("kicad-cli", "kicad-cli.exe"),
}


def capture(args: list[str], timeout: int = 30) -> str:
    try:
        r = subprocess.run(args, capture_output=True, timeout=timeout, check=True)
        return (r.stdout + r.stderr).replace(b"\0", b"").decode("utf8", "replace").strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def locate(tool: str) -> str:
    for name in NAMES[tool]:
        if path := shutil.which(name):
            return path
    for base in BASES:
        if not base.is_dir():
            continue
        for folder in sorted(base.iterdir()):
            if not folder.name.lower().startswith(
                (tool.lower(), "zephyr", "mingw", "ucrt", "clang", "usr", "spice", "mathworks")
            ):
                continue
            for name in NAMES[tool]:
                for level in ("", "bin/", "*/", "*/bin/", "*/Scripts/", "*/*/bin/"):
                    if found := next(folder.glob(level + name), None):
                        return str(found)
    return ""


def version(tool: str, path: str) -> str:
    if not path:
        return ""
    if tool == "MATLAB":
        info = Path(path).parents[1] / "VersionInfo.xml"
        if info.exists():
            return " ".join(re.findall(r"<(?:version|release)>([^<]+)", info.read_text()))
        return Path(path).parents[1].name
    if tool == "CARLA":
        return "verify via client/server handshake"
    # Windows openEMS 0.37 prints its version in the supported help banner.
    if tool == "openEMS":
        banner = capture([path, "--help"])
        match = re.search(r"openEMS.*?version\s+v?([0-9.]+)", banner, re.IGNORECASE)
        if match:
            return match[1]
    out = capture([path, {"KiCad": "version", "ngspice": "-v"}.get(tool, "--version")])
    return next(
        (line.strip("* ") for line in out.splitlines() if re.search(r"\d+\.\d+|ngspice-\d+", line)),
        "unresolved",
    )


def discover() -> dict[str, Any]:
    items: dict[str, Any] = {}
    for name in NAMES:
        path = locate(name)
        items[name] = {"path": path, "version": version(name, path), "found": bool(path)}
    zbase = os.environ.get("ZEPHYR_BASE", "")
    zpaths = [Path(s) for s in [zbase] if s] + [
        base / rel for base in BASES for rel in ("zephyrproject/zephyr", "zephyr", "zephyr/zephyr")
    ]
    items["zephyr"] = {
        "ZEPHYR_BASE": zbase,
        "native_boards": [
            str(b)
            for z in zpaths
            if (z / "boards").is_dir()
            for b in (z / "boards").rglob("native_*")
            if b.is_dir() and b.name in ("native_sim", "native_posix")
        ],
        "cc": shutil.which("gcc"),
        "cmake": shutil.which("cmake"),
        "ninja": shutil.which("ninja"),
    }
    items["wsl"] = {}
    if wsl := shutil.which("wsl.exe"):
        for distro in capture([wsl, "-l", "-q"]).splitlines():
            if not re.fullmatch(r"[-\w.]+", distro):
                continue
            cmd = """for x in west gcc cmake ninja openEMS ngspice openscad python3; do command -v "$x"; done
echo "ZEPHYR_BASE=$ZEPHYR_BASE"
if command -v west >/dev/null; then west --version; fi
if [ -n "$ZEPHYR_BASE" ] && [ -r "$ZEPHYR_BASE/VERSION" ]; then
  awk '/^VERSION_MAJOR /{a=$3}/^VERSION_MINOR /{b=$3}/^PATCHLEVEL /{print "Zephyr " a "." b "." $3}' "$ZEPHYR_BASE/VERSION"
fi
find /home /opt /root /usr/local -name native_sim -o -name native_posix -o -name west -o -name zephyr-env.sh -o -name openEMS 2>/dev/null
python3 -c 'import importlib.util as u;print([m for m in ("CSXCAD","openEMS") if u.find_spec(m)])' 2>/dev/null || true"""
            items["wsl"][distro] = capture(
                [wsl, "-d", distro, "--exec", "sh", "-lc", cmd], 60
            ).splitlines()
    py = [
        Path(sys.executable),
        Path(os.environ.get("LOCALAPPDATA", ".")) / "Microsoft/WindowsApps/python.exe",
    ]
    for base in BASES:
        for pattern in (
            "verification/*/venv/Scripts/python.exe",
            "*EMS*/**/python.exe",
            "*carla*/venv/Scripts/python.exe",
            "zephyr*/.venv/Scripts/python.exe",
            "python/*/python.exe",
        ):
            py.extend(base.glob(pattern))
    code = """import sys,json,importlib,importlib.metadata
out={'version':sys.version.split()[0]}
for m in ['carla','CSXCAD','openEMS','matplotlib','west']:
 try:
  mod=importlib.import_module(m)
  try: ver=importlib.metadata.version(m)
  except importlib.metadata.PackageNotFoundError: ver=getattr(mod,'__version__','unknown')
  out[m]=str(ver)
 except (ImportError,OSError):pass
print(json.dumps(out))"""
    items["python"] = {}
    for p in dict.fromkeys(py):
        if p.is_file():
            data = capture([str(p), "-c", code])
            for line in data.splitlines():
                if line.startswith('{"version"'):
                    items["python"][str(p)] = json.loads(line)
    items["CARLA"]["wheels"] = []
    if items["CARLA"]["path"]:
        home = Path(items["CARLA"]["path"]).parent
        items["CARLA"]["wheels"] = [
            str(p) for p in sorted(home.glob("PythonAPI/carla/dist/carla*.whl"))
        ]
        recorded = ROOT / "simulation/virtual_loop/outputs/carla_live_summary.json"
        if recorded.exists():
            result = json.loads(recorded.read_text("utf8"))
            if result.get("status") == "NATIVE_SOLVER_PASS":
                items["CARLA"].update(
                    version=result["server"],
                    source="last matching loopback server handshake",
                    summary=recorded.relative_to(ROOT).as_posix(),
                )
    items["college"] = {
        "ANSYS": "PENDING_COLLEGE_DESKTOP_EXECUTION",
        "Fusion360": "PENDING_COLLEGE_DESKTOP_EXECUTION",
    }
    items["physical"] = "PHYSICAL_GATE_OPEN"
    return items


if __name__ == "__main__":
    data = discover()
    INVENTORY.write_text(json.dumps(data, indent=2) + "\n", "utf8", newline="\n")
    print(INVENTORY)
