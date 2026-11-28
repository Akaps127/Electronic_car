# Study 2 M12 Reliability Policy Selection Implementation Plan

> **For agentic workers:** Use the inline execution workflow; steps use checkbox syntax for tracking.

**Goal:** Connect paired Study 2 legacy and recalibrated prediction pools to the validated M12 national operating twin and report the conditions where each inspection policy is economically justified.

**Architecture:** Preserve the existing Study 2 P4 and M9 prediction/calibration rules. Add only pool identity metadata needed to prove battery/truth pairing, then add a dedicated M12 runner that fixes national exogenous arrivals and pool draw streams across P0, P4-Legacy, and P4-Recal. Store all outputs in an isolated `reports/study2_m12_ai_reliability/` directory, summarize paired effects and accounting, and document incomplete or uncertain comparisons without extrapolation.

**Tech Stack:** Python 3.13, pandas, NumPy, SimPy, pytest, matplotlib, existing M9/M12 network twin.

**Spec:** User-pasted request `# 연구 2 확장 — M12 운영형 디지털 트윈 기반 AI 예측 신뢰도별 검사·판정 정책 선택` (2026-11-28).

## Global Constraints

- Work only on the existing `yehoon` branch; do not create a branch/worktree, change `main` or `geonho_share`, or push.
- Preserve existing P0/P4 policy definitions, M12 routing/skip_full implementation, and existing experiment outputs.
- Use latest accounting logic and record exact input pairing and random-stream scope.
- Do not use future labels, test SOH in policy decisions, or future operations/profit when choosing a policy.
- Do not add Study 3 equipment-investment optimization or new AI models.
- Add required tests, run the full regression suite, update STATUS.md and reports/ledger.csv, then make a local commit.

---

### Task 1: Establish Study 2/M12 paired pool interface

**Files:**
- Modify: `src/battery_triage/m9_twin/pool.py`
- Create: `tests/test_study2_m12_pool_pairing.py`
- Create: `scripts/study2_m12_ai_reliability.py`

- [x] Preserve `battery_id` and SOC metadata for each generated M9 pool row.
- [x] Add a pairing validator requiring identical battery IDs, SOH, module-derived truth, BMS state, and dataset across candidate pools while allowing prediction quantiles and decision values to differ.
- [x] Extract legacy and recalibrated predictions on the same held-out physical groups and SOC, using the existing handoff adapter.
- [x] Run focused unit tests and existing Phase 4 adapter tests.

### Task 2: Implement paired national policy runner

**Files:**
- Modify: `scripts/study2_m12_ai_reliability.py`
- Test: `tests/test_study2_m12_pool_pairing.py`

- [x] Use the validated C1 equipment/λ inputs, finite S1 storage, R2, `skip_full=True`, and latest accounting.
- [x] Separate exogenous inflow and pack-sample RNG from service-failure RNG; assert arrival counts, pool draw indices, and battery-ID traces match.
- [x] Run P0, P4-Legacy, and P4-Recal over representative losing, winning, and uncertainty cases: 5 paired pilot repetitions then 30 repetitions.
- [x] Save raw paired rows, policy metrics, economic contrasts with 95% paired t intervals and win rates, manifest, and validation checks.

### Task 3: Validate operational interactions and M12 look-ahead

**Files:**
- Modify: `scripts/study2_m12_ai_reliability.py`
- Create: `tests/test_study2_m12_m12_forecast.py`

- [x] Compare legacy-vs-recalibration effects under R0/R2 and skip_full ON/OFF at representative conditions, keeping equipment and λ fixed.
- [x] From the same M12 snapshot, evaluate legacy and recalibrated candidates over a shared forecast horizon, then score the selected policy on independent streams.
- [x] Record forecast selection value, forecast-versus-held-out ranking, and same-state restoration/accounting invariants.

### Task 4: Long-term validation, report, and closeout

**Files:**
- Modify: `scripts/study2_m12_ai_reliability.py`
- Create: `docs/reviews/study2_m12_ai_reliability_policy_selection_review.md`
- Create: `reports/study2_m12_ai_reliability/` outputs and figures
- Modify: `STATUS.md`
- Modify: `reports/ledger.csv`

- [x] Run the selected 2027–2033 paired cases and summarize yearly and cumulative operating outcomes plus itemized net-value components.
- [x] Produce reliability/economic, crowding interaction, routing interaction, forecast value, and long-term figures.
- [x] State selection rules only for independently validated conditions; preserve uncertainty/defer categories where evidence is inconclusive.
- [x] Run requested full regression and M12/Issue 20 checks; verify accounting identities, pairing manifests, and future-information boundaries.
- [x] Update status and append unique ledger IDs, then commit locally on `yehoon`.

