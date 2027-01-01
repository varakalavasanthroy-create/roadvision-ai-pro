# College CUDA R34VD v4 preflight

**Training and Hailo export are blocked.** The college RTX A400 passed the CUDA and mixed precision checks. The checked-in D4 policy at `e784559` has zero fleet registry pins and zero public detector registry pins. No approved local train, evaluation or calibration split or checkpoint grant was available for this candidate.

| Check | Result |
|---|---|
| GPU and driver | NVIDIA RTX A400, 4,094 MiB, driver 596.71 |
| PyTorch | 2.11.0+cu128, CUDA runtime 12.8, compute capability 8.6 |
| CUDA AMP | FP16 and BF16 matrix multiplication and backpropagation completed with finite results |
| Candidate training | 0/40 epochs. No weights loaded or written |
| Held-out evaluation | No eligible splits. Stress FP and VRU recall are unavailable |
| Hailo-8L candidate | No trained FP32 graph, model parity measurements, calibration images or confidence sweep |

The proposed PekingU checkpoint declares Apache-2.0. The existing repo pin identifies its exact revision and expected SHA-256. D4 also requires the separate checkpoint and upstream-data review before transfer training. [Pinned model card](https://huggingface.co/PekingU/rtdetr_v2_r34vd/blob/5d60d8fb5eb2a3ee5575bf200ecbce4e2cfa420c/README.md)

IP-011 keeps RDD2022 and N-RDD2024 quarantined. No requested restricted images or derivatives entered this workflow. ThirdEye stays evaluation only under a separate review, and IndiaScene365 v2 stays quarantined. ACDC, GLARE and RoadscapesQA were not ingested because no approved evaluation package was available. An Apache-2.0 model card cannot grant rights to those evaluation images.

The existing deployment graph uses six logits for vehicle, 2W/3W, pedestrian, animal, pothole and speed breaker. Separate two-wheeler, auto-rickshaw, car, truck/bus and alligator-crack logits would require an explicit ontology and accelerator contract change. The branch preserves the current class mapping. [CUDA and intake preflight](preflight.json) · [Requested recipe targets](recipe.yaml)

The export checker requires an opset 17 graph with static FP32 640×640 input, two six-class detector heads and no Q/DQ operations. It checks six distinct inputs in native query order against ONNX Runtime CPU using strict maximum absolute error below 1e-4. The regression test verifies output order, absolute error and rejection of nonfinite output. This is a checker test. Candidate parity is pending an approved checkpoint and trained export.

| Verification | Result |
|---|---|
| Full pytest | 1,304 passed, 6 failed, 5 skipped, 0 errors |
| CTest | 4/4 passed |
| Virtual gates | 5/5 passed. Standalone scoreboard failed the loaded link timing check at 48.8643 ms versus <10 ms |
| Shielded RL | Software-in-the-loop check passed. Its six parity comparisons concern the RL policy |
| Ruff and mypy | Passed |
| IP-011 firewall | 0 findings |

The six pytest failures are four release gates inherited from main (Fluent, MAPDL, HFSS and Fusion authentication) and two upstream Windows symlink fixtures blocked by WinError 1314. The skips are four Linux-specific tests and a C11 compiler discovery test. This branch is independent of the SpaceClaim validator work in PR #47. All candidate and physical acceptance remains open. [Verification evidence](verification.json)

Sign out of GitHub on the shared college desktop when the review is complete.
