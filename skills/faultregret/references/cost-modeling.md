# Pricing what a fault costs

Regret is only as good as the cost model behind it. Aim for the right order of magnitude with stated sources, not
precision.

## Start from the outcome, not the fault

Ask: when this goes wrong, what does a customer, the team or the business experience, and what does that cost?
Then trace back to the fault. A fault that changes nothing a customer or the team sees has zero regret, however
many bytes it loses.

## Common cost components

| Component | How to estimate | Typical source |
|---|---|---|
| Lost revenue | orders or sessions failed x conversion x margin (use margin, not price) | analytics, finance |
| Refunds, credits | SLA terms x affected customers | contracts |
| Churn | affected customers x churn uplift x customer lifetime value | past incidents, cohort data |
| Wrong decisions downstream | cost of acting on wrong or stale data (mis-orders, mis-pricing, over-provisioning) | the system's own logic, simulated |
| Engineer time | hours to detect, fix, reconcile x loaded hourly cost | on-call history |
| Support time | tickets x minutes per ticket x hourly cost | support tool |
| Data re-entry | records x minutes to re-create x hourly cost | ops |
| Delay | time to recover x cost per hour of the affected function | business owner |

## Recovery decides most of the cost

Write down what happens after the fault: does the system restart from a default, replay a log, reconcile against
another source, page a human? The same lost data can cost nothing (it is re-derived at the next reconciliation) or
a lot (a wrong record drives decisions until someone notices). Treat the recovery rule as an assumption and vary
it.

## Bimodal costs are common

Many systems have two very different failure modes: losing a little recent work (often cheap) and ending in an
unusable or silently old state (often expensive). Model them as separate outcome classes; averaging them hides the
one that matters.

## The materiality threshold

Fix it before computing. Reasonable defaults: about 5% of the normal monthly cost of the function, or the amount
below which the team would not spend a day of engineering. Record it in the decision record.

## Overhead and its price (kappa)

Overhead must be in one unit. If it is money already (cloud bill), kappa = 1. Otherwise name the price and its
source: latency (cost of a millisecond via conversion data or an SLO penalty), engineering time (loaded hourly
cost), flash wear (device price / rated terabytes written), extra API calls (provider pricing). If no source can be
named, say so: the verdict will show whether the choice depends on it.
