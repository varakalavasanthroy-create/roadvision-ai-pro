# GOV-01 · Independent review before release

**OPEN** · [Discrepancy register](DISCREPANCY_REGISTER_V2.md) · [Active owners](../.github/CODEOWNERS)

The repository has a single active owner. Keep development review possible.
Complete the following before Stage 11.5 or release freeze, whichever comes first.
A green build or a routing rule cannot sign on anyone's behalf.

| Independent role | Decision and evidence required | Reviewer / date / reviewed commit / evidence URL |
|---|---|---|
| Safety Assessor | Trace hazards to D1–D6, inspect negative controls, residual risk and every open physical gate | Unassigned |
| Embedded Safety Reviewer | Review D2 limits, watchdog extinction, display priority, MCUboot rollback and board evidence | Unassigned |
| Cybersecurity Reviewer | Review authenticated handover, replay and key lifecycle, OTA, incident access and CI permissions | Unassigned |
| Licensing Reviewer | Reconcile exact source and weight rights, IP-011, D4, notices, erasure and transfer authority | Unassigned |

## Activation and acceptance

- [ ] Record identities, write access, independence from authors and conflicts. Nominate alternates. Require a signed disposition from every applicable role.
- [ ] Replace the placeholders below in a separate reviewed ownership change. Check every existing specific pattern because the last matching CODEOWNERS pattern wins. Retain default coverage. Validate reviewer requests on a test PR.
- [ ] Inspect the live rules for main. Require PRs, non-author review, stale-review dismissal after changes, approval of the last push, required checks and resolved conversations. Check bypass settings. Record a rejected self-approval attempt and the rules export.
- [ ] Where several owners share a line, one GitHub code-owner approval may suffice for routing. Collect **each** required disposition independently. Reopen affected reviews on new commits.
- [ ] Archive the PR SHA, CI URLs, safety case, decision log, objections, corrective actions and reviewer attestations. A rejection, absent evidence or unassigned role blocks GOV-01 closure. Only the accountable owner records closure after independent review.

### Proposed slots for .github/CODEOWNERS

These examples are inactive. Replace each token with a verified user or team.

```text
# /docs/SRS_ARCHITECTURE_C.md @SAFETY_ASSESSOR
# /docs/RTM_V2.csv @SAFETY_ASSESSOR
# /virtual_gates/ @SAFETY_ASSESSOR
# /glasses/ @EMBEDDED_SAFETY_REVIEWER
# /pod/bench/ @EMBEDDED_SAFETY_REVIEWER @SAFETY_ASSESSOR
# /protocol/ @CYBERSECURITY_REVIEWER @EMBEDDED_SAFETY_REVIEWER
# /pod/ota/ @CYBERSECURITY_REVIEWER
# /scripts/check_license_firewall.py @LICENSING_REVIEWER
# /config/approved_commercial_stack.yaml @LICENSING_REVIEWER
# /docs/DATA_PROVENANCE_MANIFEST.json @LICENSING_REVIEWER
# /.github/ @CYBERSECURITY_REVIEWER @LICENSING_REVIEWER
```
