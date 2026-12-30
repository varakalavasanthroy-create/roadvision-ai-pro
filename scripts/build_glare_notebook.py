"""Build the private Run 10G notebook from the tested Run 10F runtime and original renderer."""

import argparse
import ast
import json
from pathlib import Path

from datasets.commercial.public_detection import ROOT, Row
from ml.training.glare import ARMS, MODE
from ml.training.synthetic import digest

BASE = ROOT / "notebooks/RoadVision_RADROAD_DATS_T4x2.ipynb"
REF = "ad6faea13f1812285ce3012a307c5b26161d28b6"
RENDERER = ROOT / "ml/training/glare.py"

INTRO = """# RoadVision · Glare on empty roads
**Synthetic experiment only • two YOLOX-S models from scratch • no public data**

Use a fresh **private** Kaggle notebook with **GPU T4 ×2** and **Internet ON**.
Leave datasets, weights and secrets detached. Run all cells in order. Both workers use the
same initialization seed, positives, image count, validation and held-out scenes.
GPU 0 sees empty roads under clear conditions. GPU 1 sees the same empty training roads
with bloom, streaks and reflections. Both see glare on positive frames.

The 109/120 checkpoint stays offline. The new test scenes are different, so the previous
109/120 and 3/8 are context only. No automatic checkpoint replacement or deployment.
"""

SETTINGS = f'''MODE = "{MODE}"
REF = "{REF}"
EPOCHS = 24
SIZE = 384
BATCH = 16
AMP = True
SEED = 42
TRIALS = 100
COUNTS = [180, 30, 120]  # examples per class in training, validation and held-out evaluation
OUTPUT = Path("/kaggle/working/roadvision_run10g")
if MODE != "{MODE}" or REF != "{REF}":
    raise ValueError("Only the pinned synthetic experiment is supported")
if OUTPUT.with_suffix(".zip").exists():
    raise FileExistsError("Preserve existing archives and start a fresh session")
'''

LOADER = """import cv2
import numpy as np
from pathlib import Path
from ml.training.synthetic import CLASSES, digest

cv2.setNumThreads(1)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def example(row, side, seed=None):
    path = Path(row["path"])
    require(path.name == row["sha"] + ".rgb" and path.resolve() == path and
            path.stat().st_nlink == 1, "Unexpected cache entry")
    raw = path.read_bytes()
    require(digest(raw) == row["sha"], "Changed synthetic pixels")
    image = np.frombuffer(raw, np.uint8).reshape(256, 256, 3)
    labels = np.asarray(row["targets"], dtype=np.float32).reshape(-1, 5)
    if seed is not None:
        rng = np.random.default_rng(seed)
        if rng.random() < .5:
            image = image[:, ::-1].copy()
            labels[:, [1, 3]] = 1 - labels[:, [3, 1]]
        image = np.clip(image.astype(np.float32) * rng.uniform(.85, 1.15), 0, 255).astype(np.uint8)
    return cv2.resize(image, (side, side)), labels
"""

PREPARE = '''def configuration():
    return dict(mode=MODE, ref=REF, output=str(OUTPUT), epochs=EPOCHS, size=SIZE,
                batch=BATCH, device="cuda", seed=SEED, trials=TRIALS, counts=COUNTS, amp=AMP,
                helpers=HELPERS)


cfg = configuration()
(TEMP / "request.json").write_text(json.dumps(cfg))
run([PYTHON, "-c", """
import json, sys
from pathlib import Path
from rv_glare import prepare, encode
tmp = Path(sys.argv[1])
cfg = json.loads((tmp/"request.json").read_bytes())
cache = tmp/"validated"
cfg["audit"] = prepare(cache, cfg["counts"])
(cache/"run.json").write_bytes(encode(cfg))
""", TEMP], ROOT)
request = (CACHE / "run.json").read_bytes()
RUN_SHA256 = hashlib.sha256(request).hexdigest()
AUDIT = json.loads(request)["audit"]
if AUDIT["training_images_per_arm"] < BATCH:
    raise ValueError("Reduce batch size")
OUTPUT.mkdir(exist_ok=False)
(OUTPUT / "data_audit.json").write_text(json.dumps(AUDIT, indent=2))
print(json.dumps(AUDIT, indent=2))
'''

LAUNCH = """def verify_run():
    if hashlib.sha256((CACHE / "run.json").read_bytes()).hexdigest() != RUN_SHA256:
        raise ValueError("Changed run configuration")
    reviewed = json.loads((CACHE / "run.json").read_bytes())
    if reviewed != dict(configuration(), audit=AUDIT):
        raise ValueError("Run configuration mismatch")
    if json.loads((OUTPUT / "data_audit.json").read_bytes()) != AUDIT:
        raise ValueError("Changed data audit")
    for filename, pin in reviewed["helpers"].items():
        if hashlib.sha256((SCRIPTS / filename).read_bytes()).hexdigest() != pin:
            raise ValueError("Helper changed after review")


verify_run()
"""

COMPARE = """verify_run()
if tuple(models) != ("control", "glare"):
    raise ValueError("Expected control followed by glare")
control, glare = (AUDIT["training"][m] for m in models)
if (control["positives_sha256"] != glare["positives_sha256"]
        or control["sha256"] == glare["sha256"]
        or (control["empty_condition"], glare["empty_condition"]) != ("clear", "glare")):
    raise ValueError("Training pair mismatch")
reports = {}
for name in models:
    folder = OUTPUT / name
    metrics = json.loads((folder / "metrics.json").read_bytes())
    expected_data = dict(AUDIT["splits"], train=AUDIT["training"][name])
    if (metrics["model"] != name or metrics["run_sha256"] != RUN_SHA256
            or metrics["scope"] != MODE or metrics["source_revision"] != REF
            or metrics["data"] != expected_data or metrics["epochs"] != EPOCHS
            or metrics["device"] != configuration()["device"]
            or metrics["history_sha256"] != hashlib.sha256((folder / "history.json").read_bytes()).hexdigest()
            or not isinstance(metrics["onnx"], dict) or metrics["initialization"] != "scratch"):
        raise ValueError("Incomplete or stale result")
    reports[name] = metrics
    test = metrics["test"]
    d = test["diagnostics"]
    print(name, "AP50", test["map50"], "AP50–95", test["map50_95"], "AP50 by class", test["ap50"])
    print("Matched people", d["pedestrian_hits"], "/", d["pedestrian_frames"], d["pedestrian"])
    print("Empty-frame alerts", d["empty"])
    print("Batch-one speed", metrics["speed"])
    print("ONNX maximum absolute error", metrics["onnx"]["max_abs_error"])
if len({r["initial_sha256"] for r in reports.values()}) != 1:
    raise ValueError("The two models did not start at the same weights")
a, b = [reports[k]["test"]["diagnostics"] for k in models]
delta = dict(
    empty_glare_pedestrian_alerts=b["empty"]["glare"]["pedestrian_alerts"] - a["empty"]["glare"]["pedestrian_alerts"],
    empty_glare_any_alerts=b["empty"]["glare"]["any_alerts"] - a["empty"]["glare"]["any_alerts"],
    pedestrian_hits=b["pedestrian_hits"] - a["pedestrian_hits"],
    glare_pedestrian_hits=b["pedestrian"]["glare"]["hits"] - a["pedestrian"]["glare"]["hits"],
)
print("Glare minus control", delta)
print("Synthetic results only. No promotion. Hailo unverified. PHYSICAL_GATE_OPEN.")
summary = dict(scope=MODE, run_sha256=RUN_SHA256, delta=delta, baseline_loaded=False,
               models=reports, release="EXPERIMENTAL_ONLY", public_data="PUBLIC_RELEASE_PENDING")
(OUTPUT / "comparison.json").write_text(json.dumps(summary, indent=2, allow_nan=False))
"""


def _section(text: str, start: str, stop: str, body: str = "") -> str:
    at = text.index(start)
    return text[:at] + body + text[text.index(stop, at) :]


def worker(base: str) -> str:
    """Reuse the Run 10F training, validation, static export and CPU parity implementation."""
    s = base.partition("\n")[2]
    s = s.replace(
        "from rv_data import",
        "from rv_glare import ARMS, MODE, diagnostics, select\nfrom rv_data import",
    )
    s = s.replace(
        "    return score(gt, det, side)",
        "    return dict(score(gt, det, side), diagnostics=diagnostics(rows, det))",
    )
    s = _section(s, "@torch.no_grad()\ndef refresh", "@torch.no_grad()\ndef benchmark")
    s = _section(s, "@torch.no_grad()\ndef original_fixture_test", "def train(")
    s = s.replace('name in ("yolox-s", "rtdetr-r18vd")', "name in ARMS")
    s = s.replace(
        '    yolo = name == "yolox-s"',
        """    require(cfg["mode"] == MODE and cfg["audit"]["public_images"] == 0, "synthetic only")
    yolo = True""",
    )
    s = s.replace('cfg["batch"][name]', 'cfg["batch"]')
    s = _section(
        s,
        "    data = Path(cfg_path)",
        "    train_rows, val, test",
        """    split = select(Path(cfg_path).parent, cfg["audit"], name)
""",
    )
    s = _section(s, "        if not yolo:\n            refresh", "        scores = evaluate")
    s = _section(s, "        reserved_run10b=", "        validation=history")
    s = s.replace(
        '        registry_sha256=cfg["audit"]["registry_sha256"],',
        '        architecture="YOLOX-S",',
    )
    s = s.replace(
        "    net = model_for(yolo, torch).to(device)",
        """    import hashlib
    net = model_for(yolo, torch)
    initial = hashlib.sha256()
    for tensor in net.state_dict().values():
        initial.update(tensor.detach().contiguous().numpy().tobytes())
    net = net.to(device)""",
    )
    s = s.replace(
        '        initialization="scratch",',
        '        initialization="scratch", initial_sha256=initial.hexdigest(),',
    )
    s = s.replace(
        '        data=cfg["audit"]["splits"],',
        """        data=dict(cfg["audit"]["splits"], train=cfg["audit"]["training"][name]),
        history_sha256=file_digest(dest / "history.json"),""",
    )
    s = s.replace(
        '        gpu=os.environ.get("CUDA_VISIBLE_DEVICES", ""),',
        """        device=device,
        gpu=torch.cuda.get_device_name(0) if device == "cuda" else None,
        gpu_index=os.environ.get("CUDA_VISIBLE_DEVICES") if device == "cuda" else None,""",
    )
    return s


def render() -> Row:
    book: Row = json.loads(BASE.read_bytes())
    cells = {cell["id"]: "".join(cell["source"]) for cell in book["cells"]}
    helpers = {
        "rv_data.py": LOADER,
        "rv_glare.py": RENDERER.read_text(encoding="utf8"),
        "rv_fit.py": worker(cells["worker-code"]),
    }
    for code in helpers.values():
        ast.parse(code)
    settings = _section(cells["settings"], "MODE = ", "if OUTPUT.exists()", SETTINGS)
    settings = settings.replace("import re\n", "").replace(
        "SCRIPTS = Path.cwd().resolve()", "SCRIPTS = TEMP"
    )
    install = (
        cells["install"]
        .replace('        "transformers==4.57.6",\n', "")
        .replace("import torch, torchvision, transformers", "import torch, torchvision")
        .replace("from transformers import RTDetrV2ForObjectDetection\n", "")
        .replace("Run 10E revision", "Run 10F revision")
    )
    install = _section(
        install,
        "model=next(p for p in pins()",
        '""",',
        "print('Verified YOLOX', source['revision'])\n",
    )
    install = install.replace(
        "pins,approved,clone,verify_blob,safe_directory,OUT", "pins,approved,clone"
    ).replace("import urllib.request\n", "")
    launch = LAUNCH + cells["launch"][cells["launch"].index("# GPU isolation") :]
    launch = launch.replace('["yolox-s", "rtdetr-r18vd"]', repr(ARMS))
    launch = launch.replace(
        'print("Started", name, "on visible GPU", card)',
        'print("Started", name, "on", configuration()["device"], "worker", card)',
    )
    pack = (
        cells["pack"]
        .replace("verify_current_run()", "verify_run()")
        .replace('{"yolox-s", "rtdetr-r18vd"}', f"set({ARMS!r})")
    )
    pack = pack.replace('OUTPUT / "training.png"', 'OUTPUT / "comparison.json"')
    pack = pack.replace(
        '        sha(d / "best.safetensors")',
        '        sha(d / "history.json") != m["history_sha256"]\n        or sha(d / "best.safetensors")',
    )
    pack = pack.replace(
        "for model, report in reports.items():",
        """if json.loads((OUTPUT / "comparison.json").read_bytes()) != summary:
    raise ValueError("Changed comparison")
for model, report in reports.items():""",
    )
    book["cells"] = []

    def add(key: str, body: str, code: bool = True) -> None:
        c: Row = dict(
            id=key,
            metadata={},
            source=body.splitlines(keepends=True),
            cell_type="code" if code else "markdown",
        )
        if code:
            ast.parse(body)
            c.update(execution_count=None, outputs=[])
        book["cells"].append(c)

    add("intro", INTRO, False)
    add("settings", settings)
    add(
        "runtime",
        "## 1 · Check both T4s and fetch pinned source\nKeep Kaggle’s CUDA stack. No pretrained weights or external imagery.",
        False,
    )
    add("install", install)
    add(
        "data-notes",
        "## 2 · Build and audit procedural scenes\nThe index includes both versions of each empty road. Each worker selects one version for training. Both evaluate the same held-out set.",
        False,
    )
    pins = {k: digest(v.encode()) for k, v in helpers.items()}
    add("pins", f"HELPERS = {pins!r}\n")
    for name, code in helpers.items():
        add(
            name[:-3],
            f"""code = r'''{code}'''
if hashlib.sha256(code.encode()).hexdigest() != HELPERS[{name!r}]:
    raise ValueError("Unverified helper")
with (SCRIPTS / {name!r}).open("xb") as out:
    out.write(code.encode())
""",
        )
    add("prepare", PREPARE)
    add(
        "training",
        "## 3 · Train in parallel\nThe validation AP50–95 selects each checkpoint. Training uses independent optimizers, the same seed and matched per-example flips and brightness.",
        False,
    )
    add("launch", launch)
    add(
        "results",
        "## 4 · Inspect the trade-off\nAt confidence ≥0.25, count pedestrian hits at IoU ≥0.50 and count false alerts once per empty frame. Negative alert deltas favor the glare arm. Check for missed people and other class regressions.",
        False,
    )
    add("compare", COMPARE)
    add(
        "artifacts",
        "## 5 · Download the private ZIP\nIncludes two experimental models, histories, comparison, audit and hashes. Keep the original checkpoint separate. Both exports accept static batch-one float32 NCHW RGB in [0, 1] and emit pixel center boxes, objectness and six class probabilities.",
        False,
    )
    add("pack", pack)
    return book


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    with parser.parse_args().destination.open("x", encoding="utf8") as out:
        json.dump(render(), out, indent=1, ensure_ascii=False)
        out.write("\n")
