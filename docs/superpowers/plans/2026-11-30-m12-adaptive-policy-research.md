# M12 Adaptive Policy Research Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Determine whether operational-state-driven policy changes add measurable, reproducible value beyond the selected fixed policy under the existing 8-hour inspection and accounting contract.

**Architecture:** Reuse the M12/NetTwin event simulator and existing policy definitions. Keep new pilot runs in isolated report directories; first verify the assignment-preserving R0 control and event-driven calibration prototype, then run a small paired routing evaluation. Only expand to adaptive policy evaluation if the independent pilot clears a practical value gate; do not claim active recalibration or adaptive investment value without timestamped labels and suitable economics.

**Tech Stack:** Python 3.13, NumPy, pandas, pytest, existing NetTwin and M12 modules.

**Spec:** User request in `docs/reviews/m12_policy_selection_prevalidation_review.md` and the pasted task specification; accepted scope: staged, evidence-gated execution.

## Global Constraints

- Pack precision inspection F and module inspection M remain fixed at 8 hours; inspection duration is not a policy variable.
- Preserve existing P4, R0/R2, Legacy/Recal, I0-I3, T2/T3 definitions and official results.
- Do not use labels before inspection completion; calibration and evaluation physical groups must be disjoint.
- Apply common accounting, terminal inventory, and cost treatment to every compared arm.
- Do not use existing 4h/6h results in the new study's conclusions.
- Never overwrite or remove the pre-existing untracked review, code, tests, or report files.
- Stage 4 (2027-2033) runs only if independent small-scale evaluation identifies material benefit.
- Commit and push only files created or changed for this study; record any inability to push.

---

### Task 1: Freeze the prior-evidence and provenance inventory

**Files:**
- Read: `STATUS.md`, the requested handoff and review documents, existing M12/NetTwin code, preflight reports, study manifests and raw results.
- Create: `reports/m12_adaptive_policy_research/<run-id>/evidence_manifest.json`
- Test: N/A (read-only provenance audit)

- [ ] Record branch, HEAD, remote-tracking state, tracked diff, untracked paths, and hashes of all inputs used.
- [ ] Reconcile Study 3 standalone and final factorial manifest inputs, commit, seed/draw fingerprints, terminal-value treatment, and accounting; report any unresolved mismatch without changing either result.
- [ ] Record existing T2/T3 definitions and identify which new choices (if any) vary by observed state and decision time.

### Task 2: Verify the routing control and online recalibration prototype

**Files:**
- Review: `src/battery_triage/m9_twin/network_twin.py`, `src/battery_triage/m12_ops/online_recalibration.py`
- Test: `tests/test_issue20_m12_routing.py`, `tests/test_online_recalibration.py`
- Preserve: all files already modified or untracked before this task.

- [ ] Run the focused existing tests and record exact command/output.
- [ ] Confirm preserved-assignment R0 routes to C1 when feasible and only searches a nearest open fallback when C1 is blocked; confirm legacy R0 remains unchanged.
- [ ] Confirm calibration accepts only completed events, rejects calibration/evaluation group overlap and duplicate groups, and exposes qhat only to later decisions.
- [ ] Record that this prototype has no M9 event-stream integration and that selective P4 samples do not establish exchangeable coverage.

### Task 3: Independent paired routing pilot

**Files:**
- Use: `scripts/issue20_m12_routing.py`
- Create under: `reports/issue20_m12_routing/m12_adaptive_preflight_20261130/`
- Create under: `reports/m12_adaptive_policy_research/m12_adaptive_preflight_20261130/`

- [ ] Run the predeclared A and B representative conditions for 2033 with arms R0_OFF, R0_ON, R0P_ON, R2_OFF, R2_ON, 30 paired replications, and a seed not present in prior Issue 20 manifests.
- [ ] Run the prior policy-transition candidate (storage 1.0×, regional share 0.495) as a separate five-pair exploratory check; label it exploratory and do not treat its interval as a general boundary estimate.
- [ ] Preserve raw replications, center results, summaries, assignment changes, accounting residuals, run command, source/input hashes, and pair identity.
- [ ] Report pure skip-full, legacy fallback, and R2 congestion contrasts with 95% paired confidence intervals, wins, absolute arm means, and full cost/value decomposition.
- [ ] Treat this as a one-year routing-control evaluation, not proof of a seven-year adaptive selector.

### Task 4: Apply the expansion gate and write research reports

**Files:**
- Create: `docs/reviews/m12_adaptive_policy_final_review.md`
- Create: `docs/reviews/m12_research_novelty_and_contribution_review.md`
- Create/append: `reports/m12_adaptive_policy_research/m12_adaptive_preflight_20261130/`
- Modify only if evidenced: `STATUS.md`, `reports/ledger.csv`, `docs/reviews/final_research_synthesis_and_presentation_guide.md`

- [ ] Compare each observed-state policy candidate with the best fixed policy on held-out seeds; disclose decision cadence, switching costs, and any lack of supported transition rule.
- [ ] If no independent operational benefit is supported, stop before 7-year simulation and issue a C or conditional finding with concrete evidence gaps.
- [ ] If benefit is supported, define and freeze a state rule, decision cadence, and scenarios before independent evaluation; only then run 2027-2033 paired validation with common accounting and appropriate T2/T3 controls.
- [ ] Report absolute values, comparator, difference, 95% confidence interval, and replication count; mark every unrun comparison explicitly.
- [ ] Do not change final presentation conclusions unless the new evidence supports that change.

### Task 5: Verify, reconcile, and deliver

**Files:**
- Review exact diff and ensure all pre-existing worktree materials remain intact.
- Update only study-specific entries in `STATUS.md` and `reports/ledger.csv` after results are finalized.

- [ ] Run focused tests and accounting/provenance checks required by the implemented scope.
- [ ] Check for 8-hour settings, no future-label access, paired identifiers, terminal accounting, and report-to-CSV consistency.
- [ ] Stage explicit study-related paths only, commit to `yehoon`, and push only after confirming the remote target and current branch ancestry.
- [ ] Report commit and push result, including any uncommitted pre-existing files intentionally left untouched.
