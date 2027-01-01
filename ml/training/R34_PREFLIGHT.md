# R34 offline verification and RTX A400 preflight

## Reproduce the six-frame comparison

Run from the repository root with the training dependencies and a local copy of
the four hash-pinned R34 files listed in `ml/training/r34.py`. Use a new output
directory. This command requires no network or training data.
Use ONNX Runtime 1.23.2 for training export and CPU inference, matching the
R34 notebook and the project's edge and continuous verification environments.
The 1.32.0 CPU kernels showed raw drift on the same graph despite disabled
graph optimizations. Requalify any runtime upgrade on the pinned frames.

```sh
python -m pod.bench.r34_replay --weights /path/to/pinned-r34 --out build/r34-check
```

Inspect `reference/export.json`, `candidate/export.json` and `comparison.json`.
The first two compare each graph to its PyTorch model. The candidate must
also match the independent CPU oracle. The third compares both serialized
graphs directly. Each frame has 300 queries, six logits and four normalized box
coordinates. The matcher applies one assignment to both heads. The raw limit
for each value is `abs(expected - actual) <= 1e-4 + 1e-4 * abs(actual)`.
Maximum absolute error alone cannot establish a pass. A changed confidence
decision at either 0.20 or 0.25 fails even if raw errors are small.

The CPU oracle uses internal FP64 accumulation. Only the compensated FP32
graph is a compiler candidate. Keep ORT graph rewrites disabled when replaying
it. The extra FP32 dot products trade compute for precision. Any compiler that
reassociates the compensation steps needs a fresh numerical and timing check.
These synthetic cases exercise numerical equivalence. They cannot establish
road accuracy, device throughput or the accuracy of the confidence offset.
Hailo DFC and HEF validation remain `BLOCKED_SDK_UNAVAILABLE` and device tests
remain `PHYSICAL_GATE_OPEN`.

## Probe a reviewed local run

The A400 preset uses the existing fleet, replay and exact checkpoint checks.
All three independently pinned approval records also need
`local_cuda_training: true` and `pretraining.local_cuda: true`. Kaggle permission
alone cannot authorize copying a fleet release onto a college desktop.
Use absolute, unlinked paths. The registry must be separate from the fleet
root. Do not edit the registry to pass preflight.

```powershell
.\scripts\run_training_cuda.ps1 --profile rtx_a400_4gb --dry-run `
  -Release $FleetRoot -Registry $ReviewedRegistry -Pin $RegistrySha256 `
  -Weights $PinnedR34 -Out $FreshOutput -Epochs 12
```

The Python entry point is `python -m ml.training.a400 --profile rtx_a400_4gb
--dry-run` with `--data`, `--registry`, `--pin`, `--weights` and `--out`.
Both launchers require D4 review before accessing CUDA. Missing grants stop
the run. On an authorized host the probe uses the densest 32 training rows
from the mixed epoch, eight batches of four, one disposable AdamW step and
one validation batch. It writes the synthetic replay and a memory report
in `training.json` and discards the model. Check actual AMP, peak reserved
memory and the allocator budget. Leave checkpointing enabled unless testing
`-NoGradientCheckpointing` in a separate probe.

A passing probe covers that workload and available memory only. After review,
use a fresh output directory and omit `--dry-run` for training. Training keeps
the 70/30 epoch mix, checks the 105/120 retention floor and exports only after
the review checks pass. No automatic batch reduction or synthetic fallback
is available in this profile.
