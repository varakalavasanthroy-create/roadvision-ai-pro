"""Native Workbench-to-Mechanical geometry/mesh transfer, without invented material qualification."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from mechanical.ansys.run10e.common import EXES, ROOT, sha, write


def main(cad: Path, work: Path) -> None:
    work.mkdir(parents=True, exist_ok=False)
    mechanical = f'''import json,traceback
from System.IO import File
info={{'analysis_executed':False}}
try:
    bodies=ExtAPI.DataModel.Project.Model.Geometry.GetChildren(DataModelObjectCategory.Body,True)
    info['body_names']=[str(b.Name) for b in bodies]
    ExtAPI.DataModel.Project.Model.Mesh.ElementSize=Quantity('1 [mm]')
    ExtAPI.DataModel.Project.Model.Mesh.GenerateMesh()
    mesh=ExtAPI.DataModel.MeshDataByName('Global')
    info['nodes']=mesh.NodeCount
    info['elements']=mesh.ElementCount
    info['status']='NATIVE_CAD_MESH_TRANSFER_COMPLETED'
except Exception:
    info['status']='BLOCKED_NATIVE_MESH_TRANSFER'
    info['error']=traceback.format_exc()
File.WriteAllText({str(work / 'mechanical.json')!r},json.dumps(info,indent=2))
'''
    journal = f'''import json,traceback
result={{'analysis_executed':False}}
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
    Save(FilePath={str(work / 'assembly.wbpj')!r},Overwrite=True)
    result['status']='WORKBENCH_TRANSFER_FINISHED'
except Exception:
    result['status']='BLOCKED_WORKBENCH_TRANSFER'
    result['error']=traceback.format_exc()
with open({str(work / 'workbench.json')!r},'w') as handle:
    handle.write(json.dumps(result,indent=2))
'''
    source = work / "transfer.wbjn"
    source.write_text(journal, encoding="ascii", newline="\n")
    with (work / "launcher.log").open("w", encoding="utf8") as log:
        result = subprocess.run([str(EXES["workbench"]), "-B", "-R", str(source)], cwd=work,
                                stdout=log, stderr=subprocess.STDOUT, check=False,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    evidence = {"exit_code": result.returncode, "cad_sha256": sha(cad), "journal_sha256": sha(source),
                "work_local_only": work.relative_to(ROOT).as_posix(),
                "workbench": json.loads((work / "workbench.json").read_text()) if (work / "workbench.json").exists() else None,
                "mechanical": json.loads((work / "mechanical.json").read_text()) if (work / "mechanical.json").exists() else None,
                "launcher_sha256": sha(work / "launcher.log")}
    write(work / "transfer-result.json", evidence)
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cad", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    main(args.cad.resolve(), args.work.resolve())
