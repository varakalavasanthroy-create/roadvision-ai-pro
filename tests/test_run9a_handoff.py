import json
import math
from pathlib import Path

import pytest

from mechanical.cad.opensource.mass_cog_budget_verifier import BUDGET, verify
from mechanical.cad.opensource.render import OUT, volumes
from validation.virtual_lab.ingest_college_desktop_results import ingest
from validation.virtual_lab.mesh import write_mesh
from validation.virtual_lab.package_run9b import copy_structural_decks


def test_desktop_postprocessor_is_self_contained(tmp_path: Path) -> None:
    copy_structural_decks(tmp_path)
    body = (tmp_path / "pod_mount_120kmh_apdl.mac").read_text("ascii")
    assert body.count("*CFOPEN,mount_metrics,csv") == 1
    assert "*VWRITE,k,pathid,peakvm,peakdef,drag,axial" in body and body.count("*CFCLOS") == 1
    fit = (tmp_path / "glasses_frame_fit_apdl.mac").read_text("ascii")
    assert "*CFOPEN,fit_metrics,csv" in fit and "*CFOPEN,fit_modal,csv" in fit


def test_coupled_coupon(tmp_path: Path) -> None:
    mesh = tmp_path / "coupon.msh"
    write_mesh(mesh)
    body = mesh.read_text()
    assert body.count("(") == body.count(")")
    assert "(12 (0 1 2530 0))" in body
    assert all(
        term in body
        for term in (
            "skin-contact",
            "cabin-inlet",
            "coupled-1",
            "coupled-13",
            "az91d",
            "tr90",
            "air",
        )
    )


@pytest.mark.parametrize("model", ["glasses", "pod"])
def test_native_mass(model: str) -> None:
    report = json.loads((OUT / "openscad_report.json").read_text("utf8"))[model]
    data = json.loads(BUDGET.read_text("utf8"))
    assert volumes(OUT / (model + ".stl"))[0] == pytest.approx(report["assembly_mm3"])
    assert abs(report["parts_mm3"] - report["assembly_mm3"]) < 0.2
    assert abs(report["mesh_plus_payload_g"] - verify(data, model)["mass_g"]) < 0.01
    assert (OUT / (model + ".png")).read_bytes().startswith(b"\x89PNG")


def test_return_validation(tmp_path: Path) -> None:
    def emit(name: str, data: str) -> None:
        p = tmp_path / name
        p.parent.mkdir(exist_ok=True)
        p.write_text(data, "utf8")

    for tool in ("fluent", "mapdl", "hfss"):
        emit(tool + "/version.json", json.dumps({"ProductVersion": "fixture"}))
    emit("fluent/skin-38C_5625.txt", "skin-contact 314.15")
    emit("fluent/result-38C_5625.dat.h5", "fixture")
    for log in (
        "fluent/console.log",
        "mapdl/glasses_frame_fit_apdl.out",
        "mapdl/pod_mount_120kmh_apdl.out",
    ):
        emit(log, "fixture")
    emit("mapdl/fit.csv", "134,1,12\n145,2,14\n156,3,18\n")
    emit("mapdl/mount.csv", "".join(f"{i},{j},0.0001\n" for i in (1, 2, 3) for j in (1, 2)))
    rf = "ghz,film_mm,s11_db,s21_db\n" + "".join(
        f"{i},{j},-9,-1\n" for i in range(77, 82) for j in (0, 0.2, 0.5, 1)
    )
    emit("hfss/radome.csv", rf)
    with pytest.raises(ValueError, match="missing"):
        ingest(tmp_path)
    data = json.loads(BUDGET.read_text("utf8"))
    for key in ("glasses", "pod"):
        emit(f"fusion360/{key}.step", "ISO-10303-21;\nDATA;\nENDSEC;\nEND-ISO-10303-21;")
        rows = []
        for part in data["parts"][key]:
            v = (math.prod(part["box"][3:]) - sum(math.prod(b[3:]) for b in part["cuts"])) / 1000
            rows.append(
                dict(
                    name=part["name"],
                    volume_cm3=v,
                    density_g_cm3=part["density"],
                    mass_g=v * part["density"],
                )
            )
        emit(
            f"fusion360/{key}.json",
            json.dumps(
                dict(
                    parts=rows,
                    product=key,
                    fusion_version="fixture",
                    allocated_payload_g=sum(r[1] for r in data["payloads"][key]),
                    total_g=verify(data, key)["mass_g"],
                )
            ),
        )
    report = ingest(tmp_path)
    assert report["status"] == "REVIEW_REQUIRED" and len(report["dry_rf_misses_ghz"]) == 5
    assert not report["thermal_within_limit"]
    emit("mapdl/fit_metrics.csv", "".join(f"{w},1,12,1e6,0.01\n" for w in (134, 145, 156)))
    with pytest.raises(ValueError, match="mount_metrics"):
        ingest(tmp_path)
    emit(
        "mapdl/mount_metrics.csv",
        "".join(f"{i},{j},2e6,0.002,4,3\n" for i in (1, 2, 3) for j in (1, 2)),
    )
    assert ingest(tmp_path)["mount"][0] == [1, 1, 0.002]
    for bad in [rf.replace(",1,-9", ",0,-9"), rf.replace("-9", "nan")]:
        emit("hfss/radome.csv", bad)
        with pytest.raises(ValueError):
            ingest(tmp_path)
    emit("hfss/radome.csv", rf)
    emit("fusion360/pod.step", "partial")
    with pytest.raises(ValueError, match="STEP"):
        ingest(tmp_path)
