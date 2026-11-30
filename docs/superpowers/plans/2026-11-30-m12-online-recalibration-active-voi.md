# M12 Online Recalibration and Future-VOI Follow-up Plan

## Scope
Execute the user-authorized bounded pilot only. Preserve official results, keep pack/module inspection at 8 hours, and do not expand to long-horizon experiments unless integrity gates pass.

## Tasks
1. Align the event calibrator with M2's SOC-banded outer CQR bounds; test completion-time availability, group disjointness, and clone/snapshot isolation.
2. Implement a time-indexed P4 extension API that separates natural completed inspections from incremental active acquisitions, estimates future value only from frozen development evidence and expected arrivals, and deducts only costs not already counted by P4. Add leakage/accounting tests.
3. Inspect PulseBat group capacity and existing M12 interfaces; run only a small, group-disjoint diagnostic if valid. Otherwise stop with an explicit infeasibility result and no fabricated operating evidence.
4. Write an immutable pilot manifest, data-role ledger, raw diagnostic artifacts, review and novelty reports; update STATUS and experiment ledger only for work actually run.
5. Run the focused/full requested checks, inspect diffs, commit and push only relevant paths to yehoon.

## Acceptance gates
- No calibration/evaluation physical group overlap.
- No update before inspection completion; no qhat exposure before the completion timestamp.
- M12 look-ahead operates on a deep copy of recalibration state.
- No future truth or realized future arrivals in Active inputs.
- No direct inspection cost or capacity opportunity cost double-counting.
- No scale-up unless independent evaluation supports it and sample sufficiency is shown.
