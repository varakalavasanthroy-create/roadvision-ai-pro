"""Export native full B-rep meshes and explicit bonded contact graphs for MAPDL screening."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

from mechanical.ansys.run10e.common import EXES, ROOT, sha, write


def bond_graph(names: list[str], product: str) -> list[tuple[str, str]]:
    pairs = []
    for name in names:
        target = ""
        if product == "pod":
            if name == "IP67_HOUSING_PROPOSAL":
                continue
            target = "IP67_HOUSING_PROPOSAL"
            if name.startswith("ALUMINUM_FIN_") or name.endswith("_AL_HEAT_PEDESTAL"):
                target = "CNC_ALUMINUM_TOP_HEATSINK"
            elif name.endswith("_TIM_PAD"):
                target = name.removesuffix("_TIM_PAD") + "_AL_HEAT_PEDESTAL"
            elif name.startswith("AWR2944_2P2W"):
                target = "AWR2944_TIM_PAD"
            elif name.startswith("IMX8MP_3P5W"):
                target = "IMX8MP_TIM_PAD"
            elif name.startswith("HAILO8L_2P0W"):
                target = "HAILO8L_TIM_PAD"
            elif name == "D6_CHASSIS_IMU":
                target = "MAIN_PCB_ENVELOPE"
            elif name == "PTFE_LINER_0P350MM":
                target = "ASA_RADOME_0P900MM_15DEG"
            elif name == "ASA_RADOME_0P900MM_15DEG":
                target = "RADOME_PERIMETER_GASKET"
            elif name == "RADAR_PATCH_REFERENCE_BOARD_AIRGAP_1P900MM":
                target = "MAIN_PCB_ENVELOPE"  # Explicit rigid equivalent board link, separately tagged below.
            elif name == "HDR_CAMERA_LENS_ENVELOPE":
                target = "CAMERA_RADIAL_SEALING_RING"
            elif name == "CAMERA_RADIAL_SEALING_RING":
                target = "RECESSED_HDR_CAMERA_BARREL"
            elif name == "RECESSED_HDR_CAMERA_BARREL":
                target = "CAMERA_BARREL_TO_HOUSING_SEAL"
            elif name == "GLAND_CABLE_4MM_SEALING_ENVELOPE":
                target = "IP68_M8_GLAND_ENVELOPE"
            elif name == "IP68_M8_GLAND_ENVELOPE":
                target = "GLAND_TO_HOUSING_RADIAL_SEAL"
            elif name.startswith("MAGNET_"):
                target = "SUCTION_PAD_" + name.removeprefix("MAGNET_")
            elif name == "MAIN_PCB_ENVELOPE":
                continue
        else:
            if name == "AZ91D_BROW_D6_DATUM":
                continue
            target = "AZ91D_BROW_D6_DATUM"
            if name.startswith("CLEAR_LENS_ENVELOPE_"):
                target = "TR90_LENS_RIM_" + name.removeprefix("CLEAR_LENS_ENVELOPE_")
            elif name.startswith("TR90_CURVED_TEMPLE_"):
                target = "TI_SPRING_HINGE_" + name.removeprefix("TR90_CURVED_TEMPLE_")
            elif name.startswith("TMP112_CONTACT_SENSOR_"):
                target = "TR90_CURVED_TEMPLE_" + name.removeprefix("TMP112_CONTACT_SENSOR_")
            elif name.startswith("LEFT_"):
                target = "TR90_CURVED_TEMPLE_-1"
            elif name.startswith("MICROLED_"):
                target = "TR90_CURVED_TEMPLE_1"
            elif name == "UPPER_RIGHT_WAVEGUIDE_ZONE":
                target = "CLEAR_LENS_ENVELOPE_1"
            elif name in {"ICM42688P_BROW_MODULE", "VEML7700_BROW_MODULE"}:
                target = "BROW_IMU_ALS_HOUSING"
        assert target in names, (name, target)
        pairs.append((name, target))
    if product == "pod":
        pairs.extend(("MAIN_PCB_ENVELOPE", name) for name in names if name.startswith("M2P5_STANDOFF_"))
        pairs.extend((name, "MAIN_PCB_ENVELOPE") for name in names if name.startswith(("AWR2944_2P2W", "IMX8MP_3P5W", "HAILO8L_2P0W")))
    return pairs


def main(cad: Path, product: str, work: Path, element_mm: float = 2.5, refine_mm: float | None = None,
         r5: bool = False) -> None:
    work.mkdir(parents=True, exist_ok=False)
    native_cad: dict[str, Any] = json.loads((cad.parent / "native-result.json").read_text())
    parts = native_cad["products"][product]["parts"]
    pairs = bond_graph([p["name"] for p in parts], product)
    config = {"product": product, "bonds": pairs, "parts": parts,
              "element_mm": element_mm, "refine_mm": refine_mm,
              "qualification": "SCREENING_ASSUMPTION",
              "radar_reference_board_link": "Equivalent support to main PCB; detailed antenna-board attachments unavailable"}
    if r5:
        mount = json.loads(Path(__file__).with_name("screening_inputs.json").read_text())["mount"]
        config["d5_fastener_xy_mm"] = mount["fastener_xy_mm"]
    write(work / "config.json", config)
    mechanical = (Path(__file__).with_name("export_screening_mesh.py.tmpl").read_text()
                  .replace("__WORK__", repr(str(work))))
    (work / "mechanical.py").write_text(mechanical, encoding="ascii", newline="\n")
    journal = f'''import json,traceback
result={{}}
try:
    Reset()
    system=GetTemplate(TemplateName='Static Structural',Solver='ANSYS').CreateSystem()
    geometry=system.GetContainer(ComponentName='Geometry')
    geometry.SetFile(FilePath={str(cad)!r})
    system.GetComponent(Name='Geometry').Update(AllDependencies=True)
    model=system.GetContainer(ComponentName='Model')
    model.Edit(Hidden=True)
    model.SendCommand(Language='Python',Command={mechanical!r})
    model.Exit()
    Save(FilePath={str(work / 'screening.wbpj')!r},Overwrite=True)
    result['status']='NATIVE_MESH_EXPORT_COMPLETED'
except Exception:
    result['status']='BLOCKED_NATIVE_MESH_EXPORT'
    result['error']=traceback.format_exc()
with open({str(work / 'workbench.json')!r},'w') as handle:
    handle.write(json.dumps(result,indent=2))
'''
    source = work / "export.wbjn"
    source.write_text(journal, encoding="ascii", newline="\n")
    with (work / "launcher.log").open("w", encoding="utf8") as log:
        run = subprocess.run([str(EXES["workbench"]), "-B", "-R", str(source)], cwd=work,
                             stdout=log, stderr=subprocess.STDOUT, check=False,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    result = {"exit_code": run.returncode, "cad_sha256": sha(cad), "journal_sha256": sha(source),
              "work_local_only": work.relative_to(ROOT).as_posix(),
              "native_export": json.loads((work / "export.json").read_text()) if (work / "export.json").exists() else None}
    write(work / "result.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cad", type=Path, required=True)
    parser.add_argument("--product", choices=["pod", "glasses"], required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--element-mm", type=float, default=2.5)
    parser.add_argument("--refine-mm", type=float)
    args = parser.parse_args()
    main(args.cad.resolve(), args.product, args.work.resolve(), args.element_mm, args.refine_mm)
