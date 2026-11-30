---
tags: [faultregret, template]
---
# FaultRegret decision record: <decision>

- **Date:** <yyyy-mm-dd>
- **System:** <what it does, who depends on it>
- **Decision owner:** <name>

## Verdict

<one or two sentences: the option chosen, and whether the choice was trivial>

## Options

| Option | What it is | Overhead (<unit>) |
|---|---|---|
| | | |

## Unit and threshold

- Cost unit: <e.g. USD per month>
- Materiality threshold, fixed before computing: <amount> (<why>)
- Price of one unit of overhead (kappa): <value and source, or "not stated">

## Cost of outcomes

| Outcome | Cost | Source or assumption |
|---|---|---|
| | | |

Recovery rule assumed: <what the system and team do after a fault>

## Fault models

| Model | Faults per period | Evidence |
|---|---|---|
| | | |

Outcome classes per option and their probabilities: <table or link to the spec>

## Regret

<paste the table from faultregret_calc.py or the worksheet>

## Frontier and break-even

<frontier; break-even prices with ranges; whether any range includes zero>

## The usual rule

<what uptime / data-loss / RPO rule would have chosen, and which options it misjudges>

## Sensitivity

<which inputs, at the ends of their ranges, change the choice; how to pin them down>

## Not modelled

<failure modes left out, e.g. fsync errors, lying disks, correlated failures>

## Revisit when

<the conditions that would change the decision: traffic x10, new platform, new cost of downtime>
