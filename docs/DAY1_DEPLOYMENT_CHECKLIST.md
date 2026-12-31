# Day 1 | Stationary Architecture C bench

**PHYSICAL_GATE_OPEN** for every real device, safety, environmental, certification and vehicle test. Use a dummy load, a logic analyzer and a fused, current-limited isolated supply. Leave optics, the vehicle and the RF transmitter disconnected. Stop on a missing check. A successful build gives no authority to drive, wear a display or fabricate.

## 1. Reproduce the software handoff

Use a clean checkout and the [runbook](HARDWARE_BRINGUP_RUNBOOK.md) for the wiring table and host CMake build. On a Linux build host with a reviewed Zephyr 4.5.1 workspace, matching SDK and west modules (including Nordic HAL, TF-PSA-Crypto and mbedTLS), set RV to the project root, ZEPHYR_BASE to the Zephyr checkout and OUT to a new absolute build directory.

```bash
cd "$ZEPHYR_BASE"
west build -b native_sim/native/64 -d "$OUT/native" "$RV/glasses/firmware_zephyr"
"$OUT/native/zephyr/zephyr.exe"
west build -b nrf5340dk/nrf5340/cpuapp -d "$OUT/dark" "$RV/glasses/phase2_reference" -- -DCONFIG_RV_DUMMY_LOAD=n
west build -b nrf5340dk/nrf5340/cpuapp -d "$OUT/load" "$RV/glasses/phase2_reference" -- -DCONFIG_RV_DUMMY_LOAD=y
west build -b nrf5340dk/nrf5340/cpunet -d "$OUT/net" "$ZEPHYR_BASE/samples/bluetooth/hci_ipc"
```

Confirm the DK serial number and debug access. Disconnect the load, verify the external power gate pulls low through reset, then program the lab DK only. Never target the Z100. Stop on any flash or readback error. Do not recover or erase a locked board.

```bash
west flash -d "$OUT/net" --dev-id "$DK_SERIAL"
west flash -d "$OUT/dark" --dev-id "$DK_SERIAL"
# Only after proving dark boot, physical e-stop and independent interlocks
west flash -d "$OUT/load" --dev-id "$DK_SERIAL"
```

* Verify SDA/SCL P1.02/03, 0x48 TMP112 and 0x40 INA219. Measure the shunt and ground reference. Pull active-low ALERT P1.09 up to the approved I/O voltage. Scope enable P1.06, watchdog progress P1.07 and the latched external interlock on P1.08. Keep every disconnected state fail-dark.
* The [TMP112 SBOS473L](https://www.ti.com/lit/ds/symlink/tmp112.pdf) normal 12-bit LSB is 0.0625 °C. Read back TLOW 0x2980 and THIGH 0x2B00. One-shot 0xE1C0 runs in the acquisition thread. ALERT cuts the load request in the ISR. A 5 ms hardware WDT backs the loop. Conversion alone can take 11.25 ms. The modeled 8 ms budget starts **after assertion or progress loss**. Require a separate calibrated comparator and latching hardware cutoff. Prove threshold-to-dark independently, including sensor lag, tolerances, stuck GPIO, stalled software and the 650 mW ceiling. Check 41.5 °C dim, 42.3 °C withdrawal and 43 °C latched shutdown.
* Check SPI at 8 MHz on P1.15/13/14/12 for SCK/MOSI/MISO/CS. Bench sink v1 receives CLEAR 01, WINDOW 02 00 00 40 10, RAM 03, 128 bytes, COMMIT 04 under one CS. Only the outer strips are active. A vendor controller command table and optical verification remain open.
* The dark build rejects pairing. For the dummy build only, stop the isolated debugger at rv_load_pairing and provision the volatile rv_staging fields with a new positive uint32 session ID, 32 random secret bytes and the calibrated signed peer-minus-local offset in microseconds. Account for debugger halt and PPS alignment. Never reuse the session. Provision the Pi through its protected file only. No secrets in commands, console logs, source or build outputs. Validate the clock domain separately for the monotonic blank probe and the PPS-aligned service. Release then hold BTN0 only with all interlocks active.
* Discover service 329cec83-4664-4f97-b130-cf008cedce62, snapshot 60c1ecc4-c62b-41ef-8d57-77d044e0caf2 and blank receipt be55946f-bc1c-4098-9618-1665ccd51e84. Require ATT MTU ≥99, acknowledged writes, a 64-byte ICD-07 v2 payload and a 32-byte authenticator. Verify replay, truncation, stale packets, missed 40 ms heartbeat, 150 ms observation expiry and disconnect. The receipt covers accepted blank and enable readback only. Re-provision after disconnect.

## 2. Profile review and Pi installation

Review [TI AWR2944 SWRS273E](https://www.ti.com/lit/ds/symlink/awr2944.pdf) and the exact MCU+ SDK build on the EVM. Require matching real-only ADC, TDM command dialect, data cube, antenna map, point and side-info TLVs and CLI acknowledgments. A DDMA-only demo is incompatible. The files configure chirps in RAM and omit sensorStart. They cannot replace the vendor firmware, hardware-specific RF calibration or an authorized RF test procedure.

```bash
cd "$RV"
python -m scripts.hardware.validate_radar_profiles
bash deploy/rpi5/install_and_preflight.sh --check
```

| Profile | 40 Hz modeled limit | Bench verification |
| --- | --- | --- |
| highway_long_range_150m | 183.74 m range ceiling, ±32.29 m/s | Measure 150 m detection, angular association and three-frame lock. Single TX limits azimuth resolution. |
| monsoon_wet_clutter | Same IF ceiling, higher CFAR thresholds | Verify weather selection and reflector SNR reference. Retain the pod's 2 dB veto. Check stationary-target rejection. |
| urban_dense_2w | Three TX, about 0.20 m/s bins | Short range only. Check aliases above ±12.8 m/s. |

The 7.032 s wet warning policy is a software horizon. The IF ceiling cannot establish SNR, RF range or unambiguous in-path classification. Keep emissions disabled until authorized.

1. Install the reviewed checkout at /opt/roadvision, root-owned and readable by the service. Create .venv there with Python 3.11+, install reviewed bench and continuous extras, provide the approved V4L2/OpenCV build, BlueZ, Hailo driver and HailoRT where applicable. Build the C tests. Disable the UART console. Review and merge only the supplied Pi 5 [config fragment](../deploy/rpi5/config.txt) into /boot/firmware/config.txt. Reboot. Use a single compact 10 Hz RMC stream at 9600 baud with valid PPS. Confirm serialized messages fit and measure GNSS age including UART transport. Verify RP1 gpiochip0, SPI chip selects, I²C and GPIO14/15 UART mapping.
2. Copy [bench.example.json](../deploy/rpi5/bench.example.json) to /etc/roadvision/bench.json. Replace every measurement placeholder using independent calibration. Validate the keyed mount, secondary retention and off-axis reference. Supply a reviewed extrinsics file and digest, approved detector path and SHA, camera age bound, actual HEF head names if applicable and the BLE address. Leave policy null for deterministic fusion. Only enable an independently checked shielded policy on the fixture. Unmeasured values are invalid. The bench estimates capture age from measured transport bounds. These estimates cannot establish sub-ms hardware synchronization.
3. Provision /etc/roadvision/session as root mode 0600 with session_id and key (64 hex characters). Use udevadm info to confirm unique USB serials and XDS110 interface numbers 00 and 03. Resolve discrepancies before installation. Never select ports solely by enumeration order.

```bash
cd /opt/roadvision
. .venv/bin/activate
sudo bash deploy/rpi5/install_and_preflight.sh --install "$XDS_SERIAL" "$UVC_SERIAL"
# Replug, inspect symlinks and confirm the EVM remains stopped
ls -l /dev/roadvision_*
python -m scripts.hardware.validate_radar_profiles --profile config/radar_profiles/highway_long_range_150m.cfg --cli /dev/roadvision_radar_cli --reviewed-sha256 "$PROFILE_SHA256"
python -m scripts.hardware.bench_selftest --mock
# Live probe on an authorized, independently configured stationary rig only
python -m scripts.hardware.bench_selftest --live --test-chart --seconds 5 \
  --video "$(readlink -f /dev/roadvision_camera)" --cli "$(readlink -f /dev/roadvision_radar_cli)" \
  --data "$(readlink -f /dev/roadvision_radar_data)" --peer "$BLE_ADDRESS" --session "$PRIVATE_PROBE_SESSION"
# Provision a fresh session after the probe, then start vision first
sudo systemctl start roadvision-vision-worker.service
sudo systemctl start roadvision-safety-pod.service
sudo journalctl -u roadvision-safety-pod -u roadvision-vision-worker
sudo systemctl stop roadvision-safety-pod roadvision-vision-worker
```

The live probe requires an existing data stream for the radar check. An idle EVM must report a hold. Verify CPU 3 FIFO priority 20 separately from CPUs 0–2. Check 40 Hz input, 25 Hz periodic writes, max event and timer delays below 10 ms, working PPS, USB latency, stale (>35 ms) slot rejection, link-loss blanking and safe stop on loss of the writer. Test vision starvation and strict thermal withdrawal. Never extrapolate a shared-VM timing pass to BLE.

## 3. Carrier review

Run the generator and pinmux check in the runbook. Review [the constraints](../hardware/pcb/pcb_fab_constraints.yaml) and the 34 rows of placement_review.csv. The sealed DT04-2P to DT06-2S harness feeds internal J2 with pin 1 VIN and pin 2 GND. Prove the mated assembly seal. PRE_FAB_SOFTWARE_VERIFIED_PHYSICAL_GATE_OPEN covers logical connectivity and the provisional allocation only. All placements remain HOLD. Do not export to a placement machine. Confirm module internals, pin 1, lands, supplier impedance coupons, actual copper and thermal margins, transients, creepage, DRC, EMC and sealing before authorizing fab.

## 4. Fleet and compiler handoff

Follow [the local custody procedure](DAY1_FLEET.md). Keep all data offline until independent authorization. Run from a reviewed Linux or container environment with mounted input paths. The fast compiler preflight needs the pinned Model Zoo checkout. Compilation needs Model Zoo 2.20.0, DFC 3.34.0, a reviewed resolved recipe for this graph, calibrated fleet partitions and an attached 8L for measurement.

```bash
python -m scripts.hardware.ml_pipeline r34 "$CPU_REFERENCE" --weights "$WEIGHTS" --reference
bash deploy/hailo/compile_r34vd_hef.sh --model "$GRAPH" --zoo "$ZOO" --check-inputs
python -m scripts.hardware.export_hailo_calib_set --fleet --data "$FLEET" --registry "$REGISTRY" --pin "$PIN" --model "$GRAPH" --model-sha256 "$MODEL_SHA" --recipe "$RECIPE" --recipe-sha256 "$RECIPE_SHA" --zoo "$ZOO" --out "$PACK"
bash deploy/hailo/compile_r34vd_hef.sh --model "$GRAPH" --zoo "$ZOO" --recipe "$RECIPE" --pack "$PACK" --registry "$REGISTRY" --pin "$PIN" --approval "$APPROVAL" --data "$FLEET" --export-report "$EXPORT" --heads "$LOGITS" "$BOXES" --out "$FRESH"
```

Use the existing [approval schema](../tools/run10c/hailo8l.py). Bind all grants to int8_calibration, synthetic_replay.int8_calibration, hef_approval_sha256, export_report_sha256 and calibration_records_sha256 (SHA-256 of records encoded as sorted compact JSON). Generate a candidate pack under the independent calibration grant, review the records, then regenerate with the final registry pin. No circular manifest hashes. The compiler requires 6/6 raw matches on the exact submitted graph. The CPU numerical reference uses FP64 dot accumulation and cannot authorize an accelerator export. Compare held-out per-class hits, extra detections, mean latency and FPS on the device. Run full mAP, power, thermals and operator support checks independently.

**Remaining gates** include College Desktop Fluent, full-assembly MAPDL, HFSS, Fusion 360, Hailo HEF (BLOCKED_SDK_UNAVAILABLE), D2 hardware and optical extinction, thermal skin contact, VLT and glare, sensor/RF qualification, interference, PCB fab, IP67, vehicle power, WPC/BIS, driver study, ARAI, road mileage and fleet privacy/rights. Every physical item remains PHYSICAL_GATE_OPEN.
