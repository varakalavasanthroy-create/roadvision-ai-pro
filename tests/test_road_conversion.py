"""Run 10F tests. All source files are invented in temporary directories."""

import csv
import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from zipfile import ZipFile

import pytest
import yaml
from PIL import Image

from datasets.commercial import public_detection as gate
from datasets.commercial.road_annotations import (
    DATS,
    EVIDENCE,
    RAD,
    proposals,
    validate_road_release,
)
from ml.training.synthetic import CLASSES, SPLITS, Row, digest, encode
from scripts import prepare_road_datasets as prep
from scripts.acquire_public_detection import acquire
from scripts.build_road_notebook import render


def save(path: Path, obj: object) -> str:
    raw = encode(obj)
    path.write_bytes(raw)
    return digest(raw)


def voc(filename: str, label: str) -> bytes:
    return f"""<annotation><filename>{filename}</filename><size><width>100</width>
    <height>80</height></size><object><name>{label}</name><bndbox><xmin>11</xmin>
    <ymin>21</ymin><xmax>40</xmax><ymax>60</ymax></bndbox></object></annotation>""".encode()


def fixture(folder: Path) -> Row:
    data = prep.template()
    data.update(reviewer="fixture", rights_record="local-only-test", valid_until="2099-12-31")
    for sid, src in data["sources"].items():
        src.update(dict.fromkeys(prep.AUTH_FLAGS, True))
        for k in EVIDENCE:
            if k != "release":
                src[k] = "fixture"
        for k in ("image", "annotation"):
            src[k + "_license"] = "CC0-1.0"
            src[k + "_license_url"] = "https://example.invalid/terms"
        src["source_sha256"] = digest(sid.encode())
    data["sources"][RAD]["yolo_names"] = ["LMVs", "Road Damages", "Pedestrians", "Speed Bumps"]
    with (folder / "frames.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(prep.COLUMNS)
        for i, s in enumerate(SPLITS):
            for n, sid in enumerate((RAD, DATS)):
                prefix = f"rec{i}_mp4-20_jpg.rf.test" if not n else f"dats{i}"
                name = prefix + ".png"
                Image.new("RGB", (100, 80), (i * 50, 20 + n * 90, 30)).save(folder / name)
                if sid == RAD:
                    ann = prefix + ".txt"
                    (folder / ann).write_bytes(
                        b"0 .1 .5 .1 .2\n0 .3 .5 .1 .2\n"
                        b"1 .5 .5 .1 .2\n2 .7 .5 .1 .2\n3 .9 .5 .1 .2\n"
                    )
                    fmt = "yolo"
                else:
                    ann = prefix + ".xml"
                    (folder / ann).write_bytes(voc(name, "Animals"))
                    fmt = "voc_1based_inclusive"
                writer.writerow(
                    [
                        f"f{i}{n}",
                        sid,
                        s,
                        s,
                        s,
                        s,
                        f"record{i}{n}",
                        name,
                        digest((folder / name).read_bytes()),
                        ann,
                        digest((folder / ann).read_bytes()),
                        fmt,
                    ]
                )
    data["index"]["sha256"] = digest((folder / "frames.csv").read_bytes())
    return data


def worksheet(p: Path) -> tuple[str, Row]:
    auth = save(p / "rights", fixture(p))
    prep.index(p, p / "rights", auth, p / "frames.csv", p / "index")
    pin = digest((p / "index").read_bytes())
    prep.prepare(p, p / "index", pin, p / "proposals")
    sheet: Row = json.loads((p / "proposals").read_bytes())
    sheet["reviewer"] = "test-only"
    for k, frame in sheet["frames"].items():
        frame["all_six_checked"] = True
        objects = frame["objects"]
        if k.endswith("0"):
            assert [o["target"] for o in objects] == ["", "", "", "pedestrian", "speed_breaker"]
            for j, v in enumerate(["vehicle", "2w_3w", "pothole"]):
                objects[j]["target"] = v
        else:
            assert objects[0]["target"] == ""
            objects[0]["target"] = "cattle"
            objects.append(dict(original="ADDED", bbox=[50, 30, 20, 20], target="dog"))
    return pin, sheet


def candidate(p: Path) -> Path:
    pin, sheet = worksheet(p)
    review_pin = save(p / "review", sheet)
    dest = p / "stage"
    prep.prepare(p, p / "index", pin, dest, p / "review", review_pin)
    return dest


def test_determinism_and_unapproved_template(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    p = tmp_path
    out = candidate(p)
    receipt = json.loads((out / "review_receipt.json").read_bytes())
    assert receipt["status"] == prep.PENDING
    prep.prepare(
        p,
        p / "index",
        receipt["intake_sha256"],
        p / "again",
        p / "review",
        receipt["worksheet_sha256"],
    )
    assert (out / "candidate.zip").read_bytes() == (p / "again/candidate.zip").read_bytes()
    with ZipFile(out / "candidate.zip") as z:
        assert len(z.namelist()) == 9
        for s in SPLITS:
            data = json.loads(z.read(f"{s}/annotations.json"))
            assert [o["name"] for o in data["categories"]] == list(CLASSES)
            assert sorted(o["category_id"] for o in data["annotations"]) == [1, 2, 3, 4, 4, 5, 6]
            assert b"_mp4-" not in z.read(f"{s}/annotations.json")
            assert b"record00" not in z.read(f"{s}/annotations.json")
    blank = out / "registry.UNAPPROVED.json"
    with pytest.raises(ValueError, match="not approved"):
        acquire(blank, digest(blank.read_bytes()), p / "forbidden", out / "candidate.zip")
    # A pin alone cannot make the generated empty permission fields valid.
    policy = yaml.safe_load(gate.POLICY.read_bytes())
    policy["public_detection"]["registry_sha256"] = [digest(blank.read_bytes())]
    cfg = p / "local.yaml"
    cfg.write_text(yaml.safe_dump(policy))
    monkeypatch.setattr(gate, "POLICY", cfg)
    with pytest.raises(ValueError, match="invalid grant"):
        gate.reviewed_sources(blank.read_bytes(), digest(blank.read_bytes()))


def test_readers() -> None:
    frame: Row = dict(image=dict(path="pic.jpg"), format="voc_1based_inclusive")
    assert proposals(frame, voc("pic.jpg", "Dog"), [], 100, 80) == [
        dict(original="Dog", target="dog", bbox=[10, 20, 30, 40])
    ]
    frame["format"] = "voc_0based_exclusive"
    assert proposals(frame, voc("pic.jpg", "dog"), [], 100, 80)[0]["bbox"] == [11, 21, 29, 39]
    with pytest.raises(ValueError, match="unsafe XML"):
        proposals(frame, b"<!DOCTYPE annotation>" + voc("pic.jpg", "cow"), [], 100, 80)
    with pytest.raises(ValueError, match="mismatch"):
        proposals(frame, voc("other.jpg", "dog"), [], 100, 80)
    frame["format"] = "createml"
    ml = [
        dict(
            image="pic.jpg",
            annotations=[dict(label="Cow", coordinates=dict(x=25, y=40, width=30, height=40))],
        )
    ]
    assert proposals(frame, encode(ml), [], 100, 80) == [
        dict(original="Cow", target="cattle", bbox=[10, 20, 30, 40])
    ]
    frame["format"] = "yolo"
    assert proposals(frame, b"0 0.25 0.5 0.3 0.5", ["car"], 100, 80)[0]["bbox"] == [10, 20, 30, 40]
    frame["format"] = "unlabeled"
    assert proposals(frame, b"", [], 100, 80) == []


@pytest.mark.parametrize(
    "line",
    [
        b"1 .5 .5 .1 .1",
        b"0 1 .5 .1 .1",
        b"0 nan .5 .4 .4",
        b"0 .1 .2 .3",
        b"0 .3 .4 .2 .2 .9",
        b"0 .1 .5 0 .1",
    ],
)
def test_malformed_yolo(line: bytes) -> None:
    with pytest.raises(ValueError):
        proposals(dict(image=dict(path="x.jpg"), format="yolo"), line, ["car"], 100, 80)


@pytest.mark.parametrize(
    "problem",
    [
        "rights",
        "expiry",
        "blocked",
        "mirror",
        "license",
        "placeholder",
        "retention",
        "same-release",
        "sha",
        "symlink",
        "group",
        "video",
        "traversal",
        "index",
        "quarantine",
        "duplicate",
    ],
)
def test_bad_inputs(
    tmp_path: Path, problem: str, file_symlink: Callable[[Path, Path], None]
) -> None:
    p = tmp_path
    data = fixture(p)
    source = data["sources"][DATS]
    csv_file = p / "frames.csv"
    if problem == "rights":
        source["relabeling_permitted"] = False
    elif problem == "expiry":
        data["valid_until"] = "2001-01-01"
    elif problem == "blocked":
        policy = yaml.safe_load(gate.POLICY.read_bytes())
        source["label_lineage"] = next(iter(policy["quarantined_datasets"]["IP-011"]))
    elif problem == "mirror":
        source["source_url"] = "https://example.invalid/mirror"
    elif problem == "license":
        source["image_license"] = "unknown"
    elif problem == "placeholder":
        source["label_lineage"] = " Unknown "
    elif problem == "retention":
        source["retention_record"] = "TBD"
    elif problem == "same-release":
        source["source_sha256"] = data["sources"][RAD]["source_sha256"]
    elif problem == "sha":
        source["source_sha256"] = "bad"
    elif problem == "symlink":
        (p / "dats1.png").unlink()
        file_symlink(p / "dats1.png", p / "dats2.png")
    elif problem in {"duplicate", "quarantine"}:
        # Keep the inventory valid so the pixel and lineage checks are actually exercised.
        name, raw = (
            ("dats1.png", (p / "dats2.png").read_bytes())
            if problem == "duplicate"
            else ("dats1.xml", voc("dats1.png", "Pandar128"))
        )
        old = digest((p / name).read_bytes())
        (p / name).write_bytes(raw)
        csv_file.write_text(csv_file.read_text().replace(old, digest(raw)))
        data["index"]["sha256"] = digest(csv_file.read_bytes())
    elif problem == "index":
        csv_file.write_bytes(csv_file.read_bytes() + b" ")
    else:
        before, after = {
            "group": ("record10", "record00"),
            "video": ("rec1_mp4", "rec0_mp4"),
            "traversal": ("dats1.png", "../dats1.png"),
        }[problem]
        csv_file.write_text(csv_file.read_text().replace(before, after))
        data["index"]["sha256"] = digest(csv_file.read_bytes())
    auth = save(p / "rights", data)
    with pytest.raises(ValueError):
        prep.index(p, p / "rights", auth, csv_file, p / "index")
        prep.prepare(p, p / "index", digest((p / "index").read_bytes()), p / "sheet")
    assert not (p / "sheet").exists()


@pytest.mark.parametrize(
    "issue",
    [
        "unchecked",
        "unresolved",
        "lost",
        "coverage",
        "box",
        "species",
        "changed",
        "edited",
        "missing",
        "negative",
    ],
)
def test_review_rejection(tmp_path: Path, issue: str) -> None:
    p = tmp_path
    pin, sheet = worksheet(p)
    row = sheet["frames"]["f00"]
    target = row["objects"][0]
    if issue == "unchecked":
        row["all_six_checked"] = False
    elif issue == "unresolved":
        target["target"] = ""
    elif issue == "lost":
        row["objects"].pop()
    elif issue == "coverage":
        target.update(target="exclude", reason="fixture")
    elif issue == "box":
        target["bbox"] = [8, 2, 0, 7]
    elif issue == "species":
        sheet["frames"]["f01"]["objects"][0]["target"] = "animal_cattle_dog"
    elif issue == "changed":
        (p / "dats2.xml").write_bytes(b"changed")
    elif issue == "missing":
        del sheet["frames"]["f01"]
    elif issue == "negative":
        for obj in row["objects"]:
            obj.update(target="exclude", reason="fixture")
    review = save(p / "review", sheet)
    if issue == "edited":
        (p / "review").write_bytes(b"{}")
    with pytest.raises(ValueError):
        prep.prepare(p, p / "index", pin, p / "out", p / "review", review)
    assert not (p / "out").exists()


def test_notebook_defaults() -> None:
    book = gate.ROOT / "notebooks/RoadVision_RADROAD_DATS_T4x2.ipynb"
    assert json.loads(book.read_bytes()) == render()
    cells = {c["id"]: "".join(c["source"]) for c in render()["cells"]}
    with pytest.raises(ValueError, match="PUBLIC_RELEASE_PENDING"):
        exec(cells["settings"], {})
    assert "REVIEWED_COCO" not in str(cells)
    assert "active_review(" in cells["data-code"] and "active_review(" in cells["launch"]
    assert "validate_road_release(" in cells["data-code"]
    assert "CUDA_VISIBLE_DEVICES" in cells["launch"]
    assert all(name in cells["data-policy"] for name in CLASSES)


def test_temporary_import_into_notebook(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise the actual importer and generated loader without any real grants."""
    import importlib.util
    import sys
    from io import BytesIO
    from types import SimpleNamespace

    import numpy as np

    out = candidate(tmp_path)
    grants = json.loads((out / "registry.UNAPPROVED.json").read_bytes())
    for grant in grants.values():
        grant.update(
            reviewer="test",
            policy_record="test",
            rights_record="test",
            package_url="https://example.invalid/synthetic",
            valid_until="2099-12-31",
            kaggle_processing_permitted=True,
        )
        for src in grant["sources"].values():
            src.update(dict.fromkeys(gate.FLAGS + ("relabeling_permitted",), True))
    registry = tmp_path / "test-review" / "review.json"
    registry.parent.mkdir()
    pin = save(registry, grants)
    policy = yaml.safe_load(gate.POLICY.read_bytes())
    policy["public_detection"]["registry_sha256"] = [pin]
    path = tmp_path / "policy.yaml"
    path.write_text(yaml.safe_dump(policy))
    monkeypatch.setattr(gate, "POLICY", path)
    monkeypatch.setattr(gate, "_current_policy", path.read_bytes)
    data = tmp_path / "test-import"
    acquire(registry, pin, data, out / "candidate.zip")
    cells = {c["id"]: "".join(c["source"]) for c in render()["cells"]}
    loader: Row = {}
    use_pil = importlib.util.find_spec("cv2") is None
    if use_pil:
        monkeypatch.setitem(sys.modules, "cv2", SimpleNamespace(setNumThreads=lambda _: None))
    exec(cells["data-code"].partition("\n")[2], loader)
    if use_pil:
        loader["read_rgb"] = lambda raw: np.asarray(Image.open(BytesIO(raw)).convert("RGB"))
    loader["Path"] = lambda p: tmp_path if p == "/kaggle/input" else Path(p)
    request = dict(mode="PUBLIC_COCO", registry=str(registry), registry_sha256=pin, data=str(data))
    audit = loader["prepare"](request, tmp_path / "cache")
    for split in SPLITS:
        assert audit["splits"][split]["objects"] == dict.fromkeys(CLASSES, 1) | {
            "animal_cattle_dog": 2
        }
    (data / "train" / "frame_0000001.png").write_bytes(b"changed")
    with pytest.raises(ValueError, match="image changed"):
        loader["prepare"](request, tmp_path / "cache")
    for grant in grants.values():
        grant["sources"][RAD]["source_sha256"] = "f" * 64
    new = save(registry, grants)
    policy["public_detection"]["registry_sha256"] = [new]
    path.write_text(yaml.safe_dump(policy))
    with pytest.raises(ValueError, match="source digest mismatch"):
        loader["prepare"](dict(request, registry_sha256=new), tmp_path / "cache")
    with pytest.raises(ValueError, match="not approved"):
        gate.active_review(encode(grants), pin)


@pytest.mark.parametrize("kind", ["image", "annotation"])
def test_changed_before_index(tmp_path: Path, kind: str) -> None:
    p = tmp_path
    pin = save(p / "rights", fixture(p))
    if kind == "image":
        Image.new("RGB", (100, 80), (47, 53, 87)).save(p / "dats1.png")
    else:
        (p / "dats1.xml").write_bytes(voc("dats1.png", "Dog"))
    with pytest.raises(ValueError, match=f"{kind} changed since inventory review"):
        prep.index(p, p / "rights", pin, p / "frames.csv", p / "index")
    assert not (p / "index").exists()


@pytest.mark.parametrize(
    "alias",
    [
        "RDD2022",
        "N-RDD2024",
        "21431547.zip",
        "ashmeera/rdd2022-yolo",
        "zhangjs7676/RDD2022",
        "N%252DRDD2024",
        "27c8pwsd6v.5",
    ],
)
def test_intake_blocks_upstream_and_mirrors(tmp_path: Path, alias: str) -> None:
    data = fixture(tmp_path)
    data["sources"][RAD]["label_lineage"] = f"derived from {alias}"
    pin = save(tmp_path / "rights", data)
    with pytest.raises(ValueError, match="IP-011"):
        prep.index(tmp_path, tmp_path / "rights", pin, tmp_path / "frames.csv", tmp_path / "index")
    with pytest.raises(ValueError, match="IP-011"):
        proposals(
            dict(image=dict(path="x.jpg"), format="voc_1based_inclusive"),
            voc("x.jpg", alias),
            [],
            100,
            80,
        )


def test_recording_groups_and_evidence_survive_export(tmp_path: Path) -> None:
    out = candidate(tmp_path)
    grants = json.loads((out / "registry.UNAPPROVED.json").read_bytes())
    with ZipFile(out / "candidate.zip") as z:
        raw = {s: z.read(f"{s}/annotations.json") for s in SPLITS}
    docs = {s: json.loads(b) for s, b in raw.items()}
    hashes = {s: digest(b) for s, b in raw.items()}
    for grant in grants.values():
        grant.update(reviewer="test", rights_record="test", policy_record="test")
        for src in grant["sources"].values():
            src["relabeling_permitted"] = True
    # Exercise the additional checks independently of Run 10E's registry gate.
    validate_road_release(grants, docs, hashes)
    src = grants[hashes["evaluation"]]["sources"][DATS]
    src["retention_record"] = "pending"
    with pytest.raises(ValueError, match="retention_record"):
        validate_road_release(grants, docs, hashes)
    src["retention_record"] = "test"
    docs["evaluation"]["images"][0]["recording_group"] = docs["train"]["images"][0][
        "recording_group"
    ]
    with pytest.raises(ValueError, match="recording leakage"):
        validate_road_release(grants, docs, hashes)


def test_launch_and_handoff_recheck_live_permission(tmp_path: Path) -> None:
    cells = {c["id"]: "".join(c["source"]) for c in render()["cells"]}
    cfg = dict(
        mode="PUBLIC_COCO",
        registry="test.json",
        data="data",
        registry_sha256="a" * 64,
        audit={"splits": {}},
        ref="b" * 40,
        output=str(tmp_path),
    )
    pin = save(tmp_path / "run.json", cfg)
    checks: list[list[str]] = []

    def check(cmd: list[str], cwd: Path) -> None:
        assert "active_review(" in cmd[2] and cmd[-2:] == [cfg["registry"], cfg["registry_sha256"]]
        if checks:
            raise ValueError("withdrawn")
        checks.append(cmd)

    context = {k.upper(): v for k, v in cfg.items()} | dict(
        CACHE=tmp_path,
        RUN_SHA256=pin,
        hashlib=hashlib,
        json=json,
        run=check,
        PYTHON="python",
        ROOT=tmp_path,
    )
    exec(cells["launch"].split("# GPU isolation")[0], context)
    assert len(checks) == 1
    with pytest.raises(ValueError, match="withdrawn"):
        exec(cells["pack"], context)
    context["DATA"] = "another mount"
    with pytest.raises(ValueError, match="Inputs changed"):
        exec(cells["pack"], context)
    (tmp_path / "run.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="configuration changed"):
        exec(cells["pack"], context)


def test_handoff_blocks_stale_or_partial_results(tmp_path: Path) -> None:
    pack = next("".join(c["source"]) for c in render()["cells"] if c["id"] == "pack")
    reports = {"yolox-s": {"run_sha256": "old"}}
    context = dict(
        verify_current_run=lambda: None,
        reports=reports,
        OUTPUT=tmp_path,
        AUDIT={},
        json=json,
        RUN_SHA256="new",
    )
    with pytest.raises(ValueError, match="Both completed"):
        exec(pack, context)
    reports["rtdetr-r18vd"] = {"run_sha256": "new"}
    save(tmp_path / "data_audit.json", {"changed": True})
    with pytest.raises(ValueError, match="Changed data audit"):
        exec(pack, context)
    save(tmp_path / "data_audit.json", {})
    (tmp_path / "yolox-s").mkdir()
    save(tmp_path / "yolox-s/metrics.json", reports["yolox-s"])
    with pytest.raises(ValueError, match="stale metrics"):
        exec(pack, context)
