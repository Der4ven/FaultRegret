---
tags: [faultregret, core]
---
# Applicability check

Use FaultRegret when all three hold:
1. You can state what a bad outcome costs, at least roughly (see [[Fault-induced regret]]).
2. Faults can reach that outcome.
3. You have two or more options that differ in what they cost to run.

Do **not** use it when any fault is unacceptable (safety, legal record-keeping, acknowledged money): that is a
requirement, not a trade-off.
