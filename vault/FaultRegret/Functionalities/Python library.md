---
tags: [faultregret, functionality]
---
# Python library

For simulation-grade studies (real traces, measured fault outcomes, paired runs, two-level bootstrap intervals): the
`faultregret` package on the `framework-core` branch. You write `system(scenario, mechanism, faults, streams)`;
it returns regret with BCa intervals, the frontier, break-even prices with intervals, the verdict and the
usual-metric check. It also ships crash injectors (LazyFS; block-level snapshots on ext4, XFS, Btrfs).
