# RoadVision laptop v3 experiments

These are local research runs. The sender runs independently of inference and drops stale frames. A successful packet write only demonstrates transport. Check the fresh-frame and illuminated-frame counts before drawing any conclusion about hazard display. See the [scoreboard](../../docs/reports/laptop_v3/FINAL_10_STAGE_VIRTUAL_SIGN_OFF.md).

## Checks from a clean checkout

Use Python 3.11+ and the repository's development and continuous test dependencies. Build the C firmware tests as in CI. Run from the repository root.

```powershell
python -m pytest -q tests/test_world_v3.py tests/test_process_loop_v3.py tests/test_r34_replay_filter.py tests/test_rl_fusion_env.py
python -m experiments.laptop_v3.check_zephyr
python -m sim.rl_train
```

The nine control vectors exercise expiry at 150 ms plus one microsecond, late arrival, recovery, withdrawal, a second bearer and CRC corruption. Without arguments the command checks only the host C bridge. To compare with Zephyr, append a Zephyr 4.5.1 native_sim executable built with `-DRV_NATIVE_LINK=ON`, or a WSL command that runs it. For example, with the laptop build in place, run

```powershell
python -m experiments.laptop_v3.check_zephyr wsl.exe -d RoadVisionLab -u roadvision --exec ./build/full_virtual_prehardware_v3/native_link.elf
```

The policy trainer additionally needs CPU PyTorch, ONNX and ONNX Runtime. It generates the small policy and benchmark in the ignored `build/full_virtual_prehardware_v3/rl/` folder. Preserve any existing outputs before reproducing a run. The safety shield checks the local policy hash and acceptance record. The policy runs in shadow during the image replay. The IP-009 binary restriction applies even to small exports.

The laptop physics scenarios live in `sim.virtual_world.laptop`. The day-one deployment simulator and PR #43 training path remain independent.

## Checks requiring private inputs

The following commands are local only. They require the original operator's data and model caches. This repository contains no data release, data download task or upload authorization. Keep real images, cached arrays, predictions, training features, manifests and checkpoints under ignored build folders. Use a separate Python environment with NumPy, OpenCV, pycocotools, OpenVINO and ONNX Runtime. The GPU timing experiment used an Intel GPU.

```powershell
python -m experiments.laptop_v3.verify_cache
python -m experiments.laptop_v3.latency
python -m experiments.laptop_v3.replay
```

All paths below are relative to `build/full_virtual_prehardware_v3/`.

* `verify_cache` reads `fit.json`, `held_targets.json` and `v3/0.npz` through `v3/223.npz`. The 64 real and 160 synthetic annotation lists use class ID and normalized corner coordinates. Each FP32 cache carries the graph digest, logits and boxes. It writes `verified_cache.json`. The separate ThirdEye result requires its own private evaluation set.
* `latency` alternates the reference and revised path on 64 predecoded images from `replay_manifest.json` with the same `r34_mixed_v3.onnx`. It writes `paired_latency.json`. Image I/O and model startup are excluded. Timing and AP use separate precision settings.
* `replay` checks `replay_sources.json` and the model digest, then offers 200 validation images from `../rnd_all_zips_prehardware/unified_6class/images/val/` and 50 frames from the read-only sibling dataset folder's `datamumbai.zip`. Glare is simulated on 25 of those 50. The radar inputs are independent simulations. `revision_replay.json` records offers, inferences, fusion freshness, service time and deadline-relative latency separately. Repeat measurements may vary with host load.

## Optional local CUDA adapter fit

```powershell
./experiments/laptop_v3/run_mixed_cuda.ps1 -Python python -Epochs 40
```

This command needs PyTorch with CUDA, torchvision, SciPy, NumPy and ONNX. It checks a pinned private `mix.json` and the parent digest in `../rnd_5agent_prehardware/trained34.onnx`. It expects `head.npz` and one `features/<key>.npz` per row with hidden states, logits, boxes and truth. It trains the adapter with 420 local and 180 synthetic training records, leaving the decoder and backbone frozen. Outputs go to a new `cuda40_retrain/` subdirectory. It refuses to overwrite an existing run. Nothing here promotes a candidate to the commercial registry.
