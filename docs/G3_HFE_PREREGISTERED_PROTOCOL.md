# G3 human-factors protocol for preregistration

**Stage 10B proposal.** No participant enrollment, ethics clearance, registration or G3 qualification has occurred. Local statistical fixtures carry SIL_HARNESS_PASS only. G1 and G2, approved ethics and data protection review, written informed consent, staff training and a locked protocol are prerequisites to formal G3. Hold G4 until independent G3 acceptance.

## Participants and design

Recruit at least 40 evaluable licensed Indian drivers aged 20–65. Stratify recruitment and randomized sequences by magnetic Rx insert use. Include both no-insert drivers and clinically appropriate inserts in the −12.0 D to +6.0 D range. Record age band, prior simulator exposure and corrected visual eligibility. Use pseudonymous IDs, restricted storage and consent-governed retention. No raw cabin audio. Participation is voluntary, with withdrawal available without penalty.

Compare the same clear optical path with cues off versus assisted, within each participant, across clear, glare, night and fog scenes. Use balanced randomized condition order and counterbalanced cue order within Rx strata. A statistician generates and seals the allocation and scene seeds before enrollment. Match hazard onset geometry, surface, speed, ambient illumination and traffic density using alternate scenes to limit learning. Include practice, neutral driving between blocks and washout until adaptation, symptoms and tracking return to the prespecified baseline. Do not coach responses.

Use an instrumented simulator, calibrated optometry fixtures, independently validated eye tracking, lane telemetry, pedal input and synchronized GPIO and photodiode records. Verify fit, focus, gaze calibration, device revision, dropout limits and clock alignment before each block. Mask condition labels for outcome scoring. No inference of gaze from the road camera.

## Safety and completeness

Screen and monitor simulator sickness before and after each block and on request. Stop for withdrawal, symptoms, distress, lost tracking, unsafe behavior, a visible critical fault or equipment failure. Blank the display, record the event and refer it to the study safety lead. Any retained critical-fault frame stops the study pending independent review. Preserve safety incidents separately under the approved reporting basis.

Lock exclusions before unblinding. Record opt-outs, withdrawals, tracking loss, incomplete pairs and reasons by randomized arm and stratum. Remove withdrawn trial data, retain only an authorized withdrawal log and replace within stratum if needed. No imputation, post-hoc deletion or exclusion of poor performance. Missing hazard responses count as misses and block acceptance until resolved under the approved endpoint rule. Log missingness and run an independent sensitivity review. Duplicate IDs, incomplete retained pairs, unlogged withdrawals, an absent stratum or insufficient evaluable drivers yield INCONCLUSIVE. A retained visible critical frame yields FAIL even if the cohort is incomplete.

## Prespecified analysis

Fix the powered sample size before recruitment. Forty is an initial floor. Obtain independent approval of clinically meaningful SDLP and workload margins, paired variance assumptions, desired joint power, attrition and stratum allocation. Use paired noncentral t power calculations or validated simulations for all co-primary outcomes. Take the larger of 40 and the approved requirement. The master plan supplies no numerical non-inferiority margins. The evaluator requires both margins as inputs. The 0.05 m and 5 point values in tests are synthetic examples only.

One independent observation per driver. Use one prespecified paired summary per condition, matched hazards and a common response definition from hazard onset to the first correct braking response. Calculate within-pair differences before averaging conditions equally within drivers. Report individual condition and Rx stratum summaries, withdrawals and protocol deviations separately. Compare all required endpoints jointly, without selecting a favorable subset.

| Endpoint | Locked acceptance rule |
| --- | --- |
| Mean glance | Average display-directed gaze duration per condition, then driver, then cohort, strictly <1.0 s |
| Longest glance | Every individual valid glance strictly <1.5 s |
| Hazard response | Mean reference minus aided paired improvement ≥250 ms. Report the one-sided lower 95% confidence bound separately. |
| SDLP | Compute within-segment standard deviation of lateral position in metres using matched valid segments. Upper one-sided 95% bound on aided minus reference strictly below the approved margin. |
| NASA-TLX | Use the same unweighted 0–100 workload score after each block. Upper one-sided 95% bound on aided minus reference strictly below the approved margin. |
| Critical faults | Every condition includes monitored critical-fault exposure. Zero visible residual frames. |

For each non-inferiority endpoint test H₀ that the mean paired increase is at least the approved margin against a smaller increase. At one-sided α = 0.05 use mean + t(0.95, n−1) × sample SD / √n. Equality fails. Enforce both tests as an intersection-union decision. Check independent drivers, residual distribution and outliers before inference. Escalate violations for independent review without changing the primary analysis. The deterministic fixture treats zero spread as the limiting constant observation.

The [evaluator](../validation/hfe_g3/g3_stats_evaluator.py) emits Section 5.5 records. The denominator is evaluable drivers except for the enrollment check. For paired bounds the uncertainty field carries the one-sided statistical half-width. Zero reflects exact synthetic inputs only. Formal G3 needs calibrated instrument uncertainty, a frozen data dictionary, approved power and margins, audit of all events, a reproducible analysis archive and independent signatures.
