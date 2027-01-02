# College CUDA R34VD v4 research run

The RTX A400 is running a two-class RDD2022-India research diagnostic. ThirdEye and approved local road-actor images and annotations are still missing, so the requested mixed-corpus candidate is blocked. The completed-epoch count and latest observed batch are recorded in the run snapshot. [CUDA progress and epoch metrics](metrics.json)

Epoch 1 completed training and validation and saved local `best.pt` and `last.pt` checkpoints. It measured mAP@50 of 0.0000466 and mAP@50:95 of 0.00000826 on the internal India validation split. D40 recall was 0% and D20 recall was 2.95% at confidence 0.25 and IoU 0.50. These early metrics do not satisfy any detector acceptance gate. The 522 stress false-positive comparator remains unmeasured on its paired evaluation set.

The downloadable tables contain aggregate dataset label counts by partition, sampled batch losses, and completed epoch metrics. The SHA-256 index records their digests and those of the local checkpoints and split record. Source images, annotations, archives, full logs, and checkpoints remain in the isolated lab storage. [Dataset counts](dataset_split_counts.csv) · [Batch telemetry](training_batches.csv) · [Epoch metrics](training_epochs.csv) · [SHA-256 index](results_index.sha256.json)

The resumed run has completed three epochs and started epoch 4. Epoch 3 measured mAP@50 of 0.0000822 and mAP@50:95 of 0.0000178 on the same internal validation split. The 40-epoch results, research export and candidate acceptance are still pending. [Checkpointed results](metrics.json)

| Check | Result |
|---|---|
| GPU and driver | NVIDIA RTX A400, 4,094 MiB, driver 596.71 |
| CUDA | PyTorch 2.11.0+cu128. FP16 and BF16 arithmetic and backward passed preflight |
| Real-data CUDA probe | BF16 at 640×640, batch 4, accumulation 8. Peak PyTorch allocation was about 1.21 GiB for the probe |
| India data | 7,706 images with XML. Training uses 6,362 images and internal validation uses 1,344 |
| India official test | 1,959 images without ground-truth XML in the local package. No official-test accuracy result |
| ThirdEye and approved actors | No usable local training images with annotations found. No ThirdEye holdout or VRU recall measured |
| Export and closed-loop replay | Candidate ONNX parity, Hailo-8L calibration, candidate replay and stress false positives remain open |

## Provenance and split

The owner grant applies to isolated research under `RESEARCH_SANDBOX_CANDIDATE`. The publisher deposit declares CC BY 4.0 for RDD2022. IP-011 retains the repository's existing RDD2022 and N-RDD2024 commercial quarantine. The source archive, research weights, extracted frames and logs live outside the Git checkout. No D4 approval registry or pinned baseline checkpoint was changed. [Owner grant](research_authorization.json) · [Data inventory and SHA-256 evidence](research_data_inventory.json) · [RDD2022 deposit](https://doi.org/10.6084/m9.figshare.21431547.v1)

The diagnostic maps `D40` to pothole and `D20` to alligator crack. Validation is selected deterministically by blocks of consecutive annotation IDs. The train and validation image SHA-256 sets have zero exact overlap. The local release has no clip identifiers for measuring scene-level overlap. The publisher model revision and checkpoint digest are pinned in the diagnostic config. [Diagnostic recipe](research_diagnostic.yaml) · [R34VD model card](https://huggingface.co/PekingU/rtdetr_v2_r34vd/blob/5d60d8fb5eb2a3ee5575bf200ecbce4e2cfa420c/README.md)

The run uses native varifocal classification, box regression, gradient checkpointing, EMA, cosine decay and clipping at 0.1. Synthetic stress uses depth-proxy fog attenuation, directional rain, shot and read noise, bloom, motion blur and reflections. These approximations have no measured rain-rate, lux or lens calibration. The local corpus provides no paired real adverse-weather evaluation or VRU labels. Planned sources and rights checks are archived in the provenance audit. [Dataset provenance audit](../../DATASET_PROVENANCE_AUDIT.md)

The first training attempt ran real batches inside the ignored research folder. A strict workspace scan flagged raw files there. The entire sandbox was moved outside the repository, the attempt log was preserved, and training restarted from the pinned checkpoint because that attempt had no complete epoch. Current plain `mypy` and the unchanged IP-011 scan pass after relocation. [Verification evidence](verification_post50.json)

## Export and evaluation

The research model's two logits differ from the six-class deployment graph. The local export requires 40 recorded epochs and checks the research graph for static FP32 input, opset 17, no external Q/DQ and six raw-tensor cases at a strict maximum absolute error below `1e-4`. No trained detector parity, stratified calibration pack, candidate latency, candidate INT8 shift or candidate replay has been measured. [ONNX status](onnx_parity.json) · [Calibration status](calibration_manifest.json)

## Post-rebase verification

| Check | Result |
|---|---|
| Branch base | `69dabb8`, including PR #50's Windows symlink handling |
| Pytest | 1,331 passed, 4 failed, 7 skipped, 0 errors |
| CTest | 4/4 passed |
| Ruff and mypy | Passed |
| IP-011 strict firewall | 0 findings |
| Standalone software virtual suite | 5/5 gates passed. Loaded timer-to-sink maximum 1.3455 ms |

The four pytest failures are the inherited Fluent, MAPDL, HFSS and Fusion release gates on this branch. The first virtual-suite run lacked PyTorch for the shielded RL check. The completed retry used the installed CUDA environment. Its six RL parity cases belong to the software-in-the-loop policy. Research-candidate acceptance and all physical gates remain `PHYSICAL_GATE_OPEN`. [Detailed verification](verification_post50.json)

Sign out of GitHub on the shared college desktop.
