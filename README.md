<h1 align="center">
  <img src="docs/images/roadvision.webp" width="100%" alt="RoadVision AI Pro — AI-generated concept of lightweight display glasses and a removable exterior sensor pod">
</h1>

<p align="center">
  <a href="#fog-replay"><strong>Fog replay</strong></a> ·
  <a href="#architecture-c">Architecture</a> ·
  <a href="#alert-policy">Safety</a><br>
  <a href="#quick-start">Quick start</a> ·
  <a href="#verification">Tests</a> ·
  <a href="#development-roadmap">Roadmap</a>
</p>

**What should a driver see when the camera loses the road in fog?** RoadVision AI Pro tests that decision in software. A removable exterior pod tracks hazards with radar and monitors the camera. The glasses show warnings at the edge of a head-up display (HUD) and use chimes to indicate direction.

> [!IMPORTANT]
> **Software-in-the-loop prototype.** The hardware above is AI-generated concept art. Keep public-road trials passive with HUD light output physically disabled until all [five validation gates](docs/VALIDATION_5GATES.md) have signed approval for the intended driving conditions.

## Virtual scoreboard

**9/10 project stages tracked for virtual readiness.** This project summary carries forward four earlier stages and the five [modeled screens](docs/VIRTUAL_5GATE_PREQUALIFICATION.md). Stage 4 still needs College Desktop ANSYS Run 10E, HFSS and CAD evidence. Hailo-8L DFC compilation remains blocked. Each virtual result is `VIRTUAL_PREQUALIFIED (PHYSICAL_GATE_OPEN)`. The separate packet and policy budgets can fail even when all five models pass.

[Architecture C CI](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/actions/workflows/ci.yml) runs `python scripts/ci/run_virtual_5gate_suite.py` and publishes a JSON scoreboard. The [R34VD transfer pipeline](docs/R34_MIXED_TRAINING.md) is the primary new experiment. The approved baseline stays pinned. The learned advisory filter is off by default.

## Fog replay

In the [20 Hz comparison replay](sim/replay/adverse_weather_sim.py), a truck is 80 m ahead and the gap closes at 80 km/h. With visibility set to 10 m, the camera quality score drops by 99%. The simulation assumes radar can detect the truck in the vehicle’s path.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/confirmed.webp">
  <img src="docs/images/fog-replay.gif" width="100%" alt="Five simulated radar frames. The glasses show VISION LIMITED immediately. On the third frame, the target is 77.8 m away and the HUD adds a left chevron with a left chime.">
</picture>

*The animation uses the 20 Hz comparison profile and slows down 200 ms of synthetic data. The timeline marks radar captures. Each frame pairs the target on the left with the resulting HUD and chime state on the right.* [Still frame](docs/images/confirmed.webp) · [Replay test](tests/test_end_to_end_fault_injection.py)

| Elapsed | What changes |
| --- | --- |
| **0 ms** | The first packet reports degraded vision. One radar observation is insufficient for a collision warning. |
| **4 ms** | The first packet arrives. The HUD shows `VISION LIMITED`. |
| **50 ms** | The second observation matches the closing target. The chime stays silent. |
| **100 ms** | The third match meets the warning criteria. The tracker estimates **77.8 m** of range and **3.50 s** to collision. |
| **104 ms** | After the configured 4 ms link delay, the desktop HUD adds a chevron 8° to the left and requests a left chime. |

These times come from the replay clock. Measuring the physical delay from sensor capture to visible light requires synchronized hardware and a photodiode.

## Quick start

Run the replay with **Python 3.11 or later** and Git access to this private repository. The example uses synthetic inputs and needs no sensor hardware, trained weights or fleet data.

```sh
git clone https://github.com/varakalavasanthroy-create/roadvision-ai-pro.git
cd roadvision-ai-pro
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
python -m sim.replay.adverse_weather_sim
```

On Windows, use `py -3.12 -m venv .venv` and `.\.venv\Scripts\Activate.ps1` in PowerShell. The default replay uses the D1 40 Hz candidate, with three confirming captures spanning 50 ms. Use `weather_replay(frame_rate_hz=20)` for the animation's comparison profile. The replay prints five rows. Look for `VISION_DEGRADED` on every row and the first chevron on row three.

<details>
<summary><strong>Try a radar blockage during fog</strong></summary>

Run this in Python from the repository root. The extra 9 dB loss at the wet radar cover crosses the [blockage threshold](pod/radar_fmcw.py). With vision already degraded, the HUD should go blank and the chime should stay silent.

```python
from sim.replay.adverse_weather_sim import weather_replay

rows = weather_replay(rain_mm_h=50, wet_radome_drop_db=9)
print(rows[0].hud.preview())
assert all(not row.hud.glyphs and row.hud.chime is None for row in rows)
```

The first frame should read `CRITICAL_FAULT | BLANK | 0 nits`.

</details>

## Architecture C

The pod handles perception and sends a fixed-size description of hazards to the glasses. Camera images stay out of the warning packet. The glasses check the data and their own temperature before drawing anything.

![The exterior pod sends metadata over 5 GHz UDP with BLE fallback. Glasses check freshness and heat. The 64-byte packet carries a 20-byte header, four 10-byte threat slots and a 4-byte CRC.](docs/images/architecture.svg)

| Component | How it works |
| --- | --- |
| [Exterior pod](pod/) | [Clock alignment](pod/time_sync.py) puts sensor timestamps on a common timebase. The [Kalman tracker](pod/fusion_kalman.py) estimates range and closing speed. A separate [vision monitor](pod/vision_entropy.py) checks image quality. |
| [Safety link](protocol/link_transport.py) | [ICD-07](docs/icd/ICD-07_pod_to_glasses_transport.md) v2 uses authenticated 64-byte snapshots, non-DFS 5 GHz, BLE or USB-C, a 25 Hz heartbeat and immediate safety changes. Receivers reject corrupt, stale or out-of-order packets. |
| [Display glasses](glasses/firmware_c/) | C11 firmware and a [Python simulator](glasses/hud_desktop_sim.py) implement the alert policy. Glyph centers sit 6–10° from the viewing axis, leaving the central 5° clear. |

The [Python encoder](protocol/hazard_packet.py) and [C decoder](protocol/hazard_packet.c) share a little-endian format. The CRC detects accidental corruption. The simulator authenticates sessions and checks observation age separately from transmission time. Production pairing and clock alignment require independent validation.

<details>
<summary><strong>Proposed hardware and engineering targets</strong></summary>

| Assembly | Design target |
| --- | --- |
| Glasses | ≤44 g, ≤0.65 W active, ≥85% visible light transmission. Green MicroLED waveguide, two TMP112 temperature sensors, VEML7700 ambient light sensor and ICM-42688-P motion sensor. |
| Pod | ≤340 g, tool-free dual retention, IP67 and a protected 12 V or 24 V supply. TI AWR2944 radar at 77–81 GHz, 140 dB HDR camera, NXP i.MX 8M Plus, Hailo-8L (13 TOPS), ICM-42688-P and u-blox MAX-M10S. |

**Thermal qualification remains open.** At 38 °C cabin temperature, the [thermal model](sim/physics/thermal_battery.py) reaches **41.0 °C** with a 0.5625 W preventive limit and 0.30 °C uncertainty. The 0.65 W peak would reach 41.42 °C. The [requirements](docs/SRS_ARCHITECTURE_C.md) describe the power and cooling changes to evaluate on hardware.

</details>

## Alert policy

A forward collision warning requires an in-path target, at least **three consecutive closing radar frames** and a probability above **90%** that time to collision falls inside the speed- and surface-dependent horizon. Inhibit when the required stopping distance exceeds qualified range. The [state machine](glasses/firmware_c/src/sotif_fsm.c) then limits the available alerts.

| Sensor or link condition | Eligible output |
| --- | --- |
| Both sensors available | Collision, lane, pothole and sign alerts, subject to speed and confidence checks. |
| Camera quality drops by more than 40% | Keep `VISION LIMITED` visible. Only a qualified radar collision warning can trigger a hazard alert. |
| Radar blocked, camera usable | Lane and sign cues only. Suppress radar-dependent collision warnings. |
| Both sensors unavailable, stale link or critical fault | Clear the display and mute driver alerts. A blank display gives no assurance that the road is clear. |

<details>
<summary><strong>Follow the watchdog and temperature checks</strong></summary>

Observation age, packet age and time since receipt must stay at or below 150 ms. Rejecting a bad packet leaves the previous valid packet subject to the same timeout.

```mermaid
flowchart TD
    A[Check temple sensors] --> B{Thermal cutoff?}
    B -->|Yes| C[Latch shutdown]
    B -->|No| D{Fresh packet and no critical fault?}
    D -->|No| E[Blank HUD and mute alerts]
    D -->|Yes| F{Thermal mode}
    F -->|Normal| G[Allow eligible cues]
    F -->|Dim| H[Dim cues and require BLE only]
    F -->|Audio only| I[Collision chime only]
    classDef guard fill:#143b3c,stroke:#73bcb4,color:#ffffff
    classDef stop fill:#482b20,stroke:#ec9d75,color:#ffdcc2
    classDef output fill:#144431,stroke:#83dfad,color:#dcffe8
    class A,B,D,F guard
    class C,E stop
    class G,H,I output
```

As temperature rises, [thermal protection](glasses/firmware_c/src/thermal_guard.c) halves brightness and requires BLE only at 41.5 °C (blanking below 5 nits at night), switches to audio only at 42.3 °C and latches shutdown at 43 °C. Invalid sensor readings or a difference above 8 °C between sensors also latch shutdown until reset. The [C test](glasses/firmware_c/tests/test_glasses_safety.c) exercises a 5 ms service interval. The physical display must still demonstrate extinction in under 15 ms after a critical threshold crossing.

[Renderer](glasses/firmware_c/src/hud_renderer.c) · [Hazard analysis and failure controls](docs/HARA_FMEA_SOTIF.md)

</details>

## Why visibility matters

![AI-generated highway scene with a truck fading into dense fog on a wet road](docs/images/fog.webp)

*AI-generated road scene for context. The replay uses synthetic sensor inputs. No camera or fleet footage appears here.*

**Tracking a truck and resolving a pothole are different problems.** Radar can follow a closing target when camera contrast falls. A shallow road defect occupies fewer vertical pixels as distance increases. The glasses cannot clear fog or rain from the driver’s view.

![In the geometry model the wearable camera reaches an eight-pixel sampling limit at 7.0 m and the pod at 15.5 m. The modeled stopping distance on a wet road at 80 km/h is 130.9 m.](docs/images/road-limits.svg)

The [geometry tests](tests/test_physics_verification.py) model a 0.5 m defect on flat ground, a 1.2 m camera height and an eight-pixel sampling requirement. The illustration uses a 2.5 s reaction time and 0.334 effective friction. The [current braking model](docs/STAGE_2_5_FEASIBILITY_REVIEW.md) includes 0.12 s system latency and uses 0.35 wet friction on level ground, giving 130.16 m at 80 km/h. The camera ranges describe the pixel coverage of a defect. Actual detection requires separate testing.

The prototype suppresses visual pothole warnings above **45 km/h** or in heavy rain. A map hint remains advisory. [Distance equations](sim/physics/geometry_ssd.py) · [Weather model](sim/physics/atmosphere.py) · [25-feature scope](docs/FEATURE_MATRIX_25.csv)

## Development roadmap

[Full stage and task index](docs/MANOJ_STAGE_HANDOFF.md) · [Stationary bench](docs/DAY1_DEPLOYMENT_CHECKLIST.md) · [Offline R34 comparison](ml/training/R34_PREFLIGHT.md)

The master plan has 33 rows including substages and the five physical gates. Use `python -m scripts.ci.stage_readiness --check` to check coverage of all 30 roadmap tasks and generate a hash inventory. The virtual scoreboard uses a separate ten-stage summary.

The [validation plan](docs/VALIDATION_5GATES.md) defines five gates. Each requires calibrated measurements, traceable evidence and signed review. The linked issues track work still to do.

| Gate | Evidence needed |
| --- | --- |
| **1 · Optics and heat** | [Measure waveguide transmission](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/6), verify eye safety and [resolve the thermal margin](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/20) on a worn fixture. |
| **2 · Pod and radio** | [Test fog, rain and vibration](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/23), verify mounting and [measure radio delay and fallback](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/9). |
| **3 · Human factors** | Run the [CARLA weather pilot](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/17). Study glance duration, reaction time, lane control and workload with at least 40 licensed drivers. |
| **4 · Closed track** | [Test at ARAI Pune](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/25) with vehicles, vulnerable road users, animals and road defects. Measure detection errors, alert timing and fault response. |
| **5 · Passive fleet trial** | [Log at least 10,000 km with consent](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues/30) and the HUD physically disabled. Review false alerts, redaction failures and every critical observation before a release decision. |

[All project issues](https://github.com/varakalavasanthroy-create/roadvision-ai-pro/issues) · [India regulatory track](docs/REGULATORY_INDIA.md) · [Consent and redaction](pod/dpdp_anonymizer.py)

## Verification

After [quick start](#quick-start), install CMake 3.20 or later and a C11 compiler. Build the firmware tests first so that Python can check packet compatibility against C.

```sh
cmake -S glasses/firmware_c -B build/glasses -DCMAKE_BUILD_TYPE=Release
cmake --build build/glasses
ctest --test-dir build/glasses --output-on-failure --verbose
python scripts/check_license_firewall.py --strict
ruff check .
mypy
python -m pytest -v
```

For multi-configuration generators, add `--config Release` to the build and `-C Release` to CTest. Set `ROADVISION_C_TEST_EXE` to the built `test_glasses_safety` executable path before running pytest.

[CI configuration](.github/workflows/ci.yml) · [Wire compatibility](tests/test_protocol_and_rf_compliance.py) · [Fault injection](tests/test_end_to_end_fault_injection.py) · [Tracking and head movement](tests/test_pod_fusion_and_imu.py)

For separate cost scenarios, run `python -m economics.bom_unit_economics`. The [cost model](economics/bom_unit_economics.py) compares four variants across six production volumes.

## Commercial policy

[Run 10E](docs/RUN_10E.md) adds independent review for exact public six-class detector releases. This permission does not extend to production or Hailo calibration.

[Run 10F](docs/RUN_10F.md) prepares reviewed RADROAD and DATS_2022 annotations for the private dual-T4 notebook. Public training remains pending independent D4 clearance.

[Run 10G](docs/RUN_10G.md) compares synthetic empty-road glare with a matched YOLOX-S control. The local IPID annotation converter produces review proposals only.

Use the [hardware bring-up runbook](docs/HARDWARE_BRINGUP_RUNBOOK.md) for pin checks, carrier export, closed-loop SIL, the Pi 5 probes and synthetic 640×640 model handoff. The [reference fixture](docs/PHASE1_BENCH.md) covers the Z100 companion boundary and nRF5340 builds.

Project source is private and proprietary. Start with the [candidate stack](config/approved_commercial_stack.yaml). Obtain separate approval for code, exact weights, data, embedded SDKs and redistribution. The [model adapters](pod/perception_interfaces.py) accept reviewed export tensors through ONNX Runtime or an activated HailoRT pipeline. This repository includes no trained weights or fleet data.

Supply a YAML or JSON dataset or model manifest with the artifact name, source, exact license and evidence of commercial rights. Keep binary weights in the reviewed registry. The [license firewall](scripts/check_license_firewall.py) checks restricted references and manifest completeness. IP-011 isolates both RDD2022 and N-RDD2024 from commercial use pending written clearance. Review transitive dependencies and vendor obligations separately.

Follow the [contribution guide](CONTRIBUTING.md) for changes. Report security and safety defects [privately](SECURITY.md) with redacted reproduction steps.
