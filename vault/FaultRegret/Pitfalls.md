---
tags: [faultregret, core]
---
# Pitfalls

1. "Consistent" is not "fine": a valid state can be old.
2. "Lost data" is not "lost money": count what it changes downstream.
3. A worst case over a model no platform has ([[Robust choice]]).
4. An overhead price with no source ([[Overhead and kappa]]).
5. A break-even price built on noise ([[Break-even price]]).
6. Moving the threshold after seeing results ([[Materiality threshold]]).
7. Rank correlations over options that mostly tie ([[Usual-metric check]]).
8. Ignoring recovery and repeated faults ([[Recovery rule]]).
9. Calling periodic fsync "group commit": group commit acknowledges only durable writes.
10. Unmodelled failure modes: fsync errors, disks that ignore flushes, correlated failures.
11. False precision: show ranges; name the number that flips the decision.
