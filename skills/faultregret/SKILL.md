---
name: faultregret
description: Decide which fault-tolerance or reliability mechanism a system actually needs by pricing what its failures cost the business, not by uptime or data-loss numbers. Use when a developer or founder is choosing between options such as fsync or no fsync, retries and timeouts, backup frequency, replicas or multi-AZ, queue delivery guarantees, caching, failover, or "how reliable does this need to be?", when someone asks whether a reliability investment is worth it, or when a postmortem asks which mechanism to change.
license: MIT
metadata:
  author: Eardvyl Colita
  version: "0.1.0"
  homepage: https://github.com/Der4ven/FaultRegret
---

# FaultRegret

Help the user choose a fault-tolerance mechanism by **what its faults cost their system**, and say plainly when
the choice does not matter. The core quantity is **regret**: the cost the system incurs with a fault minus the cost
of the same period without it (the fault-free twin). A mechanism is worth its overhead only if the regret it removes
is worth more than what it costs to run.

The usual measures (uptime, data lost, "recovers to a consistent state") are proxies. They can mislead both ways:
a mechanism that loses a few records can cost nothing, and one that always recovers a valid state can be
expensive because that state is old. This skill finds out which is true for the user's system.

## When not to use it

- Any fault is unacceptable (safety interlocks, legal or regulatory record-keeping, money that must never be lost
  once acknowledged). That is a requirement, not a trade-off: say so and help meet it.
- The user wants a generic best practice and has no system in mind. Give the best practice, and offer FaultRegret
  for when they have a concrete decision.

## Workflow

Work through these steps with the user. Ask for what you cannot infer; never invent a number silently. Every number
you supply yourself is an **assumption**: label it, give its source or reasoning, and include it in the
sensitivity check.

1. **Frame the decision.** What system, what is being chosen, and which options are on the table (always include
   "do nothing / current setup"). Two to six options is typical.
2. **Fix the unit and the materiality threshold first.** Pick one unit (usually money per month or per year).
   Ask: below what amount would you not bother acting? Write it down before computing anything; moving it later
   is a forking path.
3. **Cost of outcomes.** What happens to the business when the system misbehaves in each way that matters: lost
   orders or revenue, refunds and SLA credits, churn, support and engineer hours, data re-entry, reputational
   cost the user is willing to price. Include recovery: what the team does after a fault often decides most of
   the cost. See [references/cost-modeling.md](references/cost-modeling.md).
4. **Fault models.** Which faults reach the system (crash, power loss, network outage, slow dependency, region
   failure, bad deploy, corruption), how often (per period), and, for each option, what each fault does: a short
   list of **outcome classes** with probabilities (for example "no effect / lose the last few seconds / state
   unusable"). Prefer evidence: vendor docs, the user's incident history, measurements, tests. Use at least one
   realistic model and, if relevant, one bad-month model; a pessimistic bound is fine but never the only model.
   See [references/fault-catalog.md](references/fault-catalog.md).
5. **Overhead.** What each option costs to run, in one unit: cloud spend, latency, engineering time, flash wear,
   extra calls. Ask for the price of one unit of overhead (kappa) if it is not already money.
6. **Compute.** For each option and fault model: regret = faults per period x sum over outcome classes of
   (probability x cost). For anything beyond a handful of options, ranges or uncertain inputs, run
   `scripts/faultregret_calc.py` on a spec built from [assets/study-template.json](assets/study-template.json):
   it computes regret with intervals from the ranges, the frontier, break-even prices, the verdict, the check of
   the user's usual metric, and which inputs flip the choice. For simulation-grade studies (real traces, paired
   runs, measured fault outcomes) point the user to the FaultRegret Python library (homepage, `framework-core`
   branch).
7. **Verdict.** Report, in this order:
   - the **safe set**: options whose worst-case regret is below the threshold;
   - the **choice**: the cheapest safe option, or, if overhead is priced, the option of least regret + kappa x
     overhead;
   - whether the choice is **trivial**: if the overhead differences inside the safe set cost less than the
     threshold, say "any of these is fine; pick the cheapest" and stop deliberating;
   - **break-even prices** between neighbouring options on the frontier ("worth it only if one unit of overhead
     costs less than X");
   - if **no option is safe**, say so: the fix is probably an application-level control (reconciliation, a
     recount, idempotency, an alert) rather than a stronger mechanism.
8. **Check the usual metric.** What would the user's habitual rule (99.9% uptime, "never lose a write", "RPO of
   5 minutes") have chosen? Name the options it would wrongly reject (over-engineering) or wrongly accept
   (hidden costly failure mode). This tells the user whether they can keep using that rule for similar decisions.
9. **Sensitivity.** Vary every assumption across a plausible range. If the choice flips inside the range, the
   decision depends on that number: say which number and how to pin it down (a test, a quote, a log query).
10. **Write the decision record** with [assets/decision-record-template.md](assets/decision-record-template.md):
    the decision, options, unit and threshold, assumptions with sources, the regret table, the verdict, the
    classical-metric check, sensitivity, and what would change the decision.

## Output style

Lead with the verdict in one or two sentences, then the table, then the reasons. Keep the language of the user's
business ("about $40 a month in refunds"), not of the framework. Show ranges, not false precision.

## Pitfalls to avoid

Read [references/pitfalls.md](references/pitfalls.md) before the verdict. The most common: pricing overhead you
cannot name a source for; choosing a robust option because of a fault model no real platform has; treating "the
state is consistent" as "the state is fine"; and ignoring what recovery actually does.

## Worked examples

[references/examples.md](references/examples.md) has three: a retry policy for a payment API, how an app should
persist a small record (`fsync` choices across real file systems), and backup frequency for a startup database.
