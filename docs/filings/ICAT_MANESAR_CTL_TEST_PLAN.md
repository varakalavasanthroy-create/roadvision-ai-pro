# RV-23 · ICAT Manesar component test request

**PHYSICAL_GATE_OPEN** · Laboratory quotation and qualification plan

Request an agreed design verification plan from ICAT Component Test Lab.
The [CTL facility brochure, pp. 2–3](https://drive.google.com/file/d/1kI7kB3r7z6Dh_skNBj6P-KVWeBjP6KMM/view)
identifies equipment. Confirm current capabilities, accreditation, available
fixtures and test methods with the laboratory before booking.

| Sample register | Required before exposure |
|---|---|
| Removable exterior pod | Sample IDs, mass, mounting orientation, tether, radome finish, seal lot, harness, mated and capped connectors |
| Indoor eyewear and power assemblies | Separate IDs, wearable-specific limits, power state and safe dummy loads. No human wear during stress |
| Configuration | Drawings, BOM, build hashes, initial photos, functional baseline, calibration, sample allocation, unexposed control and chain of custody |

## Requested procedure

Agree the standard and edition, severity, duration, powered state, axes, sample
count, measurement uncertainty and stop criteria per row. Record lab witness,
time series, deviations and signed report ID. All results are PHYSICAL_GATE_OPEN.

| Exposure | Method to agree with lab | Inspect and decide |
|---|---|---|
| Combined vibration and temperature | Check fixture plus DUT force against the 1,000 kgf shaker capability. Agree resonance survey, axes, PSD and chamber profile | No loosened latch, unsafe detachment, intermittent supply or undetected boresight shift. Recheck calibration after remount |
| Cyclic temperature and humidity | Agree ramps, dwell, condensation and powered transitions. Log temperatures and sensor state | Inspect fogging, insulation, thermal inhibition, recovery and any unintended output |
| Water spray | Agree IP55 or IP65 scope and IPX5 jets with lab. Photograph connectors before and after | Document witness media, internal ingress, insulation and operation after drying per agreed method |
| Dust | Confirm IP5X or IP6X chamber method and pressure condition separately | Inspect seal path, particulate ingress and thermal performance against selected class |
| Salt spray | Agree concentration, time, mounting and recovery interval | Inspect corrosion, connector resistance, fasteners and tether integrity |
| Xenon weathering | Atlas Ci4000 Xenon Arc Weather-O-Meter. Agree filters, irradiance, dose and humidity cycle | Compare optical transmission, coating wetting, seal cracking and radome loss with control |

**IP67 requires a separate plan.** Confirm IP6X and arrange IPX7 immersion
with an appropriately scoped lab. Agree immersion depth, time, conditioning
and acceptance criteria before testing. Neither spray nor a brochure establishes IP67.

- [ ] Measure the baseline and repeat after each exposure. Test watchdog blanking, urgent warning priority, thermal cutoff, leakage and radar alignment in a safe fixture.
- [ ] Stop on hazardous heating, energized ingress, loss of retention or unexpected display. Quarantine affected samples and open a corrective action before retest.
- [ ] Reconcile serials, photographs, calibration certificates, raw traces, failed runs and signed reports. Obtain lab and independent safety dispositions before any qualification claim.
