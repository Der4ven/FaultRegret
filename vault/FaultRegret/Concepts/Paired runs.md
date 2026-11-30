---
tags: [faultregret, concept]
---
# Paired runs

Every faulted run and its [[Fault-free twin]] share the workload and every random draw except the faults; every
mechanism sees the same fault times. Differences between mechanisms are then due to the mechanisms. In the
[[Python library]], named random streams keep runs paired even when code branches on the mechanism.
