# Final Research Consolidation and GitHub Update Plan

> **For agentic workers:** Execute inline from this plan with review checkpoints. Preserve all existing official results and unrelated team work.

**Goal:** Consolidate the battery triage studies, M12 implementation boundary, policy selection evidence, and research limitations into two review documents and update the existing guide, status, and ledger before publishing the authorized changes to `yehoon`.

**Architecture:** Research evidence remains in source reports, raw outputs, and manifests. The new consolidation document provides the evidence-linked narrative; the policy guide provides scoped decision rules. Existing official results remain immutable, while exploratory follow-ups are labeled separately.

**Tech Stack:** Markdown, CSV, Python/pandas for read-only numeric reconciliation, Git.

**Spec:** User attachment `붙여넣은 텍스트.txt` (final research consolidation and GitHub update instructions).

## Global Constraints

- Do not run a new large-scale simulation.
- Do not modify `main` or another teammate's branch.
- Preserve official experiment results and historical handoff records.
- Distinguish modeled operating profit, terminal values, and NPV.
- Keep Active Learning as conditional exploratory work, not a proven core contribution.
- Push only after source/data reconciliation, document audit, and clean diff review.

---

## File Map

- Create `docs/reviews/final_research_consolidation.md`: integrated study narrative, methods, results, contribution, and limitations.
- Create `docs/reviews/final_policy_selection_guide.md`: condition-scoped policy table and unresolved choices.
- Update `docs/reviews/final_research_synthesis_and_presentation_guide.md`: current evidence, slide guidance, and appendix/QA separation.
- Update `STATUS.md`: current research and release status.
- Update `reports/ledger.csv`: only verified missing follow-up results, without duplicate IDs.
- Update relevant README/research index with links to the new documents.
- Add a dated handoff pointer only if an existing handoff index exists; keep prior handoff content unchanged.
- Preserve and include the pending 2026-12-02 equal-budget pilot source, raw outputs, manifest, review, status, and ledger changes from this workspace.

## Tasks

### Task 1: Reconcile repository and collect evidence

- [x] Fetch and record `yehoon`, `main`, and `geonho_share` ancestry and remote divergence.
- [x] Confirm the prior workspace changes belong to this requested research update and preserve them.
- [x] Reconcile Study 1, Study 2, Study 3, M12 integration, equal-budget pilot, ledger, and status against their source reports, raw files, and manifests.
- [x] Record unresolved standalone/factorial C1 NPV comparability without choosing a cause.
- [x] Confirm the referenced 2026-11-26 handoff file exists before linking it; if absent, mark it unavailable and cite the available synthesis guide instead.

### Task 2: Draft evidence-linked documents

- [x] Write the final research consolidation with a Mermaid flow from SOH uncertainty through P4, routing, investment, and M12 evaluation.
- [x] Include a formal/exploratory experiment matrix with scope, controls, conditions, result, limitations, grade, and sources.
- [x] Separate inherited methods, project implementations, and newly established experimental findings.
- [x] Write the policy guide with only experimentally supported condition-specific choices and explicit unknowns.
- [x] Update the presentation guide to separate main slides, Q&A evidence, appendix experiments, limitations, and future work.

### Task 3: Update project tracking and cross-links

- [x] Update `STATUS.md` from the verified current evidence.
- [x] Reconcile experiment IDs and append only nonduplicated, source-backed metrics to `reports/ledger.csv`.
- [x] Add links from the existing research README/index to both new documents.
- [x] Keep older handoff documents unchanged; add a pointer only through an existing index or a new dated handoff if required by the repo convention.

### Task 4: Audit and publish

- [x] Run source-number checks for every headline value, unit, denominator, and comparison baseline.
- [x] Review the new documents against the attached requirements and preserve unresolved items as unresolved (blind audit passed after one wording correction).
- [x] Review `git diff --check`, tracked and untracked files, `.gitignore`, large-file status, and accidental secrets.
- [ ] Commit the scoped changes on `yehoon`, preserving official history.
- [ ] Verify `origin/yehoon`, push without force, then confirm local and remote HEAD and final worktree state.

## Completion Criteria

- Both requested documents exist and cite underlying reports/data.
- The existing synthesis/presentation guide, status, ledger, and relevant index point to the current evidence.
- The dated Active/Random follow-up remains labeled conditional and exploratory; no superiority/equivalence claim is made.
- All key numerical claims match source artifacts and the C1 NPV discrepancy remains unresolved.
- The `yehoon` commit is pushed and local/remote HEADs match with a clean worktree.
