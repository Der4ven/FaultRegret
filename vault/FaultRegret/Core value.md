---
tags: [faultregret, core]
---
# Core value

Reliability decisions are usually made with **proxy metrics**: uptime, data lost, "recovers to a consistent state",
RPO. They are cheap to measure and easy to state, but they are not what the business loses. FaultRegret replaces the
proxy with the thing itself: [[Fault-induced regret]], what a fault costs the system that depends on the mechanism.

What that gives a developer or founder:

1. **Stop over-engineering.** Many safeguards remove failures that cost nothing (data the next reconciliation
   re-derives, retries nobody would notice). FaultRegret shows the regret they remove next to what they cost to run.
2. **Catch the costly failure your metric cannot see.** A store that "always recovers" can recover an old state; a
   policy that "rarely fails" can fail on the requests that matter. See [[Usual-metric check]].
3. **Know when to stop deliberating.** If every safe option is within the threshold of the best, the
   [[Triviality verdict]] says so: pick the cheapest and move on.
4. **Put a price on protection.** [[Break-even price]]: how expensive overhead must be before the choice changes.
5. **Leave a defensible record.** A [[Decision record]] with assumptions, ranges and what would change the decision.

FaultRegret is a decision-support framework: data (fault outcomes, overhead, workload), a model (cost of outcomes,
regret on paired runs, the selection rule) and a dialogue (verdict, frontier, usual-metric check). It is a
procedure, not new statistics; its lineage is performability. See [[Procedure]].
