# Practitioner guide

This guide takes you from "which fault-tolerance mechanism should I use?" to a defensible answer for your own
system. Budget an afternoon for a first pass with the [worksheet](worksheet.md), and a few days for a study you
would put in a design review or a paper.

## 0. Is FaultRegret the right tool?

Use it when all three hold:

1. **You can state what a bad outcome costs.** Lost revenue, a missed deadline, a wrong order, a human hour of
   cleanup, an SLO credit. If the honest answer is "any fault is unacceptable" (a safety interlock, a payment
   ledger that must never lose an acknowledged entry), you have a requirement, not a trade-off, and you do not
   need this framework.
2. **Faults can reach that outcome.** Crashes, power loss, packet loss, delay, outages, corrupted reads.
3. **You have at least two mechanisms that differ in what they cost to run.** Otherwise there is nothing to choose.

## 1. Write the cost of one scenario

`system(scenario, mechanism, faults, streams) -> cost` runs one scenario (a day of traffic, a season of sales, one
trace) and returns its cost in a single unit, usually money. Guidelines:

- **Count the fault-free cost too.** Regret is cost with faults minus cost without them; the twin is your system
  with `faults=None`. A cost function that is zero without faults is fine.
- **Model recovery explicitly.** What your system does after a fault (restart from configuration, recount,
  replay a log, page a human) usually decides most of the cost. Write it down, and plan a sensitivity analysis
  for it (step 7).
- **Return the classical measure too**, if you have one: `return cost, {"updates lost": n}`. You will check it
  against regret in step 6.

## 2. Choose the scenarios

Use real workload where you can: request logs, sales histories, sensor traces. Synthetic scenarios are fine for a
first pass but the answer can hinge on the workload's rate and burstiness. A few hundred scenarios are usually
enough; the report's intervals tell you if they are not.

## 3. Describe how faults reach the system

A `FaultModel` answers one question: when a fault happens, what does it do to a system using this mechanism?

- **Measured outcomes are best.** Inject faults into the real mechanism on the real platform and record what
  survives (the `faultregret.injectors` tools do this for storage), then wrap the outcomes in `fr.Replay`. Pass
  `inner=` to `evaluate` so the intervals account for how many outcomes you measured.
- **Use more than one fault model**, and include the realistic ones. A pessimistic bound (for example "nothing is
  written back unless synced") is useful as a bound, but if your choice is driven only by a platform nobody runs,
  the robust choice is an artifact of the model set. Name a real platform for every model you include.
- **Fault arrivals** (how often, when) come from your own experience, incident history or published rates. Sweep
  the rate if you are unsure.

## 4. List the mechanisms and price their overhead

Measure overhead in one unit: added latency per request, synchronous I/O seconds, bytes written to flash, extra
API calls, replicas. Report tails (p99, p99.9), not only medians, if latency is the unit.

Then ask what one unit of overhead costs you, and where that number comes from: a cloud bill, a flash device's
rated endurance and price, a latency SLO and its penalty. This is `kappa`. If you cannot name one, run the study
anyway: the verdict tells you whether the choice depends on it.

## 5. Keep the runs paired

Draw every random number from a named stream: `streams("demand")`, `streams("arrivals")`, `streams("outcome")`.
Each name gives the same sequence in the twin and in every mechanism's run of the same scenario, so the only
difference between paired runs is the mechanism and the faults. Never use a global random generator inside
`system`.

## 6. Read the report

- **Regret with intervals.** Each cell is mean regret over scenarios with a 95% BCa interval. Regret can be
  negative when a fault happens to help; that is information, not an error.
- **Materiality.** Fix the threshold before you look at the results (the default is 5% of the twin's mean cost).
  Moving it afterwards is a forking path; if you must, report both.
- **Frontier and break-even prices.** The frontier holds the mechanisms not beaten on both regret and overhead.
  Each break-even price says when the more protective neighbour pays off. If its interval includes zero, the
  regret difference behind it is not distinguishable from zero.
- **Verdict.** Either a clear choice ("the cheapest mechanism whose regret is immaterial is X"), or "faults are
  immaterial for every mechanism: choose on overhead", or "no mechanism is safe enough: look at application-level
  controls". A choice can also be trivial: if the overhead differences among the safe mechanisms cost less than
  the threshold at your price, pick the safest and move on.
- **Classical check.** `result.classical_check(result.measure("updates lost"), flag=...)` tells you whether the
  measure you would normally use, with the threshold you would normally apply, flags the same mechanisms.
  Precision and recall as a filter are the decision-relevant numbers; Kendall's tau is reported with the share of
  tied regret pairs, and when most pairs are tied (common when regret is near zero for most mechanisms) the rank
  statistic says nothing.

## 7. Before you trust it

- **Sensitivity.** Rerun with the recovery rule, cost parameters and fault rate at the ends of their plausible
  ranges. A choice that flips inside those ranges is not a finding yet.
- **End-to-end check.** Run the real system with real fault injection on a sample of scenarios and compare with the
  replay pricing. Disagreement usually means repeated faults interact in a way single-fault measurements miss.
- **Replicates.** Use at least 1,000 bootstrap replicates (the default is 2,000), and the two-level bootstrap when
  outcomes are few.
- **Say what is assumed.** The recovery rule, the cost parameters and every fault model are assumptions; put them
  next to the result.

## A template

```python
import faultregret as fr

class MyFaults(fr.FaultModel):
    def __init__(self, name, rate):
        self.name, self.rate = name, rate

def system(scenario, mechanism, faults, streams):
    cost = run_without_faults(scenario, mechanism, streams("workload"))
    if faults is not None:
        for t in fault_times(faults.rate, streams("arrivals")):
            cost += consequence(scenario, mechanism, t, streams("outcome"))
    return cost

study = fr.Study(system=system, scenarios=load_workload(), mechanisms=MECHANISMS,
                 fault_models=[MyFaults("typical", 1 / 30), MyFaults("bad month", 1 / 5)],
                 overhead=measured_overhead(), overhead_unit="ms per request", materiality=...)
print(study.evaluate().report(kappa=...))
```
