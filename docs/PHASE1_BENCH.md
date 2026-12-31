# Phase 1 electrical bench and Phase 2 reference build

**PHYSICAL_GATE_OPEN** · **Assistance disabled** · **Bench only**

The Raspberry Pi 5 (8 GB) and the Vuzix Z100 are temporary integration targets. [Architecture C and D1–D6](SRS_ARCHITECTURE_C.md) still govern the product. No person should wear the display during testing. Keep the vehicle disconnected, RF disabled and the optics unpowered. Use fused supplies, level conversion, a common reference and an independent emergency disconnect. Confirm board revisions, connector orientation, logic levels and pin ownership before wiring. Use [the lab checklist](STAGE_1_5_BENCH_PACKAGE.md) to record actual evidence.

See the [integrated runbook](HARDWARE_BRINGUP_RUNBOOK.md) for the additional Ethernet, UVC exposure, inference, power monitor and combined self-test paths. The individual commands here remain isolated probes.

## PHASE1_BENCH_PINMAP

Use BCM numbering on the Raspberry Pi 5. The physical header positions are given separately. Check the active device tree and the RP1 GPIO device with `gpioinfo`. Linux device numbering can change. Never drive the Pi GPIO with 5 V.

| Device | Link and pins | Bench behavior |
|---|---|---|
| AWR2944EVM, TI mmWave MCU+ SDK OOB | USB CLI 115200, data 921600, 8N1 | Passively observe CLI and parse binary data. No profile commands or RF start. Use the USB option. RJ45 framing is outside this adapter. |
| Arducam B0498 IMX585 | USB 3, UVC via V4L2 | Isolated synthetic chart only. Discard pixels, report dimensions, stride and optical health. The driver must still establish exposure midpoint, HDR and flicker mode. |
| MAX-M10S | Pi TX 14 pin 8 → module RX, RX 15 pin 10 ← TX, PPS 18 pin 12 | Verify `/dev/ttyAMA0` maps to the header, disable the serial console, retain the project series resistor. Decode checksummed UBX NAV-PVT amid NMEA. Count PPS edges separately. |
| Brow and chassis ICM-42688-P | SPI0 CE0 8 pin 24, CE1 7 pin 26. SCLK 11 pin 23, MOSI 10 pin 19, MISO 9 pin 21. INT1 22 pin 15 and 23 pin 16 | Two cold dedicated sensors, internal nominal 200 Hz, ±16 g, ±500 °/s. Both on the Pi fixture for timing tests. External 32.768 kHz retiming, axis alignment and yaw calibration require separate verification. |
| VEML7700 | I2C1 SDA 2 pin 3, SCL 3 pin 5, address 0x10 | High range gain 1/8 and 25 ms integration. Report linear lux, reject saturated counts. |
| TMP112 pair | Same bus, 0x48 core, 0x49 housing. ALERT active-low 24 pin 18 and 25 pin 22, appropriate external pull-ups | Continuous normal mode, read-only. Confirm external thresholds and polarity. These are pod temperatures. They cannot substitute for skin-contact sensors. |
| Raspberry Pi AI Kit | PCIe M.2 HAT+, Hailo-8L | Identify the attached device with HailoRT. No model activation. The optional Orin Nano Super requires its own pin map and runtime qualification. |

## Run in order

1. Use a clean Python 3.11+ environment. For CI, install `python -m pip install -e ".[dev]"`. Run `python -m pod.bench` first. It requires no radio, boards, API keys, vendor runtime, third-party images or checkpoints. The sample hazard is injected independently of detection. A simulated wet withdrawal blanks the mock framebuffer. Synthetic PPS and USB arrival times never grant clock lock.
2. On the isolated Pi, enable SPI0, I2C1 and the header UART using the board OS. Check device permissions and stable USB identities. Install `python -m pip install -e ".[bench]"` in a dedicated environment. Provide a reviewed OpenCV V4L2 build for camera tests. Verify the official Pi AI Kit installation separately before probing HailoRT. Run the commands below individually after verifying device names. The sensor command writes IMU and ALS configuration. Power-cycle the fixture before repeating. The camera command requires a stationary test chart with no people, plates or public imagery.
3. Inspect every output, including missing data, rejected frames, PPS intervals, dropped events, samples per second and the number of pairs. A successful command means acquisition returned. It cannot demonstrate qualification. A data-ready timestamp is a Linux GPIO edge, not a calibrated exposure or chirp timestamp. Fresh data must meet the [ICD-03 clock](icd/ICD-03_gnss_to_clock_service.md) and [D6 pose](icd/ICD-04_dual_imu_pose.md) contracts. Hold on an alert, nonzero loss, uncalibrated axis, unverified time or unexpected configuration.
4. Use the independent [bench sheets](../validation/bench_stage1_5/sheets.md) for fault injection. Keep raw sensor data, model files and private logs off Git.

```sh
python -m pod.bench serial --cli /dev/ttyACM0 --data /dev/ttyACM1 --gnss /dev/ttyAMA0 --baud 9600
python -m pod.bench sensors --chip /dev/gpiochip0
python -m pod.bench camera --video /dev/video0 --test-chart
python -m pod.bench hailo
```

The [serial decoder](../pod/bench/streams.py) expects the TI magic 02 01 04 03 06 05 08 07, a 40-byte little-endian header, subframe zero, payload-only TLV lengths, float32 x/y/z/radial-velocity type 1 and int16 SNR/noise type 7 in tenths of a dB. Trailing padding may align to 32 bytes. It converts radial velocity to closing positive. It rejects inconsistent counts, duplicate TLV types and replayed frames. Confirm this dialect against an authorized EVM capture and document the SDK revision. No FCW or wet inference follows from a raw return. Establish a calibrated, tracked reference first. At 921600 baud 8N1 and 40 Hz, the data budget is 2,304 bytes per frame before margin. Track overflow and disable optional TLVs in a separately qualified profile if necessary.

## Z100 companion boundary

[companion.py](../pod/bench/companion.py) defines **RoadVision-owned** GATT UUIDs for a paired companion. They are unrelated to any proprietary Z100 GATT characteristics. Do not flash or send raw commands to the Z100. The live Bleak probe accepts only a critical, empty withdrawal. The SIL receiver verifies a session-bound 64-byte ICD-07 snapshot and 32-byte HMAC, freshness and sequence. It produces row-major MSB-first 640 × 480 monochrome pixels, 80 bytes per row. Light bits represent green. Confirm a negotiated ATT MTU of at least 99 bytes and acknowledged writes on an encrypted, authenticated companion connection. Provision sessions and clock alignment outside the packet. Call the receiver's `tick` independently of traffic and clear the display on loss of control or disconnect.

The synthetic chevron test uses a provisional 30° diagonal and a 5° central exclusion. The angular conversion, latency and optical extinction are unverified. The official [Vuzix Android integration](https://github.com/Vuzix/ultralite-sdk-android/tree/031059135813437faccbeaac85055c7065f8825a) requires a compatible Android device, Vuzix Connect and the vendor SDK agreement. The SDK and Android display sink are excluded pending that integration. An independent D2 cutoff cannot be established by a BLE acknowledgement. The Z100 remains ineligible for road use.

## PHASE2_REFERENCE_BOARD_PENDING_CUSTOM_PCB

Use a separate Nordic `nrf5340dk/nrf5340/cpuapp` and [reference application](../glasses/phase2_reference/). No Z100 firmware is involved. This build uses the application core only. Network-core BLE and production pairing remain unqualified.

| Fixture | Reference connection |
|---|---|
| TMP112 | I2C1 SDA P1.02, SCL P1.03, address 0x48. One-shot conversion starts in an independent thread. |
| INA219 bench monitor | I2C1 address 0x40, 100 mΩ total supply shunt, 100 µA current LSB. Missing, zero or over-budget readings latch off. |
| SPI logic analyzer | SPI4 mode 0, 8 MHz, SCK P1.15, MOSI P1.13, CS P1.12. 128-byte one-bit tiles. No vendor panel initialization. |
| Load request | Active-high P1.06, external pull-down. Default build always low. |
| Interlock | P1.08 (Arduino D6), active high with pull-down. A latched external supervisor must also cut power independently on thermal or rail faults. Low, disconnected or read error latches shutdown. |
| Progress | P1.07 toggles after successful SPI transactions. Use an independently powered edge watchdog ANDed with load request. |
| Deadman | DK SW0 must be observed released, then held, in the separate dummy-load build. Use a resistor and scope only. |

The fixture reuses the thermal ladder. At 41.5 °C the electrical test halves the number of set bits once. At 42.3 °C audio-only mode removes the display request. At 43.0 °C shutdown latches. An invalid reading, sample older than 100 ms, stalled loop, SPI or GPIO failure latches the output off. The project budget sums 5 ms external watchdog, 1 ms switching and 2 ms optical decay. This **8 ms budget is modeled** from a fault trigger. It excludes sensor conversion delay. Confirm with independent power gating, current measurement, a scope and a photodiode. A single TMP112 and a GPIO do not implement the production dual-contact or independent cutoff requirements.

Use [Zephyr 4.5.1](https://github.com/zephyrproject-rtos/zephyr/tree/4e66dbffab0d56bca34990519c5d1cdcc98dcf36), west 1.5.0 and [Zephyr SDK 1.0.1](https://github.com/zephyrproject-rtos/sdk-ng/releases/tag/v1.0.1) with the GNU Arm toolchain. In a Zephyr workspace sync the pinned `hal_nordic`, `cmsis` and `cmsis_6` modules. Set `RV` to this repository's absolute path. Use separate build directories.

```sh
west build -b nrf5340dk/nrf5340/cpuapp -d dark "$RV/glasses/phase2_reference"
west build -b nrf5340dk/nrf5340/cpuapp -d load "$RV/glasses/phase2_reference" -- -DCONFIG_RV_DUMMY_LOAD=y
west build -b native_sim/native/64 -d native "$RV/glasses/firmware_zephyr"
native/zephyr/zephyr.exe
```

## Remaining release inputs

Follow [D4](RUN_10E.md), [the Run 10G experiment](RUN_10G.md) and [Stage 4.5 checks](../tools/run10c/hailo8l.py). No new Hugging Face weights, public data, auto-label models or calibration sets are authorized by this bench build. IP-011 applies to all derivatives. The earlier 109/120 checkpoint stays offline. The [HailoRT interface](../pod/perception_interfaces.py) needs a separately reviewed HEF, exact input/output ABI, measured power, latency and recall before use. The [Pi kit guide](https://www.raspberrypi.com/documentation/accessories/ai-kit.html) and [Hailo examples](https://github.com/hailo-ai/hailo-rpi5-examples) are integration references only.

No physical, supplier, certification or desktop release gate is closed by a build or a SIL test.
