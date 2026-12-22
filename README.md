# RoadVision AI Pro

Architecture C puts perception in a removable exterior pod and keeps the driver
interface in lightweight glasses. This repository is a software-in-the-loop
prototype. Live road alerts require the physical and operational gate evidence
in [the validation plan](docs/VALIDATION_5GATES.md).

| Assembly | Architecture |
| --- | --- |
| Glasses | ≤44 g monochrome-green MicroLED waveguide, ≤0.65 W active, VLT ≥85%, dual TMP112, VEML7700, ICM-42688-P |
| Pod | ≤340 g, tool-free dual retention, 12 V/24 V vehicle supply, TI AWR2944 77–81 GHz, 140 dB HDR imager, NXP i.MX 8M Plus + Hailo-8L 13 TOPS, ICM-42688-P, u-blox MAX-M10S |
| Safety link | [ICD-07](docs/icd/ICD-07_pod_to_glasses_transport.md) v2 authenticated 64-byte snapshots, non-DFS 5 GHz, BLE or USB-C, 25 Hz heartbeat plus immediate changes, HUD blank on stale or invalid system state |

Wearable stereo uncertainty grows quadratically with distance. A ground-plane
pothole needs enough vertical image pixels and stops being a viable visual
highway warning well inside wet stopping distance. Fog severely limits optics
and also causes radar-specific losses. A degraded alert describes an observed
hazard and the availability of perception. Detailed limits and model
discrepancies are in [the SRS](docs/SRS_ARCHITECTURE_C.md).

## Quickstart and verification

Python 3.11 or later, CMake 3.20 or later and a C11 compiler are required.
The Windows virtual environment executable is `.venv/Scripts/python.exe`.
For a multi-config generator supply `--config Release` to build and `-C Release`
to CTest, and set `ROADVISION_C_TEST_EXE` to the actual test executable path.

```sh
python -m venv .venv
# Activate the virtual environment for your shell.
python -m pip install -e '.[dev]'
cmake -S glasses/firmware_c -B build/glasses -DCMAKE_BUILD_TYPE=Release
cmake --build build/glasses
ctest --test-dir build/glasses --output-on-failure --verbose
python scripts/check_license_firewall.py
ruff check .
mypy
python -m pytest -v
python -m sim.replay.adverse_weather_sim
python -m economics.bom_unit_economics
```

Both simulated bearer delays and the 5 ms C safety service cadence are
configured test inputs. Measure on-air latency and panel extinction separately.
Model adapters accept documented export tensors. Install the approved ONNX
runtime as needed or inject an activated HailoRT vstream pipeline for a reviewed
HEF. The repository includes no trained weights or fleet data.

## Commercial policy

Project source is private proprietary material. Use the
[approved candidate list](config/approved_commercial_stack.yaml) and record
separate approval for package code, each exact set of weights, data, embedded SDKs
and any redistribution terms. Supply a YAML or JSON dataset/model manifest with
artifact name, source, exact license and commercial-rights evidence. Keep binary
weights in the reviewed registry. The firewall rejects restricted references
and incomplete manifests. Human review covers transitive and vendor obligations
outside the static scanner's evidence.

[Safety analysis](docs/HARA_FMEA_SOTIF.md) · [India regulatory track](docs/REGULATORY_INDIA.md) · [Feature matrix](docs/FEATURE_MATRIX_25.csv)
