---
tags: [faultregret, playbook]
---
# Caching and freshness

Options: no cache; TTL t; write-through; invalidation. The cost of staleness depends on the decisions that read the
value: price it there. Watch for the origin overload when many entries expire at once.
