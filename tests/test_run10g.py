"""Invented annotations and procedural data only. No remote services or checkpoint access."""

import ast
import hashlib
import json
from collections.abc import Callable
from pathlib import Path

import pytest

from datasets.commercial.public_detection import ROOT, Row
from datasets.commercial.road_annotations import EVIDENCE
from ml.training import glare
from ml.training.synthetic import CLASSES, digest, encode
from scripts import build_glare_notebook as notebook
from scripts import prepare_ipid as ipid
from scripts.prepare_road_datasets import AUTH_FLAGS

XML = b"""<annotations><version>1.1</version><meta><task>
<size>5</size><original_size><width>1920</width><height>1080</height></original_size>
<owner><username>redacted-test</username></owner></task></meta>
<track id="4" label="Person">
<box frame="0" xtl="40.5" ytl="10" xbr="90" ybr="120" keyframe="1" occluded="0" outside="0">
<attribute name="Action">Walking</attribute></box>
<box frame="1" outside="1"/>
<box frame="3" xtl="80" ytl="10" xbr="100" ybr="120" keyframe="0" occluded="1" outside="0">
<attribute name="action">Running</attribute></box>
</track>
<track id="5" label="pedestrian">
<box frame="0" xtl="140" ytl="70" xbr="330" ybr="340" keyframe="1" occluded="0" outside="0">
<attribute name="actions">Standing</attribute></box></track></annotations>"""


def fixture() -> Row:
    form = ipid.template()
    form.update(reviewer="fixture", rights_record="test", valid_until="2099-12-31")
    source = form["source"]
    for key in EVIDENCE:
        if key != "release":
            source[key] = "test"
    for layer in ("image", "annotation"):
        source[layer + "_license"] = "MIT"
        source[layer + "_license_url"] = "https://example.invalid/terms"
    source.update(dict.fromkeys(AUTH_FLAGS, True))
    source["source_sha256"] = digest(b"example")
    form["clips"][0].update(
        id="clip01",
        split="train",
        vehicle_id="car1",
        route_id="route1",
        capture_session_id="session1",
        recording_id="record1",
        frames=5,
        video_sha256=digest(b"no video"),
        xml=dict(path="fixture.xml", sha256=digest(XML)),
        track_groups={"4": "actor1", "5": "actor2"},
    )
    return form


def test_local_cvat_review(tmp_path: Path) -> None:
    path = tmp_path / "fixture.xml"
    path.write_bytes(XML)
    raw = encode(fixture())
    manifest = tmp_path / "form.json"
    manifest.write_bytes(raw)
    for name in ("a", "b"):
        ipid.convert(tmp_path, manifest, digest(raw), tmp_path / name)
    proposed = (tmp_path / "a/train.proposals.json").read_bytes()
    assert (tmp_path / "b/train.proposals.json").read_bytes() == proposed
    assert b"redacted-test" not in proposed and b"fixture.xml" not in proposed
    doc = json.loads(proposed)
    assert [i["frame_index"] for i in doc["images"]] == [0, 3]
    assert all(not i["all_six_checked"] for i in doc["images"])
    assert [a["image_id"] for a in doc["annotations"]] == [1, 1, 2]
    assert all(a["category_id"] == 3 for a in doc["annotations"])
    assert doc["annotations"][0]["bbox"] == [40.5, 10, 49.5, 110]
    assert doc["annotations"][2]["occluded"] and not doc["annotations"][2]["keyframe"]
    receipt = json.loads((tmp_path / "a/review.json").read_bytes())
    assert receipt["actions"] == dict(walking=1, standing=1, running=1)
    assert receipt["status"] == "PUBLIC_RELEASE_PENDING" and not receipt["training_allowed"]
    assert receipt["splits"]["train"]["sha256"] == digest(proposed)
    assert path.read_bytes() == XML and manifest.read_bytes() == raw
    with pytest.raises(ValueError, match="fresh output"):
        ipid.convert(tmp_path, manifest, digest(raw), tmp_path / "a")


@pytest.mark.parametrize(
    ("a", "b"),
    [
        (b"<annotations>", b"<!DOCTYPE annotations><annotations>"),
        (b"redacted-test", b"R&#68;D2022"),
        (b"1920", b"640"),
        (b"<width>1920</width>", b""),
        (b"<size>5</size>", b""),
        (b"<size>", b"<size>5</size><size>"),
        (b"<version>", b"<version>1.1</version><version>"),
        (b"<task>", b"<task><flipped>True</flipped>"),
        (b"<task>", b"<task><mode>annotation</mode>"),
        (b"<task>", b"<task><start_frame>1</start_frame>"),
        (b"<task>", b"<task><stop_frame>5</stop_frame>"),
        (b"<size>", b"<frame_filter>step=2</frame_filter><size>"),
        (b'xtl="140" ytl="70" xbr="330" ybr="340"', b'xtl="40.5" ytl="10" xbr="90" ybr="120"'),
        (b"1080", b"999"),
        (b"<size>5", b"<size>30"),
        (b'frame="3"', b'frame="0"'),
        (b'frame="3"', b'frame="5"'),
        (b'xtl="40.5"', b'xtl="nan"'),
        (b'xbr="90"', b'xbr="1921"'),
        (b'ybr="120"', b'ybr="10"'),
        (b'outside="1"', b'outside="2"'),
        (b'label="Person"', b'label="shadow"'),
        (b'id="5"', b'id="4"'),
        (b'id="5"', b'id="11"'),
        (b'<box frame="0"', b'<box rotation="2" frame="0"'),
        (b"<track ", b"<image "),
        (b">1.1<", b">2.0<"),
    ],
)
def test_unsupported_cvat(a: bytes, b: bytes) -> None:
    with pytest.raises(ValueError):
        ipid.tracks(XML.replace(a, b), fixture()["clips"][0])


def test_cvat_actor_cannot_be_counted_twice() -> None:
    clip = fixture()["clips"][0]
    video = XML.replace(b"<task>", b"<task><mode>interpolation</mode><flipped>False</flipped>")
    assert len(ipid.tracks(video, clip)) == 3
    clip["track_groups"]["5"] = "ACTOR1"
    with pytest.raises(ValueError, match="actor repeated"):
        ipid.tracks(video, clip)


@pytest.mark.parametrize("field", ["id", "recording_id", "route_id", "vehicle_id", "actor"])
def test_no_placeholder_groups(field: str) -> None:
    data = fixture()
    clip = data["clips"][0]
    if field == "actor":
        clip["track_groups"]["4"] = "unknown"
    else:
        clip[field] = "PENDING"
    with pytest.raises(ValueError, match="unresolved"):
        ipid._approved_inventory(data)


def test_excluded_intake_path(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="excluded|prohibited|restricted"):
        ipid.convert(tmp_path, tmp_path / "21431547.zip", "0" * 64, tmp_path / "out")


@pytest.mark.parametrize(
    "field",
    ["route_id", "vehicle_id", "capture_session_id", "recording_id", "actor", "video", "xml"],
)
def test_group_exclusion(field: str) -> None:
    data = fixture()
    first = data["clips"][0]
    second = first | dict(
        id="clip02",
        split="evaluation",
        route_id="r2",
        vehicle_id="v2",
        recording_id="rec2",
        capture_session_id="s2",
        video_sha256=digest(b"v2"),
        xml=dict(path="second.xml", sha256=digest(b"x2")),
        track_groups={"4": "actor3", "5": "actor4"},
    )
    data["clips"].append(second)
    assert len(ipid._approved_inventory(data)) == 2
    if field == "actor":
        second["track_groups"]["5"] = "ACTOR1"
    elif field == "video":
        second["video_sha256"] = first["video_sha256"]
    elif field == "xml":
        second["xml"]["sha256"] = first["xml"]["sha256"]
    else:
        second[field] = first[field].upper()
    with pytest.raises(ValueError, match="leakage|repeated"):
        ipid._approved_inventory(data)


@pytest.mark.parametrize(
    "name",
    [
        "RDD2022",
        "N-RDD2024",
        "21431547.zip",
        "27c8pwsd6v.5",
        "ashmeera/rdd2022-yolo",
        "zhangjs7676/RDD2022",
        "Pandar128",
        "clayrobotics/potholeai",
        "indian-road-obstacle-detection-dataset",
    ],
)
def test_ipid_rejects_derivatives_before_xml_access(tmp_path: Path, name: str) -> None:
    data = fixture()
    data["source"]["label_lineage"] = "derived from " + name
    raw = encode(data)
    (tmp_path / "intake").write_bytes(raw)
    with pytest.raises(ValueError, match="excluded|prohibited|restricted"):
        ipid.convert(tmp_path, tmp_path / "intake", digest(raw), tmp_path / "out")
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    "reason",
    ["credentials", "release", "terms", "review", "expiry", "pin", "payload", "path", "symlink"],
)
def test_no_implicit_permission(
    tmp_path: Path, reason: str, file_symlink: Callable[[Path, Path], None]
) -> None:
    data = fixture()
    source = data["source"]
    path = tmp_path / "fixture.xml"
    path.write_bytes(XML)
    if reason == "credentials":
        source["annotation_license_url"] = "https://user:pass@example.invalid"
    elif reason == "release":
        source["release"] = "main"
    elif reason == "terms":
        source["image_license"] = "unlicensed"
    elif reason == "review":
        source["redaction_verified"] = False
    elif reason == "expiry":
        data["valid_until"] = "2001-01-01"
    elif reason == "payload":
        path.write_bytes(XML + b" ")
    elif reason == "path":
        data["clips"][0]["xml"]["path"] = "../fixture.xml"
    elif reason == "symlink":
        path.rename(tmp_path / "other.xml")
        file_symlink(path, tmp_path / "other.xml")
    raw = encode(data)
    (tmp_path / "rights").write_bytes(raw)
    with pytest.raises(ValueError):
        ipid.convert(
            tmp_path,
            tmp_path / "rights",
            "0" * 64 if reason == "pin" else digest(raw),
            tmp_path / "out",
        )
    assert not (tmp_path / "out").exists()


def test_matched_control_and_glare(tmp_path: Path) -> None:
    cache = tmp_path / "a"
    audit = glare.prepare(cache, [5, 5, 5])
    assert audit == glare.prepare(tmp_path / "b", [5, 5, 5])
    assert audit["baseline_loaded"] is False and audit["public_images"] == 0
    a, b = [glare.select(cache, audit, arm) for arm in glare.ARMS]
    assert a["evaluation"] == b["evaluation"] and a["calibration"] == b["calibration"]
    assert len(a["train"]) == len(b["train"]) == 35
    control_info, glare_info = (audit["training"][m] for m in glare.ARMS)
    assert control_info["positives_sha256"] == glare_info["positives_sha256"]
    assert control_info["sha256"] != glare_info["sha256"]
    for selected, info in [(a, control_info), (b, glare_info)]:
        rows = [{k: v for k, v in r.items() if k != "path"} for r in selected["train"]]
        assert digest(encode(rows)) == info["sha256"]
        assert info["unique_frames"] == 35 and info["empty_frames"] == 5
    for control, treatment in zip(a["train"], b["train"], strict=True):
        if control["targets"]:
            assert control == treatment
        else:
            assert not treatment["targets"]
            assert control["condition"] == "clear" and treatment["condition"] == "glare"
            assert control["sha"] != treatment["sha"]
    for rows in a.values():
        assert {r["targets"][0][0] for r in rows if r["targets"]} == set(range(len(CLASSES)))
    assert len({r["sha"] for part in a.values() for r in part}) == 115
    assert len([r for r in a["evaluation"] if not r["targets"] and r["condition"] == "glare"]) == 5
    with pytest.raises(ValueError):
        glare.select(cache, audit, "public")
    with pytest.raises(ValueError, match="changed training selection"):
        glare.select(cache, audit | {"training": {"control": glare_info}}, "control")
    audit["splits"]["evaluation"]["sha256"] = digest(b"wrong test")
    with pytest.raises(ValueError, match="changed split"):
        glare.select(cache, audit, "glare")
    (cache / "index.json").write_bytes(b"{}")
    with pytest.raises(ValueError):
        glare.select(cache, audit, "control")


def test_frame_diagnostics() -> None:
    person = dict(condition="glare", targets=[[2, 0, 0, 1, 1]])
    negative = dict(condition="glare", targets=[])
    hit = [0.0, 0.0, 0.5, 1.0, 0.25, 2.0]
    missed = [0.0, 0.0, 0.49, 1.0, 0.90, 2.0]
    other = [0.0, 0.0, 1.0, 1.0, 0.95, 0.0]
    low = [0.0, 0.0, 1.0, 1.0, 0.2499, 2.0]
    d = glare.diagnostics(
        [person, person, person, negative, negative, negative],
        [[hit, hit], [missed], [other, low], [low], [hit, hit], [other]],
    )
    assert d["pedestrian_hits"] == 1 and d["pedestrian_frames"] == 3
    assert d["empty"]["glare"] == dict(frames=3, pedestrian_alerts=1, any_alerts=2)
    with pytest.raises(ValueError):
        glare.diagnostics([negative], [[[0, 0, 1, 1, float("nan"), 2]]])


def test_self_contained_notebook(tmp_path: Path) -> None:
    book = json.loads((ROOT / "notebooks/RoadVision_Glare_T4x2.ipynb").read_bytes())
    assert book == notebook.render()
    cells = {c["id"]: "".join(c["source"]) for c in book["cells"] if c["cell_type"] == "code"}
    for cell in cells.values():
        ast.parse(cell)
    assert (
        "CUDA_VISIBLE_DEVICES" in cells["launch"] and "cuda.device_count()!=2" in cells["install"]
    )
    assert not any(
        word in str(cells)
        for word in ("/kaggle/input", "PUBLIC_COCO", "torch.load", "load_state_dict", "hf_token")
    )
    ctx: Row = dict(SCRIPTS=tmp_path, hashlib=hashlib)
    for name in ("pins", "rv_data", "rv_glare", "rv_fit"):
        exec(cells[name], ctx)
    for file, sha in ctx["HELPERS"].items():
        assert digest((tmp_path / file).read_bytes()) == sha
        ast.parse((tmp_path / file).read_text(encoding="utf-8"))
    assert "select(Path(cfg_path).parent" in (tmp_path / "rv_fit.py").read_text()
    with pytest.raises(FileExistsError):
        exec(cells["rv_fit"], ctx)
    with pytest.raises(ValueError, match="pinned synthetic"):
        exec(cells["settings"].replace(glare.MODE, "PUBLIC_COCO", 1), {})


def test_reviewed_notebook_settings_and_arm_order(tmp_path: Path) -> None:
    cells = {c["id"]: "".join(c["source"]) for c in notebook.render()["cells"]}
    ctx: Row = dict(
        json=json,
        hashlib=hashlib,
        Path=Path,
        CACHE=tmp_path,
        models=glare.ARMS,
        SCRIPTS=tmp_path,
        HELPERS={},
        AUDIT={},
    )
    exec(cells["settings"].split("if OUTPUT.with_suffix")[0], ctx)
    ctx["OUTPUT"] = tmp_path
    exec(cells["prepare"].split("cfg = configuration()")[0], ctx)
    request = encode(dict(ctx["configuration"](), audit={}))
    ctx["RUN_SHA256"] = digest(request)
    (tmp_path / "run.json").write_bytes(request)
    (tmp_path / "data_audit.json").write_bytes(b"{}")
    exec(notebook.LAUNCH, ctx)
    ctx["models"] = tuple(reversed(glare.ARMS))
    with pytest.raises(ValueError, match="control followed by glare"):
        exec(cells["compare"], ctx)
    ctx["SEED"] += 1
    with pytest.raises(ValueError, match="configuration mismatch"):
        ctx["verify_run"]()
    ctx["SEED"] -= 1
    (tmp_path / "data_audit.json").write_bytes(b'{"changed":true}')
    with pytest.raises(ValueError, match="Changed data audit"):
        ctx["verify_run"]()


def test_holdout_replay_is_complete_and_model_free(tmp_path: Path) -> None:
    from PIL import Image

    from scripts.glare_holdout import export, score

    audit = glare.prepare(tmp_path / "run", [5, 5, 5])
    directory = tmp_path / "replay"
    export(audit, directory)
    labels = (directory / "labels.json").read_bytes()
    rows = json.loads(labels)
    model = digest(b"fixture")
    predictions: Row = dict(model_sha256=model, evaluation_sha256=digest(labels), frames={})
    for row in rows:
        with Image.open(directory / (row["sha"] + ".png")) as image:
            assert digest(image.tobytes()) == row["sha"]
        predictions["frames"][row["sha"]] = [[*b, 0.9, c] for c, *b in row["targets"]]
    result = score(audit, labels, predictions, model)
    assert result["scope"] == "PREDICTIONS_ONLY"
    assert result["diagnostics"]["pedestrian_hits"] == 5
    with pytest.raises(ValueError, match="model"):
        score(audit, labels, predictions, digest(b"another"))
    with pytest.raises(ValueError, match="labels"):
        score(audit, labels + b" ", predictions, model)
    predictions["frames"].pop(rows[0]["sha"])
    with pytest.raises(ValueError, match="each exact"):
        score(audit, labels, predictions, model)
    # Re-hashing a subset together with its predictions must not remove hard examples.
    shortened = encode(rows[1:])
    audit["splits"]["evaluation"].update(sha256=digest(shortened), unique_frames=len(rows) - 1)
    predictions["evaluation_sha256"] = digest(shortened)
    with pytest.raises(ValueError, match="test set mismatch"):
        score(audit, shortened, predictions, model)
