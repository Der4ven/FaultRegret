---
tags: [faultregret, concept]
---
# Usual-metric check

Would your usual rule (99.9% uptime, "never lose a write", RPO ≤ 5 min, "fewer than N failures") have chosen the
same? Judge it **as you would use it**, as a filter with a threshold:

- **wrongly rejects** options whose regret is immaterial → over-engineering;
- **wrongly accepts** options whose regret is material → a hidden costly failure mode.

If it does neither for your workload and platform, you can keep using the cheaper metric for similar decisions.
Rank correlations are weak here when most options tie near zero.
