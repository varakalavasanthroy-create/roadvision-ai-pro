import re
from collections import Counter
from pathlib import Path

import pytest

from mechanical.ansys.thermal_cfd.generate_fluent_mesh import check, write_mesh
from mechanical.ansys.thermal_cfd.prepost import prepare


def test_assembly(tmp_path: Path) -> None:
    mesh = tmp_path / "glasses_cht.msh"
    write_mesh(mesh)
    text = mesh.read_text()
    zones = {name: int(z) for z, name in re.findall(r"\(45 \((\d+) \S+ (\S+?)\)", text)}
    expected = set(
        "az91d_brow tr90_temple_left tr90_temple_right skin_contact_nose skin_contact_temple ambient_air_38c heat_source_pcb_0p65w".split()
    )
    prepare(tmp_path, assembly=True)
    for tag, power in [(5000, 0.5), (5625, 0.5625), (6500, 0.65)]:
        jou = (tmp_path / f"38C_{tag}.jou").read_text()
        refs = set(" ".join(re.findall(r"(?:/set/\S+|facet-max) (.*?) \(\)", jou)).split())
        assert expected <= refs <= zones.keys()
        assert jou.splitlines()[1] == '/file/set-tui-version "26.1"'
        assert "/file/read-case glasses_cht.msh" in jou
        assert "(rpsetvar 'rv/ambient 311.15)" in jou
        assert "heat_source_pcb_0p65w () sources" in jou and jou.count("() sources") == 1
        rate = float(jou.split("rpsetvar 'rv/source ")[1].split(")")[0])
        assert 0.50 <= power <= 0.65
        assert rate * source_volume(text, zones["heat_source_pcb_0p65w"]) == pytest.approx(power)
    report = tmp_path / "skin-38C_5625.txt"
    report.write_text("skin_contact_nose 312\nskin_contact_temple 315\n")
    assert prepare(tmp_path, assembly=True)[2]["fluent_upper_c"] == 42.15


def source_volume(text: str, zid: int) -> float:
    nodes = [
        list(map(float, r.split())) for r in text.split(" 1 3)(\n")[1].split("))")[0].splitlines()
    ]
    hits: Counter[int] = Counter()
    corners: dict[int, set[int]] = {}
    faces = set()
    for section in text.split("(13 (")[2:]:
        for row in section.split(")(\n")[1].split("))")[0].splitlines():
            *quad, a, b = [int(v, 16) for v in row.split()]
            key = tuple(sorted(quad))
            assert key not in faces
            faces.add(key)
            for cell in (a, b):
                if cell:
                    hits[cell] += 1
                    corners.setdefault(cell, set()).update(quad)
    count = int(text.split("(12 (0 1 ")[1].split()[0], 16)
    assert set(hits) == set(range(1, count + 1)) and set(hits.values()) == {6}
    assert all(len(c) == 8 for c in corners.values())
    lo, hi = text.split(f"(12 ({zid:x} ")[1].split()[:2]
    volume = 0.0
    for cell in range(int(lo, 16), int(hi, 16) + 1):
        dv = 1.0
        for axis in range(3):
            coords = [nodes[n - 1][axis] for n in corners[cell]]
            dv *= max(coords) - min(coords)
        volume += dv
    return volume


def test_deterministic_dry_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    results = check()
    assert results["check"] == "DETERMINISTIC_INPUTS"
    assert results["fluent"] == "BLOCKED_MISSING_INPUT"
    assert not list(tmp_path.iterdir())
