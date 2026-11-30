---
tags: [faultregret, concept]
---
# Triviality verdict

Let S be the options whose worst-case regret is below the [[Materiality threshold]]. If the overhead differences
inside S, priced at kappa, cost less than the threshold, every option in S is within the threshold of the best:
**the choice is trivial**. Pick the cheapest (or the safest) and stop. This is FaultRegret's own stopping rule.
