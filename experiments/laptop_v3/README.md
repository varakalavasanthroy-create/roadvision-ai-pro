# RoadVision laptop v3 experiments

These are local research runs. The sender runs independently of inference and drops stale frames. A successful packet write only demonstrates transport. Check the fresh-frame and illuminated-frame counts before drawing any conclusion about hazard display. See the [scoreboard](../../docs/reports/laptop_v3/FINAL_10_STAGE_VIRTUAL_SIGN_OFF.md).

## Checks from a clean checkout

Use Python 3.11+ and the repository's development and continuous test dependencies. Build the C firmware tests as in CI. Run from the repository root.

```powershell
python -m pytest -q tests/test_world_v3.py tests/test_process_loop_v3.py tests/test_rl_fusion_env.py
python -m experiments.laptop_v3.check_zephyr
python -m sim.rl_train
```

The nine control vectors exercise expiry at 150 ms plus one microsecond, late arrival, recovery, withdrawal, a second bearer and CRC corruption. Without arguments the command checks only the host C bridge. To compare with Zephyr, append a Zephyr 4.5.1 native_sim executable built with `-DRV_NATIVE_LINK=ON`, or a WSL command that runs it. For example, with the laptop build in place, run

```powershell
python -m experiments.laptop_v3.check_zephyr wsl.exe -d RoadVisionLab -u roadvision --exec ./build/full_virtual_prehardware_v3/native_link.elf
```

The policy trainer additionally needs CPU PyTorch, ONNX and ONNX Runtime. It generates the small policy and benchmark in the ignored `build/full_virtual_prehardware_v3/rl/` folder. Preserve any existing outputs before reproducing a run. The safety shield checks the local policy hash and acceptance record. The policy runs in shadow during the image replay. The IP-009 binary restriction applies even to small exports.

`run_safety` defaults to a 40 Hz source with distinct exposure indices, 400 offers for 250 heartbeats. The archived replay passes `camera_hz=25` explicitly for its 250 original frames. A 25 Hz source can leave gaps in the three-frame confirmation window. Never repeat a detection, lower the confirmation count or claim a successful alert from a packet receipt alone.

The laptop physics scenarios live in `sim.virtual_world.laptop`. The day-one deployment simulator and PR #43 training path remain independent.

## Historical inputs and current boundaries

The files in [the v3 evidence directory](../../docs/reports/laptop_v3/) describe the original laptop experiment. Stages 5 and 10 remain on hold. The “revised” results belong to the excluded pedestrian filter. No code in this port should reproduce that filter or replace the PR #52 parity graphs.

- The seven archives are quarantined. The inventory contains metadata only. No permission to download, extract, transfer, train or sign off follows from a recorded digest.
- The pinned 420-real/180-synthetic feature cache has no D4 grant. Both the PowerShell launcher and direct Python invocation reject training before loading private data, CUDA or ML libraries. The recipe is retained for audit. Use [the A400 preflight](../../ml/training/R34_PREFLIGHT.md) with separately approved data and weights for any new training.
- The offline cache verifier evaluates only the original v3 scores. The Intel timing harness compares allocation with reuse of a private scratch tensor using the same decoder. Its FP16 timing is separate from CPU FP32 parity. The replay harness reports service, scheduled delivery including modeled BLE, stale frames and illuminated output separately. These local research tools depend on private, separately authorized inputs and are excluded from CI. Do not stage private data, predictions, weights or cache files in the repository.
- For the real-time test on synthetic inputs run `python scripts/ci/run_virtual_5gate_suite.py`. Its loaded timer includes scheduler delays. The historical laptop service figures alone do not demonstrate compliance with that deadline.

Every passing virtual check remains **VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)**.
