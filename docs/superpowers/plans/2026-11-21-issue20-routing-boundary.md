# Issue 20 Routing Boundary Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Establish evidence-based R0/R2 choice regions over storage capacity and regional inflow concentration, preserving two sequential one-factor analyses before a combined map.

**Architecture:** Add an isolated Issue 20 runner that reuses the existing P4/C1 network twin, C1 assignment and shadow prices, and the Issue 11 regional-share construction. Store resumable paired replications and run metadata under a new report directory. Add a separate analysis/report builder for paired intervals, observed-cell policy map, and presentation figures.

**Tech Stack:** Python 3.13, pandas, NumPy, SciPy, Matplotlib, existing M9/M10 simulator.

**Spec:** `docs/attachments/붙여넣은 텍스트.txt` (user supplied Issue 20 instructions; copied into this repository only if available).

## Global Constraints

- Keep P4, C1 equipment, R0 assignment, R2 routing, λ, and all twin accounting rules unchanged.
- Preserve existing reports and user-owned untracked accounting files.
- Use the existing Issue 11 group-proportional regional share logic; keep national expected demand fixed.
- Mark unrun grid cells as unobserved; do not infer observations through interpolation.
- Record seed, repetition, parameters, source hashes, and commit for each execution.

## Review Focus

- Capacity rounding must reproduce exact S1 at multiplier 1.0.
- R0 and R2 must use identical scenarios, seeds, pools, C1 plan, assignment, and λ.
- Resume must skip completed (stage, cell, route, rep) rows without duplicating them.
- Noncapital-70 must preserve the original within-group shares and be labeled separately from the capital-share axis.
- An untested policy-map cell must remain blank/unobserved.

---

### Task 1: Reproduction and experiment runner

**Files:** Create `scripts/issue20_routing_boundary.py`; create `reports/issue20_routing_boundary/` outputs.

- [x] Implement CLI stages `storage`, `demand`, and `joint`, with configurable reps, years, seed, max cells, and workers.
- [x] Build shared C1 inputs, regional profiles, and rounded capacity multipliers. Verify multiplier 1.0 equals S1 exactly.
- [x] Run paired R0/R2 arms and checkpoint each replication for restart safety.
- [x] Reconcile existing S0/S1 seven-year and 2033 base/capital60/noncapital70 results against saved Issue 10/11 replays before interpreting new outputs.

### Task 2: Sequential one-factor analyses and grid selection

**Files:** Create `scripts/issue20_analyse.py`; write only new Issue 20 outputs.

- [x] Calculate paired t 95% intervals and R0/R2/indeterminate classes for all completed conditions.
- [x] Summarize single-variable trends and select a compact joint grid from pilot evidence.
- [x] Keep noncapital70 as an independent validation scenario.

### Task 3: Joint map and final artifacts

**Files:** Create `reports/issue20_routing_boundary/issue20_report.md`, CSV summaries, and high-resolution PNG figures.

- [x] Run the selected 2033 joint cells (20 cells × 30 paired reps); the full 7-year joint grid remains unrun. add boundary cells only where pilot evidence indicates a sign change.
- [x] Build a 2D observed-cell policy map and annotate missing cells.
- [x] Report accounting components and operational metrics without causal attribution.
- [x] Update `STATUS.md` with completion status and limitations.
