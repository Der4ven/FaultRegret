# FaultRegret: hypotheses and analysis plan (internal; not registered with a third party)

Written: 2026-11-24T15:19Z — before the warm-start campaign, the expanded designs, real costs and the network experiment were run.

## Confirmatory hypotheses
H1 (data loss as proxy). Under the realistic (time-based writeback) persistence model, ranking designs by expected
    acknowledged updates lost agrees with ranking by regret: Kendall tau_b >= 0.8, 95% CI lower bound > 0.5.
H2 (consistency as proxy). Ranking designs by the share of crashes that fail to recover a valid state disagrees with
    regret: tau_b < 0.6, because valid-but-stale states occur.
H3 (choice robustness). The cost-optimal design is the same across the realistic cost bands (gross margin 15-35%,
    annual carrying rate 15-35%) and the three decision models; it changes only with the price of overhead kappa.
H4 (network faults, second domain). For metric-feed faults (F2/F3) in an autoscaler, ranking fault configurations by
    the classical measure (share of samples lost, mean staleness) disagrees with ranking by regret: tau_b < 0.6.
H5 (end-to-end validity). Mean regret from the real advisor process running on LazyFS lies within the 95% interval of
    the regret computed by replaying measured crash outcomes, for every validated design.

## Exploratory (stated as such)
E1 Timing (PSI) on real demand; this follows the earlier exploratory observation PSI ~0.25 and is not confirmatory.
E2 Whether warm start changes the POSIX outcomes of designs that never fsync.
E3 Torn writes.

## Analysis plan
- Two-level bootstrap (crash outcomes within design-model cell x episodes), 2,000 resamples; 95% percentile intervals.
- Kendall tau_b with bootstrap CI and a permutation test (10,000 permutations).
- Report every hypothesis outcome, including failures.
