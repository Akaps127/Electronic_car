# Cold-start calibration review

## Existing 40-unit rule (R-607)

The original `scripts/exp4_twin.py::stage_cold()` compares `rule` (n=40, 20, 60), `naive`, and an idealized `oracle`. `Twin.flow()` increments `cold_seen` at arrival. For the first `n_cold` new-model arrivals, P4 forces a full inspection; the simulation charges $26.10 and runs the 8-hour chamber test including failure/retest and queue delay. This is not a completion-gated count: arrivals 1..40 are counted before their inspections complete. Once 40 arrivals have been counted, the code returns to the base OOF pool. It does not fit a new model or apply actual qhat recalibration. The `oracle` is an ideal forecast pool, not a recalibration trained on the measured 40.

## Direct acquisition burden from actual qhat options

`cold_start_acquisition_costs.csv` gives $26.10 × n and 8 chamber-hours × n. These are lower bounds on acquisition cost/time. Chamber queue and operating loss are not included in these arithmetic totals. Data feasibility follows the saved independent-group split details; LFP 35Ah has no n=60 condition, and NMC 21Ah has no n=40/60 condition. NMC 2.1Ah remains excluded because 67 IDs are only 12 physical cells.

## Experiment A vs B

Experiment A is the paired M9 evaluation of already available LODO/group/target-qhat predictions; it excludes the cost and delay of acquiring calibration labels. Experiment B, which would feed only completed calibration SOH into a time-varying model version and switch predictions after completion, is not implemented. The handoff contains test predictions and qhat outputs but not calibration group identities or the moment each inspection completed; reconstructing those identities is possible from the saved seed procedure, but an event-time model-update state machine and test-set transition are not part of the existing Twin. Therefore these results cannot establish that the 40-unit rule recovers its acquisition cost.
