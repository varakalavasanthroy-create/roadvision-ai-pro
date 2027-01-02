"""Execute native full-model modal, ISO PSD and half-sine shock screening.

The linear modes are not a qualified prestressed/BGA model. Raw native modal
stress tensors and modal coordinates support reproducible linear postprocessing.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import time
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import ROOT, sha, write
from mechanical.ansys.run10e.full_screening import execute, post_macro


def modal(base: Path, work: Path, count: int = 60) -> dict[str, Any]:
    work.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(Path(__file__), work / "driver.py")
    source = (base / "rvmodel").as_posix()
    deck = f"RESUME,'{source}',db\nALLSEL,ALL\n/PREP7\nFDELE,ALL,ALL\nBFDELE,ALL,TEMP\nBFEDELE,ALL,TEMP\nFINISH\n"
    deck += (f"/SOLU\nANTYPE,MODAL\nPSTRES,OFF\nMODOPT,LANB,{count}\n"
             f"MXPAND,{count},,,YES,,YES\nMODCONT,ON\nOUTRES,ALL,ALL\n"
             "ACEL,1,0,0\nSOLVE\nACEL,0,1,0\nSOLVE\nACEL,0,0,1\nSOLVE\nFINISH\nSAVE,rvmodal,db\n"
             "/POST1\nRSYS,0\n*CFOPEN,frequencies,csv\n*VWRITE\n('mode,frequency_hz')\n")
    for index in range(1, count+1):
        deck += f"*GET,rvfreq,MODE,{index},FREQ\n*VWRITE,{index},rvfreq\n(F5.0,',',E22.14)\n"
    deck += "*CFCLOS\nFINISH\n"
    result = execute(work, "modal", deck)
    result["basis_assumption"] = "Unprestressed linear eigenbasis; static preload/ambient thermal fields evaluated separately"
    result["requested_modes"] = count
    write(work / "modal-result.json", result)
    return result


def clone_modes(modal_work: Path, case: Path, job: str, copy_results: bool = True) -> None:
    case.mkdir(parents=True, exist_ok=False)
    for ext in ("mode", "full", "emat", "esav", "mlv", "rst"):
        if ext == "rst" and not copy_results:
            continue
        source = modal_work / f"modal.{ext}"
        if source.exists():
            shutil.copy2(source, case / f"{job}.{ext}")
            manifest = modal_work / "basis.sha256.json"
            if manifest.exists():
                expected = json.loads(manifest.read_text())["files"][source.name]
                assert sha(case / f"{job}.{ext}") == expected == sha(source), f"Changed native basis: {source}"
    shutil.copy2(modal_work / "rvmodal.db", case / "rvmodal.db")


def thermal(base: Path, work: Path, product: str) -> dict[str, Any]:
    work.mkdir(parents=True, exist_ok=False)
    metadata = json.loads((base / "model-metadata.json").read_text())
    ambient = 55 if product == "pod" else 38
    source = (base / "rvmodel").as_posix()
    deck = (f"RESUME,'{source}',db\nALLSEL,ALL\n/SOLU\nANTYPE,STATIC\nNLGEOM,OFF\n"
            f"ACEL,0,0,9.80665\nBF,ALL,TEMP,{ambient}\n")
    for parameter in metadata["bolt_element_parameters"]:
        deck += f"BFE,{parameter},TEMP,1,{ambient-100/(193e9*5.03e-6*17e-6):.12g}\n"
    deck += "OUTRES,ALL,ALL\nTIME,1\nSOLVE\n"
    deck += post_macro(metadata["materials"], "thermal-results")
    if metadata["bolt_element_parameters"]:
        deck += "/POST1\nSET,LAST\nESEL,S,TYPE,,9001\nETABLE,rvax,SMISC,1\n*CFOPEN,bolt-forces,csv\n*VWRITE\n('bolt_id,axial_force_n')\n"
        for index, parameter in enumerate(metadata["bolt_element_parameters"]):
            deck += f"*GET,rvbf,ELEM,{parameter},ETAB,rvax\n*VWRITE,{index+1},rvbf\n(F4.0,',',E22.14)\n"
        deck += "*CFCLOS\nALLSEL,ALL\nFINISH\n"
    deck += ("/POST1\nSET,LAST\nESEL,S,ENAME,,185,187\n/GRAPHICS,FULL\n/SHOW,PNG\n"
             f"/TITLE,Run10E {product} uniform ambient thermal-strain SCREEN ONLY\n"
             "/VIEW,1,1,1,1\n/AUTO,1\nPLESOL,S,EQV\n/SHOW,CLOSE\nFINISH\n")
    result = execute(work, "thermal", deck)
    result.update({"uniform_ambient_c": ambient, "reference_c": 20,
                   "qualification": "SCREENING_ASSUMPTION", "imported_cfd_temperature_field": False})
    write(work / "result.json", result)
    return result


def psd(modal_work: Path, metadata: dict[str, Any], axis: int, count: int, base: Path, attempt: int = 1) -> dict[str, Any]:
    job = "psd_" + "xyz"[axis]
    work = modal_work / (job if attempt == 1 else f"{job}_{attempt:02d}")
    work.mkdir(parents=True, exist_ok=False)
    shutil.copy2(modal_work / "rvmodal.db", work / "rvmodal.db")
    direction = [int(i == axis) for i in range(3)]
    # SED requires a component of the constrained nodes for PSD base excitation.
    fixed = re.findall(r"(?m)^D,([^,]+),(?:ALL|UX|UY|UZ),0$", (base / "prepare.mac").read_text("ascii"))
    assert fixed, "No native fixture constraints found for base excitation"
    selection = "NSEL,NONE\n" + "".join(f"NSEL,A,NODE,,{node}\n" for node in sorted(set(fixed)))
    deck = ("RESUME,rvmodal,db\n" + selection + "CM,RVBASE,NODE\nALLSEL,ALL\n"
            f"/SOLU\nANTYPE,SPECTR\nMODDIR,ON,'{modal_work.as_posix()}',modal\nACEL,0,0,0\nFDELE,ALL,ALL\n"
            f"SPOPT,PSD,{count},YES\nDMPRAT,0.02\nPSDUNIT,1,ACEL\n"
            + psd_profile_commands() +
            f"SED,{direction[0]},{direction[1]},{direction[2]},RVBASE\nPFACT,1,BASE\n"
            f"PSDCOM,0,{count},,TOTAL\nPSDRES,DISP,REL\nSOLVE\nFINISH\n")
    # PSD writes statistical results directly as load step 3, not an MCOM macro.
    deck += psd_post(metadata)
    result = execute(work, job, deck)
    result.update({"axis": "XYZ"[axis], "band_hz": [10, 1000], "damping_ratio": .02,
                   "reference_hours_per_axis": 8, "physical_exposure_performed": False,
                   "requirements_status": "OPEN_MODEL_SCOPE",
                   "input_grid": psd_profile(), "remote_modal_files_read_only": True,
                   "covariance_valid": "mode i = mode j) is negative" not in (work / f"{job}.out").read_text(errors="replace")})
    write(work / "result.json", result)
    return result


def psd_profile() -> dict[str, Any]:
    """Refine the approved piecewise log-log curve without extrapolating it."""
    frequency = [10., 20., 40., 80., 160., 320., 400., 600., 800., 1000.]
    exponent = math.log(.2/30)/math.log(400/10)
    values = [30*(f/10)**exponent if f < 400 else .2 for f in frequency]
    return {"frequency_hz": frequency, "psd_m2_s4_per_hz": values,
            "derivation": "Exact piecewise log-log interpolation of approved 10/400/1000 Hz anchors; no extrapolation"}


def psd_profile_commands() -> str:
    profile = psd_profile()
    commands = []
    for prefix, values in (("PSDFRQ,1,,", profile["frequency_hz"]), ("PSDVAL,1,", profile["psd_m2_s4_per_hz"])):
        for first in range(0, len(values), 7):
            commands.append(prefix + ",".join(f"{value:.15g}" for value in values[first:first+7]))
    return "\n".join(commands)+"\n"


def psd_post(metadata: dict[str, Any]) -> str:
    rows = ["/POST1", "SET,3,1", "RSYS,SOLU", "ALLSEL,ALL", "*CFOPEN,rms-results,csv", "*VWRITE",
            "('body_id,mat,peak_native_psd_eqv_pa,max_ux_sigma_m,max_uy_sigma_m,max_uz_sigma_m')"]
    for item in metadata["materials"]:
        rows += [f"CMSEL,S,RVE{item['body_id']:03d}", "ETABLE,ERAS", "ETABLE,rvvm,S,EQV,MAX",
                 "ESORT,ETAB,rvvm,0", "*GET,rvstress,SORT,0,MAX", "EUSORT", "NSLE,S"]
        for axis in "xyz":
            rows += [f"NSORT,U,{axis.upper()}", f"*GET,rv{axis},SORT,0,MAX", "NUSORT"]
        rows += [f"*VWRITE,{item['body_id']},{item['mat']},rvstress,rvx,rvy,rvz",
                 "(F4.0,',',F5.0,4(',',E22.14))", "ALLSEL,ALL"]
    rows += ["*CFCLOS", "FINISH"]
    return "\n".join(rows)+"\n"


def fields(modal_work: Path, base: Path, count: int) -> dict[str, Any]:
    metadata = json.loads((base / "model-metadata.json").read_text())
    mapping = json.loads((ROOT / metadata["mesh_work_local_only"] / "body-map.json").read_text())
    ids = sorted(int(n[0]) for n in mapping["nodes"])
    assert ids == list(range(1, ids[-1]+1)), "Native solid node IDs must be contiguous for this exporter"
    nn = len(ids)
    rows = ["RESUME,rvmodal,db", "/POST1", "FILE,modal,rst", "RSYS,0", "ESEL,S,ENAME,,185,187",
            "*GET,rvne,ELEM,0,COUNT", "*GET,rvemin,ELEM,0,NUM,MIN", "*GET,rvemax,ELEM,0,NUM,MAX",
            "*IF,rvemax-rvemin+1,NE,rvne,THEN", "*MSG,ERROR", "Noncontiguous solid elements; reject vector field export.",
            "*ENDIF", "*DIM,rvstress,ARRAY,rvne,7", f"*DIM,rvshape,ARRAY,{nn},4",
            "*VGET,rvstress(1,1),ELEM,,ELIST"]
    rows += [f"rvshape({i},1)={i}" for i in range(1, nn+1)]
    for index in range(1, count+1):
        rows += [f"SET,1,{index}", "ETABLE,ERAS"]
        for component, label, col in (("X", "rvsx", 2), ("Y", "rvsy", 3), ("Z", "rvsz", 4),
                                      ("XY", "rvsxy", 5), ("YZ", "rvsyz", 6), ("XZ", "rvsxz", 7)):
            rows += [f"ETABLE,{label},S,{component}", f"*VGET,rvstress(1,{col}),ELEM,rvemin,ETAB,{label}"]
        rows += [f"*CFOPEN,mode_stress_{index:03d},csv", "*VLEN,rvne", "*VWRITE,rvstress(1,1),rvstress(1,2),rvstress(1,3),rvstress(1,4),rvstress(1,5),rvstress(1,6),rvstress(1,7)",
                 "(F12.0,6(',',E22.14))", "*CFCLOS", "ALLSEL,ALL"]
        for component, col in (("X", 2), ("Y", 3), ("Z", 4)):
            rows += [f"*VGET,rvshape(1,{col}),NODE,1,U,{component}"]
        rows += [f"*CFOPEN,mode_shape_{index:03d},csv", f"*VLEN,{nn}", "*VWRITE,rvshape(1,1),rvshape(1,2),rvshape(1,3),rvshape(1,4)",
                 "(F12.0,3(',',E22.14))", "*CFCLOS", "ESEL,S,ENAME,,185,187"]
    rows += ["ALLSEL,ALL", "FINISH"]
    return execute(modal_work, "fields", "\n".join(rows)+"\n")


def static_fields(base: Path, results: Path, work: Path) -> dict[str, Any]:
    work.mkdir(parents=True, exist_ok=False)
    meta = json.loads((base / "model-metadata.json").read_text())
    mapping = json.loads((ROOT / meta["mesh_work_local_only"] / "body-map.json").read_text())
    nn = max(int(row[0]) for row in mapping["nodes"])
    rows = [f"RESUME,'{(base / 'rvmodel').as_posix()}',db", "/POST1", f"FILE,'{(results / 'thermal').as_posix()}',rst",
            "SET,LAST", "RSYS,0", "ESEL,S,ENAME,,185,187", "*GET,rvne,ELEM,0,COUNT", "*GET,rvemin,ELEM,0,NUM,MIN",
            "*DIM,rvs,ARRAY,rvne,8", "*VGET,rvs(1,1),ELEM,,ELIST", "*VGET,rvs(1,2),ELEM,rvemin,ATTR,MAT"]
    for component, label, col in (("X", "rvsx", 3), ("Y", "rvsy", 4), ("Z", "rvsz", 5),
                                  ("XY", "rvsxy", 6), ("YZ", "rvsyz", 7), ("XZ", "rvsxz", 8)):
        rows += [f"ETABLE,{label},S,{component}", f"*VGET,rvs(1,{col}),ELEM,rvemin,ETAB,{label}"]
    rows += ["*CFOPEN,baseline-stress,csv", "*VLEN,rvne", "*VWRITE,rvs(1,1),rvs(1,2),rvs(1,3),rvs(1,4),rvs(1,5),rvs(1,6),rvs(1,7),rvs(1,8)",
             "(2(F12.0,','),5(E22.14,','),E22.14)", "*CFCLOS", "ALLSEL,ALL", f"*DIM,rvu,ARRAY,{nn},4"]
    rows += [f"rvu({i},1)={i}" for i in range(1, nn+1)]
    for component, col in (("X", 2), ("Y", 3), ("Z", 4)):
        rows += [f"*VGET,rvu(1,{col}),NODE,1,U,{component}"]
    rows += ["*CFOPEN,baseline-shape,csv", f"*VLEN,{nn}", "*VWRITE,rvu(1,1),rvu(1,2),rvu(1,3),rvu(1,4)",
             "(F12.0,3(',',E22.14))", "*CFCLOS", "FINISH"]
    return execute(work, "baseline-fields", "\n".join(rows)+"\n")


def shock(modal_work: Path, axis: int, sign: int, count: int, max_frequency: float,
          basis: Path | None = None) -> dict[str, Any]:
    job = f"shock_{'xyz'[axis]}_{'p' if sign > 0 else 'm'}"
    work = modal_work / job
    if basis is None:
        clone_modes(modal_work, work, job, copy_results=False)
    else:
        work.mkdir(parents=True, exist_ok=False)
        shutil.copy2(basis / "rvmodal.db", work / "rvmodal.db")
    # At least 20 integration steps per highest retained modal period.
    dt = min(1e-4, 1/(20*max_frequency))
    dt = .2/math.ceil(.2/dt)
    rows = ["RESUME,rvmodal,db", "*DIM,rva,TABLE,112,1,1,TIME"]
    for index in range(111):
        t = index*.0001
        a = sign*30*9.80665*math.sin(math.pi*t/.011)
        rows += [f"rva({index+1},0)={t:.12g}", f"rva({index+1},1)={a:.15g}"]
    rows += ["rva(112,0)=0.2", "rva(112,1)=0", "/SOLU", "ANTYPE,TRANS"]
    rows += [f"TRNOPT,MSUP,{count},,1,YES,NMK,YES"]
    if basis is not None:
        rows += [f"MODDIR,ON,'{basis.as_posix()}',modal"]
    rows += ["DMPRAT,0.02", "ACEL,0,0,0", "LVSCALE,0,1", "LVSCALE,0,2", "LVSCALE,0,3", f"DELTIM,{dt:.15g}",
             "KBC,0", "OUTRES,NSOL,ALL", "SOLVE", f"LVSCALE,%rva%,{axis+1}", "TIME,0.2", "SOLVE", "FINISH",
             "SAVE,rvtrans,db"]
    result = execute(work, job, "\n".join(rows)+"\n")
    result.update({"direction": ("+" if sign > 0 else "-") + "XYZ"[axis], "peak_g": 30,
                   "pulse_s": .011, "ringdown_end_s": .2, "time_step_s": dt,
                   "retained_modes": count, "damping_ratio": .02, "requirements_status": "OPEN_MODEL_SCOPE"})
    write(work / "result.json", result)
    return result


def main(base: Path, work: Path, count: int, phase: str, attempt: int = 1) -> None:
    metadata = json.loads((base / "model-metadata.json").read_text())
    if phase == "modal":
        modal(base, work, count)
    elif phase == "fields":
        fields(work, base, count)
    elif phase == "psd":
        for axis in range(3):
            psd(work, metadata, axis, count, base, attempt)
    else:
        import csv
        with (work / "frequencies.csv").open(newline="") as handle:
            frequencies = [float(row["frequency_hz"]) for row in csv.DictReader(handle)]
        keep = next((i+1 for i, freq in enumerate(frequencies) if freq >= 2000), len(frequencies))
        assert min(frequencies) > 1e-3, "Unconstrained/rigid-body mode: do not run shock screening"
        for axis in range(3):
            for sign in (1, -1):
                shock(work, axis, sign, keep, frequencies[keep-1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--count", type=int, default=60)
    parser.add_argument("--phase", choices=["modal", "fields", "psd", "shock", "thermal", "static-fields"], required=True)
    parser.add_argument("--results", type=Path)
    parser.add_argument("--product", choices=["pod", "glasses"], default="pod")
    parser.add_argument("--attempt", type=int, default=1)
    parser.add_argument("--wait-for-modal", action="store_true")
    args = parser.parse_args()
    if args.wait_for_modal:
        assert args.phase == "psd"
        deadline = time.monotonic()+10800
        while not (args.work / "modal-result.json").exists():
            result = args.work / "modal.json"
            if result.exists():
                assert json.loads(result.read_text())["clean_native_exit"], "Native modal analysis failed"
            assert time.monotonic() < deadline, "Native modal analysis has not completed"
            time.sleep(5)
    if args.phase == "static-fields":
        assert args.results is not None
        static_fields(args.base.resolve(), args.results.resolve(), args.work.resolve())
    elif args.phase == "thermal":
        thermal(args.base.resolve(), args.work.resolve(), args.product)
    else:
        main(args.base.resolve(), args.work.resolve(), args.count, args.phase, args.attempt)
