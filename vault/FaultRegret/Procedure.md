---
tags: [faultregret, core, procedure]
---
# Procedure

Organized by the phases of a decision: intelligence, design, choice, review.

1. **Frame the decision**: system, options (include the current setup). → [[Applicability check]]
2. **Fix unit and threshold** before computing. → [[Materiality threshold]]
3. **Price outcomes** in business terms, including recovery. → [[Recovery rule]]
4. **Fault models**: which faults, how often, and per option the [[Outcome classes]]. → [[Fault model]]
5. **Overhead** per option in one unit; its price. → [[Overhead and kappa]]
6. **Compute regret** with ranges. → [[Calculator]] or [[Python library]]
7. **Verdict**: safe set, choice, triviality, break-even. → [[Verdict]]
8. **Check your usual metric**. → [[Usual-metric check]]
9. **Sensitivity**: which assumption flips the choice. → [[Sensitivity analysis]]
10. **Write it down**. → [[Decision record]]

The review loop goes back to step 4 when sensitivity shows that a fault model or a cost decides the choice.
