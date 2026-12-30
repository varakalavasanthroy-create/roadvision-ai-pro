"""Generate the RADROAD/DATS notebook from the audited Run 10E workers."""

import argparse
import ast
import json
from pathlib import Path

from datasets.commercial.public_detection import ROOT, Row
from datasets.commercial.road_annotations import ORIGINS
from ml.training.synthetic import CLASSES

BASE = ROOT / "notebooks/RoadVision_Run10E.ipynb"
SYNTHETIC_REVISION = "1344d762dc19e08fc399af9d4dfc282ccb6475cb"

INTRO = """# RoadVision · RADROAD v3 + DATS_2022 v2
**Private training only.** Select GPU T4 ×2 and Internet ON. No tokens or public uploads.
GPU 0 trains YOLOX-S and GPU 1 trains RT-DETRv2 R18 from scratch on the same six categories.
This notebook never downloads a dataset. Real training requires the independent D4 registry.
Keep the session and outputs private. Hailo calibration and production release remain separate."""

GUIDE = """## 1 · Attach only approved inputs

1. Complete the custodian conversion, independent release review, policy pin and verified local import.
2. Attach the staged train, calibration and evaluation folders as one private input. Attach the
   approved registry as a second private input. Never mount the raw folders, worksheet or receipt.
3. Fill the four settings below with the two paths and the independent reviewer's registry digest
   and full Git commit containing that pin. The committed and live policies must both allow it.
4. Run through section 3 and inspect the object counts before starting the two workers in section 4.

For a separate rehearsal, choose SYNTHETIC and leave the four release settings empty.
That mode uses generated fixtures and still requires two T4 GPUs.
"""

SETUP = """MODE = "PUBLIC_COCO"
DATA = ""  # e.g. /kaggle/input/roadvision-approved/data
REGISTRY = ""  # e.g. /kaggle/input/roadvision-review/approvals.json
REGISTRY_SHA256 = ""  # trusted lower-case SHA-256 from the reviewer
REVIEWED_COMMIT = ""  # full approved 40-character Git SHA, never a floating branch

EPOCHS = 40
SIZE = 384
BATCH = {"yolox-s": 16, "rtdetr-r18vd": 4}
AMP = True
SEED = 42
TRIALS = 100
COUNTS = [1152, 144, 144]
OUTPUT = Path("/kaggle/working/roadvision_radroad_dats")
if MODE == "PUBLIC_COCO":
    if not (DATA and REGISTRY and re.fullmatch("[0-9a-f]{64}", REGISTRY_SHA256)
            and re.fullmatch("[0-9a-f]{40}", REVIEWED_COMMIT)):
        raise ValueError("PUBLIC_RELEASE_PENDING. Supply both approved mounts and independent pins.")
    for mount in (DATA, REGISTRY):
        path = Path(mount)
        if not path.is_relative_to("/kaggle/input") or path.resolve() != path:
            raise ValueError("Expected an absolute private Kaggle input path")
    if not Path(DATA).is_dir() or not Path(REGISTRY).is_file():
        raise ValueError("Check the two private input paths")
    if hashlib.sha256(Path(REGISTRY).read_bytes()).hexdigest() != REGISTRY_SHA256:
        raise ValueError("Registry digest mismatch")
    REF = REVIEWED_COMMIT
elif MODE == "SYNTHETIC" and not any((DATA, REGISTRY, REGISTRY_SHA256, REVIEWED_COMMIT)):
    REF = "__REVISION__"
    EPOCHS, SIZE, COUNTS = 1, 192, [24, 6, 6]
else:
    raise ValueError("Use PUBLIC_COCO or explicitly select SYNTHETIC without real inputs")
"""

PAIR = """
    require(cfg["mode"] == "PUBLIC_COCO", "wrong release mode")
    grants = active_review(raw, cfg["registry_sha256"])
    files = {s: regular(root / s / "annotations.json") for s in SPLITS}
    reviewed = bind_annotations(grants, files)
    source_hashes = {s: digest(content) for s, content in files.items()}
    origins = __ORIGINS__
    require(tuple(CLASSES) == __CLASSES__, "unexpected detector taxonomy")
    used = set()
    for split, doc in reviewed.items():
        sources = grants[source_hashes[split]]["sources"]
        expected = []
        for sid, src in sorted(sources.items()):
            require(sid in origins and src["release"] == sid and src["source_url"] == origins[sid],
                    "wrong source release")
            require(src.get("relabeling_permitted") is True, "missing relabeling permission")
            expected.append(dict(source_id=sid, source_sha256=src["source_sha256"]))
            used.add(sid)
        require(doc["info"]["origins"] == expected, "source digest mismatch")
    require(used == set(origins), "both approved sources required")
"""


def render() -> Row:
    book: Row = json.loads(BASE.read_bytes())
    cells = {c["id"]: c for c in book["cells"]}

    def src(name: str) -> str:
        return "".join(cells[name]["source"])

    def put(name: str, text: str) -> None:
        cells[name]["source"] = text.splitlines(keepends=True)

    def section(name: str, start: str, stop: str, body: str) -> None:
        text = src(name)
        a = text.index(start)
        b = text.index(stop, a)
        put(name, text[:a] + body + text[b:])

    put("welcome", INTRO)
    put("data-policy", GUIDE + "\nCategories in model order — " + ", ".join(CLASSES) + ".")
    section(
        "settings",
        "MODE = ",
        "if OUTPUT.exists()",
        SETUP.replace("__REVISION__", SYNTHETIC_REVISION),
    )
    put("settings", src("settings").replace("import os\n", "import os\nimport re\n"))
    install = src("install").replace('"PyYAML>=6",', '"PyYAML>=6",\n        "Pillow>=11.3",')
    put("install", install)
    body = PAIR.replace("__ORIGINS__", repr(ORIGINS)).replace("__CLASSES__", repr(CLASSES))
    section("data-code", '    if cfg["mode"] == "PUBLIC_COCO":', "    result = {}", body)
    section(
        "data-code",
        "from datasets.commercial.provenance",
        "from scripts.acquire_public_detection",
        "from datasets.pipelines.split_validator import validate_splits\n"
        "from datasets.commercial.public_detection import active_review, bind_annotations\n",
    )
    put(
        "data-code",
        src("data-code").replace(
            'elif cfg["mode"] in ("REVIEWED_COCO", "PUBLIC_COCO"):',
            'elif cfg["mode"] == "PUBLIC_COCO":',
        ),
    )
    section(
        "launch",
        "from datasets.commercial.public_detection import active_review",
        '""", CACHE',
        """from datasets.commercial.public_detection import active_review
cfg = json.loads(Path(sys.argv[1]).read_bytes())
if cfg["mode"] != "PUBLIC_COCO":
    raise ValueError("Expected approved public release")
active_review(Path(cfg["registry"]).read_bytes(), cfg["registry_sha256"])
""",
    )
    put(
        "compare",
        src("compare").replace(
            "    reports[name] = m",
            """    if m["registry_sha256"] != REGISTRY_SHA256 or m["scope"] != MODE:
        raise ValueError("Wrong release or mode in result")
    reports[name] = m""",
        ),
    )
    for cell in cells.values():
        if cell["cell_type"] == "code":
            cell.update(outputs=[], execution_count=None)
            text = "".join(cell["source"])
            ast.parse(text.partition("\n")[2] if text.startswith("%%writefile") else text)
    return book


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    with parser.parse_args().destination.open("x", encoding="utf-8") as out:
        json.dump(render(), out, indent=1, ensure_ascii=False)
        out.write("\n")
