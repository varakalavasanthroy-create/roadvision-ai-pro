# Removable pod and wearable field checks

**PHYSICAL_GATE_OPEN** throughout. These are bench contracts and reproducible
software checks. Never drive with the dummy-load fixture. The [India dossier](compliance/india_regulatory_dossier_2026.md)
has the regulatory controls. The existing Day 1 stationary hardware lock and
D4 registry requirements still apply.

## D5 after every removal

Attach a keyed, independently retained Mount. Construct one
`OnlineMountCalibrator(mount)` per attachment and pass it to
`Fusion(..., alignment=calibrator)` for replay. The stationary fixture
still requires its independently reviewed alignment and camera extrinsics.
Do not substitute motion-derived yaw for intrinsic or radar-to-camera calibration.

* Use a straight level segment, right/forward/up IMU axes and a trusted
  independent speed. Average aligned IMUs. Gravity levels pitch and roll on
  stationary or steady samples. A hill, acceleration or bank can bias gravity.
  Pitch is unobservable relative to an unknown road grade. Reject such runs.
* Use positive closing speed (negative signed radial speed). With rigid,
  straight motion a stationary reflector has closing speed v cos(θ + δ).
  Require both flanks, median initialization, Huber residuals and ≥60%
  support. Twelve accepted epochs at least 500 ms apart seed the estimate.
  Track with 5% gain. The residual and scatter bound is a convergence
  screen, not a guaranteed error bound on public roads.
* A one-sided scene, inadequate speed or missing support cannot acquire.
  Evidence expires after two seconds. Suppress FCW until lock. Guard the
  path with an angular allowance of 10° while degraded and 0.5° after lock.
  Beyond 10° latch out until reattachment. Never carry tracks into a new lock.
  Replay fixtures with 30% moving returns locked at 11 s on all six offsets
  (±3°, ±6°, ±8°), worst absolute yaw and pitch error below 0.014°.
* Feed restraint contact and IMU magnitude into `monitor` even without video.
  Open retention, prolonged free fall or fall followed by impact invalidates
  the generation. A pothole alone is insufficient. Send CAL_DEGRADED or
  POD_DETACHED after a blank radar-blocked ICD-07 snapshot over the companion
  status characteristic. Authenticate session, identical transmit timestamp
  and status code with the D5 domain. The nRF fixture shows a peripheral
  crosshair or X only for the matching fresh withdrawal. Status cannot
  refresh the heartbeat. Never connect the private service to a Z100 directly.

## Mechanical fixtures

[Z100 manufacturer announcement](https://ir.vuzix.com/news-events/press-releases/detail/2104/vuzix-announces-general-availability-of-z100-smart-glasses)
and [support](https://support.vuzix.com/docs/z100) identify the product.
**Do not use this fixture for twilight or night driving.** The official
[Z100 model 515 user manual, p. 6](https://vuzix-website.s3.amazonaws.com/files/Content/developer-resources/User+Manuals/UltraliteUserManual--Z100.pdf)
states “Not suitable for driving in twilight or at night” in its limitations
of use. The night-pupil calculation is a headform simulation only. Obtain
written confirmation of the exact lens variant and restrictions before
considering any change of scope.

The accessible material did not establish a current clip-in single-vision
insert SKU or dimensional drawing. Treat this combination as a procurement
requirement pending written Vuzix confirmation. Do not adapt another model's
insert or infer fit from the vendor's general prescription capability.

Use the measured, fully seated insert at worst tolerance. Verify both monocular
PDs, pupil positions, prescription, lens curvature, eyelash and bridge clearance
and the entire waveguide field with an optician. The software screening targets
are engineering assumptions, not manufacturer limits.

| Fixture | PD mm | Remaining vertex mm | Temple mass difference |
|---|---|---|---|
| Z100 single-vision insert candidate | 58–70 | 10–18 | ≤4 g |
| Phase 2 custom | 56–72 | 10–20 | ≤3 g |

Require ≥1 mm residual clip clearance and eye-box margin at 5–6.5 mm pupil
diameter. Nominal glyph mask checks cover central pixels only. Measure optical
occlusion, eye relief and visibility after fitting. The [tether specification](../hardware/mechanical/pod_tether_retention_spec.yaml)
requires a 251 N minimum complete assembly at 340 g, 15 g and a factor of five.

## Power and audio

[TI SNVA681A](https://www.ti.com/lit/an/snva681a/snva681a.pdf) covers starting,
load dump and reverse protection. [Analog Devices](https://www.analog.com/en/resources/technical-articles/loaddump-protection-for-24v-automotive-applications.html)
maps historical ISO 7637-2 pulses 5a and 5b to ISO 16750-2 tests A and B.
Trace starting, dump and reversal to ISO 16750-2 §§4.6.3, 4.6.4 and 4.7,
respectively, with legacy pulse 4 for cranking. Confirm edition, severity,
generator and tolerances from controlled standards and the vehicle OEM before
lab use. The two cold and two warm corners on each bus are project inputs.
They are not universal ISO waveforms. The ideal reverse block and TVS model
cannot establish device survival.

The [hold-up addendum](../hardware/pcb/POWER_HOLDUP.md) budgets 1,474 J usable
or 53.60 s, 43.45 s after the longest cold profile at 27.5 W without recharge.
BCM17 low for more than 15 s requests service stop, journal sync, filesystem
sync and poweroff. A stable high for 200 ms cancels the timer. Do not install
the unit without adequate stored energy and an external supervisor. Filesystem
integrity, halt timing and charger behavior need power interruption testing.

[FMVSS 127 final rule, 89 FR 39686, S5.1.1 and S5.2.1](https://www.govinfo.gov/content/pkg/FR-2024-05-09/pdf/2024-09054.pdf)
specifies auditory and visual warnings for covered vehicles under the stated
conditions. Lead-vehicle operation is above 10 and below 145 km/h. This is
a design reference for an accessory. Verify ISO 15623:2013 §3.23 and the
normative warning clauses against a licensed copy before claiming conformity.
No ISO clause or FMVSS sets our PWM cadences.

The nRF5340 scope output is PWM1 channel 0 on P1.10. The existing D1-confirmed
FCW supplies direction and TTC. Caution pulses at 1 kHz for 100 ms every
second. Urgent (≤2 s) pulses at 2 kHz for 125 ms every 250 ms, beginning
on escalation, independent of user mute, glare or dimming. A common hardware
gate must cut both loads independently. The dark default, wet veto, blank
withdrawal, stale data and D2 shutdown override output. The host supports
audio only at 42.3 °C. The dummy-load board drops its shared supply there.
Do not attach an acoustic transducer directly to GPIO.

Reserve 16 mW of the 650 mW budget for a current-limited 15 mW driver and
margin. 40.081 °C is a nominal 38 °C cabin simulation bound, not a thermostat
setpoint. Verify sound pressure, audibility, latency, local heating, dimming
and cutoff with instruments. Native replay uses a 4 ms link plus 1 ms service
fixture. Real BLE timing remains open.

## Signed releases and incident data

Build in the pinned Zephyr 4.5.1 workspace with the matching west manifest
and MCUboot module. The DK has two 0x74000-byte application slots. Use
an external P-256 signing key accessible only to the isolated signer.
The configured path must exist outside the repository. Increment the
application VERSION major/minor for each production upgrade.

```sh
west update mcuboot
west build --sysbuild -p always -b nrf5340dk/nrf5340/cpuapp -d build/signed \
  glasses/phase2_reference -- -DSB_CONF_FILE="$PWD/glasses/phase2_reference/sysbuild-ota.conf"
python -m pod.ota.signed_bundle_verifier cpuapp /secure/public.ed25519 /staging/glasses --floor 7
python -m pod.ota.signed_bundle_verifier rpi5 /secure/public.ed25519 /staging/pod --floor 7
```

The floor above is an example. Read the last accepted counter from trusted
storage. Sign the domain `RoadVision/release/v1`, a zero byte, then canonical
sorted compact JSON containing target, strictly increasing integer version
and a sha256 map by filename. Use raw Ed25519 public key and signature bytes,
`manifest.json` and `manifest.sig`. MCU payload is app.signed.bin. The
outer signature complements the MCUboot P-256 image check. Pin the signer,
verify the image version and test swap/revert before confirming. Provisioning,
on-air transfer, boot confirmation, debug lock and protected monotonic
storage still require hardware integration. No keys or images ship here.

On Pi provision a root-owned directory with a known-good A slot once.
Use Updater.install with the complete intended payload and a bounded isolated
health probe. Each slot contains only the submitted files (detector.onnx,
detector.hef or roadvision.service). The probe must validate D4, graph,
service compatibility and failure behavior. On startup resolve through
Updater.recover before launching any service. An interrupted pending trial
reverts with the high-water mark retained. Protect state against offline
replacement. Neither signed bytes nor a health result grants model approval.

Use IncidentRing.record on a separate authorized recorder worker with a
dedicated 32-byte device key and authenticated post-fusion metadata. Capture
at 40 Hz with gravity-corrected forward acceleration. Freeze on deceleration
above 0.6 g or urgent FCW. AES-256-GCM seals records, then authenticates the
ordered 60-second snapshot. Keep only sealed data, destroy expired keys,
never reuse an authorization after withdrawal, and keep recording off by
default. No footage, coordinates, identifiers or cloud upload path.
