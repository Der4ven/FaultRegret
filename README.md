# FaultRegret

**Choose a fault-tolerance mechanism by what its faults cost your system, not by how many bytes, packets or
requests it loses.**

When you pick a fault-tolerance mechanism (`fsync` on every write or every hundred, retries or a hedged request,
replication factor 2 or 3), you usually judge it by a cheap, generic measure: data lost, availability, whether the
state recovers consistently. Those measures can mislead in both directions. A mechanism that loses a few updates can
cost nothing, and one that always recovers a perfectly valid state can cost a fortune because that state is weeks
old.

FaultRegret is a small decision-support framework that measures the thing you actually care about. It runs your
system with the faults and without them, on the same workload and with the same random numbers, and reports
**regret**: how much the faults raised your system's cost. Then it tells you which mechanism to choose, whether the
choice needs a price on overhead at all, and whether your usual measure would have chosen the same.

```
FaultRegret study: retry policy
fault-free twin: mean cost 0 over 120 scenarios; materiality threshold 10

mechanism               overhead    blips (3 s, 30/day) incidents (1 min, 2/da
no retry                       0     *23.6 [20.8, 26.6]     *35.9 [28.5, 44.9]
3 immediate retries            0     *22.9 [20.1, 25.8]     *35.9 [28.5, 44.9]
3 retries, backoff             0      8.07 [6.39, 9.93]     *33.9 [26.7, 42.8]
hedged request              4000     *21.3 [18.6, 24.2]     *35.7 [28.4, 44.8]
backoff, then defer            0      1.2 [0.322, 4.44]       5.9 [3.87, 9.62]
(* material)

verdict: backoff, then defer is the cheapest mechanism whose regret is immaterial in the worst case over
2 fault model(s) (5.9, threshold 10). 3 mechanism(s) at the same or lower overhead have material regret: ...

blips (3 s, 30/day)   failed checkouts as a filter: precision nan, recall 0.00, misses ['hedge', 'none', 'retry3']
```

In that example a builder who rejects any policy that fails more than five checkouts a day would accept all of
them under short blips, though three of them cost more than $20 a day.

> This branch holds the Python library. For FaultRegret as an Agent Skill (Claude, Codex/ChatGPT, Gemini CLI), a
> paste-in prompt and the Obsidian knowledge base, see the `main` branch.

## Install

```bash
pip install "git+https://github.com/Der4ven/FaultRegret@framework-core"
```

Python 3.9 or later; the core needs only `numpy`.

## Use it on your own system

You supply four things. Everything else (pairing, regret, intervals, the selection rule, the verdict, the check of
classical measures) is the same for every system.

```python
import faultregret as fr

def system(scenario, mechanism, faults, streams):
    """Cost of one scenario (a day, a season, a trace) for one mechanism.
    faults is None for the fault-free twin. Draw every random number from a named stream."""
    ...
    return cost                      # or (cost, {"requests lost": n, ...}) to check classical measures too

study = fr.Study(
    system=system,
    scenarios=days,                                  # your workload, ideally real traces
    mechanisms=["none", "retry3", "backoff"],        # what you are choosing between
    fault_models=[Outages("blips", ...), Outages("incidents", ...)],   # how faults reach the system
    overhead={"none": 0, "retry3": 0, "backoff": 0}, # what each mechanism costs to run, in one unit
    overhead_unit="extra calls per day",
    materiality=10.0,                                # regret below this is not worth acting on; fix it in advance
)
result = study.evaluate(boot=2000)
print(result.report(kappa=0.0004))                   # kappa: the price of one unit of overhead, if you know it
```

Measured fault outcomes (from fault injection, chaos experiments or incident logs) go in `fr.Replay`; `inner=` in
`evaluate` then also resamples them, so intervals reflect how many outcomes you measured.

The [practitioner guide](docs/guide.md) walks through each input, the checks to run before you trust a result, and
the pitfalls. The [worksheet](docs/worksheet.md) is a paper-and-pencil version for a first estimate in an afternoon.

## What the report gives you

| Output | Question it answers |
|---|---|
| regret per mechanism and fault model, with BCa intervals | What do the faults cost, and how sure is that? |
| materiality flags | Which costs are worth acting on? |
| robust frontier and break-even prices with intervals | Which mechanisms are worth considering, and at what price of overhead does the more protective one pay off? |
| verdict | What should I choose, and does the choice even need a price of overhead? |
| `classical_check` | Would my usual measure (data loss, availability, consistency) have flagged the same mechanisms? |

## Case studies

- [`examples/retry_policy`](examples/retry_policy): a checkout service choosing a retry policy for a flaky payment
  API. Synthetic, runs in under a second, and the best place to start.
- [`examples/storage_durability`](examples/storage_durability): 19 persistence mechanisms (`fsync`, `fdatasync`,
  `O_DSYNC`, atomic rename, logging, SQLite journal modes) crashed under LazyFS and on real Linux file systems (ext4,
  XFS, Btrfs) by block-level snapshot, and priced in a store replenishment application on real Walmart (M5) sales.
  The crash tools in `faultregret.injectors` are reusable for your own persistence code.

## What FaultRegret is and is not

It is a procedure, not new statistics: cost under faults minus cost of a paired fault-free twin (in the
performability tradition), common random numbers, bootstrap intervals and a cost-per-overhead selection rule. Its
value is in making the comparison routine and honest: the same workload, an explicit fault model, intervals on every
number, a stated materiality threshold, and a check of whether the cheap measure you would otherwise use was good
enough.

It does not discover faults, and its answers are only as good as the fault models you give it. Prefer outcomes
measured on the platform you deploy to, and include a pessimistic bound only alongside realistic models.

## Citing

If you use FaultRegret in a paper, please cite it (see [`CITATION.cff`](CITATION.cff)).

## License

MIT, see [LICENSE](LICENSE).
