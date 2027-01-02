# R34 to Hailo-8L handoff

Keep all input paths outside Git. Run from the repository root. Inspect availability without opening a dataset or creating an output directory.

```sh
python -m ml.hailo.compile_hef_harness
```

A missing client or distribution reports `BLOCKED_SDK_UNAVAILABLE`. The minimum release is DFC 3.34.0. The approved Model Zoo revision remains 2.20.0. The pack format targets the 3.34.0 baseline. A later installed compiler also needs its **exact** `dfc_version` in the independently pinned HEF approval.

## Prepare and inspect

Use the existing [packager](../../scripts/hardware/export_hailo_calib_set.py) with its reviewed fleet inputs, `--fleet` and `--calibration-review /private/review.json`. A records digest cannot grant access. The review is a JSON object keyed by each original lowercase SHA-256, with exactly these fields per real input.

```json
{"split":"calibration","edge_redacted":true,"strata":["day","rain","D40"]}
```

Join only independently verified entries. Supply at least 1,024 distinct real frames covering day, night_glare, rain, fog and D40. The extra synthetic glare and fog samples never count toward that floor. Resolve missing review or changed bytes at source. The pack contains manifest.json and a flat png folder of RGB 640×640 frames. Never infer review flags from filenames.

```sh
python -m ml.hailo.compile_hef_harness --model "$GRAPH" --pack "$PACK"
```

This checks a self-contained FP32 graph including nested operators, the ordered R34 heads, graph binding, calibration file digests, decoded pixel uniqueness and coverage. Review the emitted config and records digest before pinning. The preflight validates pack integrity only. Compilation also rechecks each real image against the original reviewed fleet split and the actual letterbox transform.

## Compile and measure on a provisioned host

Supply a fresh output directory and the actual two device stream names in logits, boxes order. The host needs the reviewed SDK and recipe, a connected Hailo-8L and the independent D4 grants, including the exact export and calibration records hashes.

```sh
python -m ml.hailo.compile_hef_harness --compile --model "$GRAPH" --pack "$PACK" \
  --zoo "$ZOO" --recipe "$RECIPE" --registry "$REGISTRY" --pin "$PIN" \
  --approval "$APPROVAL" --data "$FLEET" --export-report "$REPORT" \
  --heads "$LOGITS_STREAM" "$BOXES_STREAM" --out "$NEW_OUT"
```

Require a 6/6 raw-tensor accelerator export report. Keep the 0.25 FP32 and 0.25 INT8 holdout comparison and additionally run INT8 at 0.20 (−0.05). Both screens require all six classes, no lost hits by class, no additional false detections, mean under 30 ms and ≥25 FPS on device. Inspect verification.json. Only a passing comparison writes deployment.json bound to the HEF hash. Treat all files from an interrupted or failed job as quarantined. Even a successful device comparison leaves `PHYSICAL_GATE_OPEN`.
