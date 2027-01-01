# RoadVision Architecture C bench bring-up

**PHYSICAL_GATE_OPEN** · Phase 1 is an isolated, non-wearable bench. Assistance stays disabled. The Pi 5 and COTS companion are integration targets. The product architecture, D1–D6 and [commercial approval process](RUN_10E.md) remain unchanged.

Start with [the mock run](#offline-checks). Stop at a missing device, inconsistent revision, stale sample, unverified timing, saturation, blanking failure or missing interlock. Disconnect power before changing wiring. Keep the vehicle disconnected. Use a fused, current-limited supply, dummy load, emergency disconnect, no optics and no transmitting radar during dry bring-up.

## Day 1 stationary deployment

Follow the [Day 1 checklist](DAY1_DEPLOYMENT_CHECKLIST.md) for the three DK images, P1.09 ALERT, private pairing, Pi installation, reviewed radar profile loading, Hailo handoff and stop conditions. Use the [fleet custody procedure](DAY1_FLEET.md) only on the authorized edge workstation.

## Offline checks

Follow the [33-stage handoff](MANOJ_STAGE_HANDOFF.md) and retain the inventory with the build evidence. Run timing tests on an idle host after builds and exports have finished. Keep every late or rejected packet in the disposition.

Use the repository root and Python 3.11+ on Linux. Build the host C replay bridge before invoking either self-test mode.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev,continuous]'
python -m scripts.ci.stage_readiness --check
cmake -S glasses/firmware_c -B build/glasses -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_FLAGS="-Wall -Wextra -Werror"
cmake --build build/glasses --parallel
ctest --test-dir build/glasses --output-on-failure
python -m scripts.hardware.validate_pinmux
python -m hardware.pcb.generate_pod_carrier_netlist build/phase1/carrier
python -m scripts.hardware.bench_selftest --mock
python -m scripts.hardware.stress
python -m pytest -q -m 'not release_gate'
python -m ruff check .
python -m mypy
python scripts/check_license_firewall.py --strict
python -m ml.training.roadvision_train_pipeline --check-firewall
```

The pinmux check regenerates and compares the [BOM](../hardware/pcb/carrier/BOM.csv) and [netlist](../hardware/pcb/carrier/pod_carrier.net). Stop on stale part numbers or changed connections. Choose a fresh directory for each carrier export. [Pin ownership and assumed current allocations](../config/hardware_pinmux_arch_c.yaml) drive validation. The generator emits a KiCad legacy S-expression connectivity file and module-level BOM with pin order. Software ERC checks named nets, power boundaries, address straps, chip selects and the fixed carrier contract. **PRE_FAB_SOFTWARE_VERIFIED_PHYSICAL_GATE_OPEN** applies to the module files. The placement review stays on hold. The existing RF board stays separate. Footprints, ratings, decoupling, copper, creepage, SI, EMC, power sequencing and a native EDA review remain required.

The existing GitHub Actions matrix builds the C targets and runs [the stack tests](../tests/test_arch_c_stack.py) through pytest. CI exercises both notebook generators, mock device interfaces, provenance and C replay without fetching imagery or needing GPU credentials. The four native solver acceptance tests remain visible under `python -m pytest -q -m release_gate`.

## PHASE1_BENCH_PINMAP

Use a [Raspberry Pi 5, 8 GB and official AI Kit](https://www.raspberrypi.com/products/ai-kit/). Numbers in parentheses refer to the physical header. All header signals use 3.3 V logic. Verify module board pinouts, grounds, voltage levels, pulls, boot state and HAT pass-through clearance before plugging in. Connector labels are carrier module interfaces. Check the generated BOM for the numbered pin on each carrier connector.

| Interface | Wiring | Initial check |
| --- | --- | --- |
| J1 Pi header | GND on 6 and 20. Leave 5 V and 3.3 V header supplies disconnected. | Prevent backfeed through signals and supply pins. |
| J2, F1, D1/D2, Q1, FL1 | 12/24 V input, fuse, opposed TVS pair, reverse blocking and candidate filter module | Verify against an independent transient and fault analysis before applying power. |
| U1, J3 | SYS5 5 V, 8 A nominal, 7.4 A assumed hot. J3 feeds an external compliant USB-C PD source for the Pi. | Budget 5 A for Pi, HAT and USB combined. Check actual USB loads and PD negotiation. |
| U2 | SENS3V3 3.3 V, 1 A nominal, 750 mA assumed hot buck from SYS5. Sensor modules and alert pull-ups only. | Review rail tracking, pull-ups and isolation when either rail is off. |
| J4 and J5 ICM-42688-P | SPI0 SCLK GPIO11 (23), MOSI 10 (19), MISO 9 (21). CE0 8 (24) and CE1 7 (26). DRDY 22 (15) and 23 (16). | Verify both identities 0x47, mode 0, 4 MHz, ±16 g, ±500 °/s, 200 Hz. Match axis orientation right, forward, up. |
| J6 and J7 TMP112 | I²C1 SDA 2 (3), SCL 3 (5). Core ADD0 to GND, 0x48, ALERT 24 (18). Housing ADD0 to V+, 0x49, ALERT 25 (22). | Active-low open-drain alerts with 10 kΩ pulls to SENS3V3. Verify continuous normal mode and thresholds. These measure the pod. |
| J8 VEML7700 | Same I²C1, 0x10 | Verify 25 ms gain 1/8 and linear lux scale against a meter. Saturation invalidates readings. |
| J9 MAX-M10S | TX 14 (8) to GNSS RX, RX 15 (10) from GNSS TX via R4/R3. PPS 18 (12). | Confirm series resistor selection and UART routing. 9600 8N1 is the bench default. Check 1 PPS against a traceable clock. |
| J10/J11 USB3 interposer | External VBUS, D−, D+, GND, SSRX−/+, GND, SSTX−/+ with TV6 and TV7 signal clamps | Leave unpopulated. Verify actual connector mating, impedance, return path and VBUS protection. |
| J12/J13 CAN | Passive CAN-H, ground, CAN-L pass-through with TV8 | Leave unpopulated. No transceiver, supply or termination. |
| [AWR2944EVM](https://www.ti.com/tool/AWR2944EVM) | External regulated EVM supply per board documentation. USB CLI 115200 and binary data 921600, 8N1. Optional isolated RJ45. | Identify ports by USB serial number. Record EVM, SDK, processing chain and configuration hashes. |
| Arducam B0498 / IMX585 target | USB 3 UVC with V4L2 | Confirm actual SKU, USB ID, HDR, supported exposure units and frame interval using a chart. Sensor identity and HDR capabilities are unverified. |
| Hailo-8L, 13 TOPS nominal | Pi PCIe ribbon to M.2 HAT+, approved cooling | Verify lane, PCIe enumeration, driver and installed firmware. The Jetson Orin Nano Super fallback requires a separate carrier profile. |
| Z100 companion | Paired BLE GATT to a RoadVision peer, with an independently authorized display adapter | Verify clear-lens fail-silent behavior on a headform. Never flash Z100. |

## Raspberry Pi OS and probes

1. Use 64-bit Raspberry Pi OS, Python 3.11 or 3.12 and the system CMake toolchain. In `raspi-config`, enable SPI and I²C, enable header serial hardware and disable the serial login shell. Check `dtparam=spi=on`, `dtparam=i2c_arm=on` and the header UART overlay for the installed Pi 5 OS. Check the [official overlay list](https://github.com/raspberrypi/firmware/blob/master/boot/overlays/README) for `uart0-pi5`. Reboot after changing the overlay. Confirm TX/RX electrically. The default debug UART may differ from the header.
2. Verify RP1 by chip label and line offsets. Give the bench account device access through the OS groups for GPIO, SPI, I²C, serial, video and Bluetooth. Avoid a second consumer such as a kernel PPS overlay on GPIO18. Use the Linux GPIO v2 interface. The ALS and IMU probe writes configuration on dedicated cold devices. Power-cycle before repeating.
3. Install the reviewed Python bindings with `python -m pip install -e '.[bench]'`. For camera capture supply a reviewed Apache-2.0 OpenCV build with V4L2 and Python enabled, without FFmpeg, GStreamer or nonfree modules. Check the installed build information. For ONNX CPU fallback install `python -m pip install -e '.[edge-cpu]'`. The HAT path requires separately provisioned, compatible HailoRT bindings, CLI and board firmware. No SDK or firmware is bundled.
4. Confirm stable paths. Use only a chart without people, plates or public scenes. The serial test expects a permitted recorded OOB stream or a separately authorized lab source. It issues no start command. The I²C scan reads only the three expected devices.

```sh
ls -l /dev/i2c-1 /dev/spidev0.0 /dev/spidev0.1 /dev/ttyAMA0 /dev/serial/by-id/ /dev/video* /dev/gpiochip*
lsusb -t
lspci
hailortcli fw-control identify
python -m pod.bench sensors --chip /dev/gpiochip0
python -m pod.bench serial --cli /dev/ttyACM0 --data /dev/ttyACM1 --gnss /dev/ttyAMA0 --baud 9600
python -m pod.bench camera --video /dev/video0 --test-chart
python -m scripts.hardware.bench_selftest --live --test-chart --chip /dev/gpiochip0 \
  --cli /dev/ttyACM0 --data /dev/ttyACM1 --gnss /dev/ttyAMA0 --video /dev/video0 \
  --peer "$PAIRED_COMPANION" --session "$SESSION_PATH" --sequence "$NEXT_SEQUENCE"
```

The probe checks response at known I²C addresses only. It screens average receive rates within ±5% of 200 Hz on each IMU and 40 Hz on the selected radar link. Require at least 190 aligned IMU pairs per second, zero missed or mismatched pairs, a valid final navigation message and a healthy chart. The rate screen detects broken streams. It cannot establish chirp timing, clock alignment or D1 confirmation. Live mode applies and reads back the selected exposure even without inference. Exit 2 means a hold. A cleared probe never enables assistance.

Provision `SESSION_PATH` outside the checkout as a private mode 0600 file with a nonzero 32-bit integer `session_id` and a pairing-generated `key` encoded as 64 hex characters. Never put keys in shell arguments, notebook cells or logs. Use a fresh session or the next monotonic sequence. Exit 2 indicates holds, including missing companion provisioning. Inspect every reading. The live CLI runs isolated subsystem probes and a separately labeled synthetic thermal test. A real thermal trip requires the independent apparatus below.

## Radar, inference and fusion

- The [TI guide](https://dr-download.ti.com/software-development/software-development-kit-sdk/MD-U4MY7aGNn5/04.07.02.01/mmwave_mcuplus_sdk_user_guide.pdf) for SDK 4.7.2.1 describes AWR294x TDM and DDM chains, 32-byte UART alignment and an Ethernet TCP server in §4.5.1.3. The [decoder](../pod/bench/streams.py) accepts the standard little-endian 40-byte OOB header with magic `02 01 04 03 06 05 08 07`, TLV 1 float32 x/y/z/velocity and TLV 7 signed SNR/noise in 0.1 dB. Confirm the exact TLV dialect, byte order, length convention and single subframe against an authorized recording. A 40 Hz UART budget allows at most 2,304 bytes per frame before margin.
- [Radar profiles](../pod/bench/radar.py) patch a locally reviewed profile-0 TDM file by SHA-256. Check `commands(name, base_bytes, digest)` before using `uart_configure(port, name, path, digest)`. The latter requires a stopped, dedicated bench EVM. It stops on negative or missing acknowledgements and omits sensorStart. Start 77.1 GHz, ramp 80 µs, 25 ms frames. Highway uses 10 MHz/µs and a 10 dB screen. Fog and monsoon use 20 MHz/µs with 12 and 14 dB screens respectively. Only monsoon requests static clutter removal, which can hide stationary hazards. Independently validate processing time, range/Doppler limits, link budget, stationary targets, EIRP and RF authorization.
- For Ethernet use `--bind "$PI_IP" --port "$REVIEWED_PORT" --tcp-source "$EVM_IP"` on the isolated subnet. Both Ethernet modes omit the radar USB ports. GNSS uses its own UART. The Ethernet listener starts after the serial probe, even if navigation failed. Arrange for the sender to connect during the listener window. The SDK table and example disagree about the enable bit, so the adapter preserves the reviewed enetStreamCfg line. The optional `--udp-source` mode expects one complete OOB packet per datagram from a reviewed bridge. Neither path decodes raw ADC or compressed FFT traffic.
- For a hash-verified, independently reviewed chart model append `--model yolox-s --artifact "$ONNX" --sha256 "$PIN" --exposure glare` or select `rtdetr-r18vd`. For HEF provide `--heads` in compiler output order, one decoded YOLOX head or RT-DETR logits then boxes. Only float32 host values with reviewed layouts are supported. Unsupported HEF outputs fail closed. The fallback is an explicit ONNX selection. Failed WDR readback requires investigation. Use `--sdr` only for a distinct SDR test.
- Preserve native imagery. Only color conversion, centered letterboxing and scaling are applied. No generative dehazing, image completion or monocular metric FCW. The host uses 640×640 RGB in [0,1]. IN-1 has eight annotated categories. The existing six detector labels group tractor/trolley and stalled truck under vehicle, map two/three-wheelers and cattle/dog to their detector labels, keep pedestrian, pothole and speed breaker, and leave temporary barriers unmapped.
- Use [PodRuntime.cycle](../pod/bench/runtime.py) with calibrated capture timestamps in the clock domains from [ICD-03](icd/ICD-03_gnss_to_clock_service.md), D5 verification and calibrated extrinsics. USB dequeue time, radar cycles and raw PPS counts cannot establish alignment by themselves. Invalid clocks, disconnected sensors and expired data must inhibit the output. Dual-IMU levels assume a stationary bench, and shock evidence is advisory. The offline landmark lookup keeps only nearby hazard types. Supply lawful local coordinates to `Navigation` in RAM. A map match never triggers FCW.
- Supply measured capture times. A slower GNSS fix may veto speed-dependent alerts for up to 100 ms. Expired, future, invalid, regressing or contradictory fixes withdraw assistance. Fresh, verified ego speed selects the [ICD-06](icd/ICD-06_fusion_to_safety_supervisor.md) envelope with μ = 0.70 highway or 0.35 fog/monsoon. The GNSS cache cannot extend the horizon. A held fix permits only imminent FCW. GNSS never supplies target measurements. A single isolated IMU permits diagnostics but suppresses the packet threats. The transmitted observation watermark uses the oldest current radar, camera or IMU measurement. Check a shared 10 Hz fix across four 40 Hz frames. A frame interval above 25 ms restarts confirmation. A class change or multiple unclustered returns for one visual box cannot complete the track.
- Confirm three closing frames at 40 Hz, including radar association in night/glare. A 2 dB drop on a matched calibrated reference withdraws assistance. Test a missing reference, loss of PPS, GNSS invalidation, IMU disagreement, frame replay, and remount. Record day/dusk/night and abrupt glare transitions. D6 yaw drift and real-road performance remain open.

## Wearable and extinction

For asynchronous vision, transfer exclusive RGB ownership to `LatestFrames(1)`. Run `PodRuntime.infer_latest` on one independent worker. Pass `Capture(rgb=None, ...)` to `cycle` at 40 Hz with fresh radar, IMU, thermal, speed and reference inputs. Read the immutable result once. Expiry, epoch changes or a missing result withdraw the alert. An unlabelled closing track can request another three fresh exposures via `fusion.request_reacquisition`. It never counts towards a labelled confirmation. Use the same serialized writer for `heartbeat` every 40 ms between radar events. Service a simultaneous event first and skip a duplicate write at the same timestamp. Never delay thermal shutdown for inference. Record wakeup-to-sink and encode-to-sink timing separately.

Use [ICD-07](icd/ICD-07_pod_to_glasses_transport.md) and the [companion contract](../pod/bench/companion.py). The 64-byte sequence/CRC32 snapshot carries a separate 32-byte session tag. Send changed safety events immediately and coalesce unchanged events against the 40 ms heartbeat. Run `Companion.supervise` independently of writes. Blank on disconnect, malformed payload, authentication failure or expiry beyond 150 ms. The custom RoadVision BLE service requires an acknowledged write and an authenticated notification from `Companion.receipt()` only after a blank sink completes. A successful write alone cannot prove a display update. No direct Vuzix UUID is assumed. The vendor SDK license requires separate review. A licensed companion implementation and real optical confirmation remain open.

The SIL sink uses a one-bit 640×480 buffer with peripheral green FCW chevrons. The five-degree exclusion uses a provisional 30° diagonal. The model reserves 6 ms for delivery. Measure end-to-end delay independently with synchronized logic and optical probes. A round trip to software alone cannot qualify the <10 ms target.

For **PHASE2_REFERENCE_BOARD_PENDING_CUSTOM_PCB** follow the [Zephyr 4.5.1 build and pin table](PHASE1_BENCH.md#phase2_reference_board_pending_custom_pcb) on `nrf5340dk/nrf5340/cpuapp`. Connect the TMP112 at 0x48 and a bench-only INA219 at 0x40 on SDA P1.02, SCL P1.03. Put the 100 mΩ shunt upstream of the total fixture load and verify the 100 µA current LSB with an independent meter. SPI4 uses P1.15 SCK, P1.13 MOSI, P1.12 CS with a logic analyzer only. P1.06 requests load enable. P1.07 drives the independent edge watchdog. Fit external pull-downs and a physical interlock.

1. Build the default dark image first. For a resistor dummy load, use the separate button-held build. Verify release before press. Connect Arduino D6 (P1.08) only to the safe-high output of the independent, latched thermal and power interlock. Wire that interlock in series with the watchdog and load-enable logic so a wedged MCU cannot override a trip. Verify a disconnected or low input latches the request off, including during SPI and GPIO writes. The generic SPI HAL emits only test tiles. No custom panel initialization or vendor flashing is supplied.
2. Inject 41.5 °C, 42.3 °C and 43.0 °C in a calibrated fixture. Verify dim, audio-only request with load off, then latched shutdown. Check sensor disconnect, frozen progress and stuck GPIO. Inject missing or excessive total-rail readings and confirm a latched cutoff above 650,000 µW. Verify quantization margins and transient behavior independently.
3. The model budgets 5 ms watchdog, 1 ms enable fall and 2 ms optical decay. The 8 ms bound starts at progress loss. A TMP112 conversion and polling delay can exceed this bound. Require an independent thermal comparator, power limiter and load-switch path before any physical claim. Measure actual threshold-to-dark and D2 watchdog-to-dark separately. Keep all results in [Stage 1.5 records](../validation/bench_stage1_5/sheets.md).

## Synthetic ML and source verification

[Source records](../config/bench_sources.json) contain immutable source or document hashes and pinned package metadata. TI documents and the Vuzix license are evidence only. No vendor examples, proprietary adapter or restricted model are incorporated. HailoRT core/Python are MIT. The GStreamer plugin is excluded. [Training pins](../ml/training/sources.lock.json) specify YOLOX source and the Hugging Face architecture config. Neither notebook imports pretrained weights. HF usage is limited to the pinned architecture config in the pair run.

```sh
python -m scripts.hardware.sync_sources build/reference-cache
python -m scripts.hardware.sync_sources build/reference-cache --online
python -m scripts.hardware.ml_pipeline pair build/phase1/pair640.ipynb
python -m scripts.hardware.ml_pipeline glare build/phase1/glare640.ipynb
python -m scripts.hardware.ml_pipeline validate build/phase1/replay.json \
  --model yolox-s --onnx "$ONNX" --sha256 "$PIN" --zoo "$PINNED_ZOO"
```

Keep these older synthetic notebooks as offline regression references. Do not launch either for mixed training. Preserve the Windows 109/120 checkpoint separately. The scripts reject existing output paths. The cache command reports missing/offline references and rejects digest drift. It does not install code. The offline suite needs no external API.

For local validation add `onnx` and the pinned CPU runtime. Keep each notebook's `metrics.json` beside its `detector.onnx` and obtain the model hash from an independently reviewed run. The validator and live ONNX chart probe check the matching revision, synthetic scope, scratch initialization, class order, tensor contract and file digest. These consistency checks confer no training rights. Keep the Model Zoo checkout clean. Use the hardware probe only with independently reviewed HEF bytes and output mappings. The validator replays a static export against held-out synthetic pedestrian and glare scenes, checks grouped splits and reports pedestrian recall, adverse visibility recall and empty-frame alerts. Compare per-class regressions and review misses before any candidate promotion. The existing [Hailo harness](../tools/run10c/hailo8l.py) checks the Model Zoo commit `4a189d6ee6c99bdb19a70d998b49a86d25ac61c7`. **2.20.0 identifies the Model Zoo.** Its setup.py pins DFC 3.34.0, while its getting-started guide still lists DFC 3.33.0. Follow the setup pin and the repository harness. The guide specifies HailoRT 4.23.0. Compilation requires an independently approved calibration set and architecture-specific recipe. No HEF, NPU target or timing result is implied by the shape check.

The [DPDP preview](../scripts/hardware/ml_pipeline.py) requires live consent and confident redaction. Only the existing `RoadLogger` owns persistence. Keep entire video/capture groups together, including route and vehicle identifiers. No preview, pending public image, external archive or candidate registry enters either notebook. Keep IP-011 and every other exclusion in force. Public clearance remains `PUBLIC_RELEASE_PENDING`.

## Recovery and fault injection

Follow [the integrated controls](ARCH_C_HARDENING.md) and [the virtual gate review](VIRTUAL_5GATE_PREQUALIFICATION.md) before connecting any hardware. Test cable removal and reconnect on a dummy bench with the independent watchdog active. Verify the peer blanks on failed authentication, disconnect and heartbeat expiry. Reprovision a new session ID and key after disconnect. Validate the calibration digest against the physical keyed mount and record a new calibration after moving it. The shipped transform is usable only in SIL. Check the wet threshold and dry recovery against the same measured reflector. Record drop counters, packet timings, optical timing and each active hold separately.

### Fault replay acceptance

Use the two-format replay above. Each run must finish, recover all damaged headers, confirm at 50 ms and leave zero unconfirmed glare alerts and zero covered central pixels. Record host packet P95 and maximum separately from the simulated receiver time. Both packet metrics must stay below 10 ms. The complete host cycle can exceed 10 ms. No sensor-to-photon claim follows from packet timing.

1. Cut radar data in the header, payload and final padding. Verify blanking and a fresh parser on reconnect. Check 00 or FF padding against the actual firmware before using the supplied decoder.
2. Verify standstill externally before testing the optional static bias detector. On the moving fixture, withdraw on unexplained disagreement. Require eight good pairs after isolation. Try 5, 9 and 15 g in the simulator and confirm a single event until the reading falls below 4 g.
3. Cover one TMP112 channel with a constant simulated code and change the other. Confirm dimming after 5 s and latched shutdown after 10 s. Disconnect either input and verify shutdown. The independent interlock must work even when software hangs.
4. The earlier R18 optimized black-frame comparison remains open. Keep the R34 comparison separate. Require all six native comparisons and six CPU oracle comparisons, the pinned source hashes, class order and exact graph hash for R34 accelerator intake. Check [D4 eligibility](RUN_10E.md), source permissions, independent registry pins and calibration splits before any export. The calibration writer produces a command for later review. HEF remains **BLOCKED_SDK_UNAVAILABLE**.

## Physical checklist

All items remain **PHYSICAL_GATE_OPEN**. Record board serials, revisions, hashes, instrument calibration, uncertainty, raw measurements and independent reviewer signoff. Remove secrets and location data.

- [ ] Carrier module pin order, PCB ERC/DRC, current budget, inrush, fault isolation, reverse polarity, ISO 7637, thermal and EMC tests.
- [ ] Radar RF compliance, WPC, EVM profile and packet captures, wet and dry loss, calibrated SNR reference, D5 retention and remount.
- [ ] Camera SKU, HDR/flicker and calibrated alignment, PPS error, D6 drift, BLE disconnect and packet-to-photon latency.
- [ ] Independent power limit, sensor-to-dark and watchdog extinction, optical registration, VLT, sunlight, glare and 0 foveal occlusion.
- [ ] Independently cleared real-world evaluation, approved quantization, Hailo compilation, latency, throughput, power, BIS and other applicable certification.
- [ ] Separate native evidence for Fluent, full-assembly MAPDL, HFSS and Fusion 360. Preserve the existing solver bundles and evidence.
