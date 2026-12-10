# FaultRegret

**Choose a fault-tolerance mechanism by what its faults would cost you, and know when the choice does not matter.**

FaultRegret is a decision-support framework for the reliability choices every software product has to make:

- `fsync` on every write, or not;
- retries, a fallback, or both;
- hourly backups or point-in-time recovery;
- one replica or three;
- at-least-once or exactly-once delivery.

You can use it as an AI agent skill, as a prompt for any assistant, as a small calculator, or by hand. An Obsidian
knowledge base explains every part.

---

## The problem it solves

Reliability decisions are usually settled with **proxy metrics** or **habit**:

- "We need 99.9% uptime."
- "Never lose a write."
- "It recovers to a consistent state."
- "RPO of five minutes."
- "That's what the big companies do."

Proxies are cheap to state and easy to measure, but none of them is what your business actually loses when
something fails. They mislead in both directions:

- **You over-engineer.** A safeguard can remove failures that cost almost nothing, such as data that the next sync
  re-derives anyway, or a blip a retry already hides from the user. You pay its overhead on every request, forever,
  for a benefit nobody would notice.
- **You miss the failure that hurts.** A database that "always recovers a consistent state" can recover an *old*
  one. A policy that "fails rarely" can fail exactly on the requests that carry the most money. The proxy says
  you're fine while the business bleeds.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/metric-check-dark.svg">
    <img src="assets/metric-check-light.svg" alt="Where a usual metric agrees with regret, and where it causes over-engineering or hides a costly failure" width="880">
  </picture>
</p>

Then there's the third waste: teams debate for days between options that, priced honestly, differ by less than
anyone would care about.

## The idea

FaultRegret asks one question of every option: **what does a fault cost us under this option, compared with the
same period in which no fault happened?**

That difference is the option's **regret**:

```
regret = cost of the period with the fault − cost of the same period without it
```

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/regret-dark.svg">
    <img src="assets/regret-light.svg" alt="A run with a fault against its fault-free twin; the gap at the end of the period is the regret" width="880">
  </picture>
</p>

The fault-free period is a **twin**: same workload, same inputs, same days, with only the fault removed. Comparing
against the twin isolates what the fault itself did, and strips out everything that would have happened anyway
(a slow month, a demand spike, a customer who would have left regardless).

An option is worth its overhead only when the regret it removes is worth more than what it costs to run. That's
the whole idea. The rest of the framework makes it practical and honest.

## How it works

```mermaid
flowchart TD
    A["Frame the decision and its options"] --> B["Fix a cost unit and a materiality threshold"]
    B --> C["What each fault does under each option,<br/>and what each option costs to run"]
    C --> E["Regret per option, with ranges"]
    E --> F{"Any option below<br/>the threshold?"}
    F -- "no" --> G["Fix the application:<br/>recovery, reconciliation"]
    F -- "yes" --> H{"Do the safe options<br/>differ materially?"}
    H -- "no" --> I["Trivial: pick the<br/>cheapest safe option"]
    H -- "yes" --> J["Choose the lowest<br/>regret + κ × overhead"]
    I --> K["Check your usual metric, find the fragile assumption,<br/>write the decision record"]
    J --> K
```

1. **Frame the decision.** List the real options, including what you do today.
2. **Fix a unit and a threshold first.** Choose one cost unit (dollars per month, hours of rework, lost orders) and
   a **materiality threshold**: the smallest difference worth acting on. Fixing it *before* computing stops you
   from moving the goalposts later.
3. **Describe what faults do.** For each option, sort what a fault can do into a few **outcome classes** (nothing
   lost, last seconds lost, record unusable, restored but old, etc.), each with a probability and a cost. Include
   what recovery does: a restart, a replay, a reconciliation or a human. Recovery often decides most of the cost.
4. **Price the overhead.** What each option costs to run: latency, compute, storage, money, operator time. If it
   isn't money, put a price on it (**κ**, "what is one unit of overhead worth to us?").
5. **Compute regret per option**, with ranges wherever you are unsure. Any input can be a range.
6. **Get a verdict:**
   - the **safe set**: options whose worst-case regret is below the threshold;
   - the **choice**: the option that minimizes regret plus priced overhead;
   - the **triviality verdict**: if every safe option is within the threshold of the best, the choice doesn't
     matter, so pick the cheapest and move on;
   - **break-even prices**: how much overhead would have to cost before the choice changes;
   - if nothing is safe, the fix is in the application (its recovery, its reconciliation), not in a stronger
     mechanism.
7. **Check your usual metric.** Would "never lose data" or "99.9%" have picked the same options? FaultRegret reports
   what your proxy would **wrongly reject** (safe options it throws away) and **wrongly accept** (costly ones it
   lets through). If it agrees, you can keep trusting it for this kind of decision.
8. **Find the fragile assumption.** Sensitivity shows which single input would flip the choice, so you know exactly
   what to measure next.
9. **Write it down.** A short decision record: options, assumptions, ranges, verdict, and what would make you
   revisit it.

## A quick example

A checkout service handles about 4,000 checkouts a day. Its payment provider has about 30 short blips a day and two
one-minute incidents. A failed checkout loses its margin. The usual rule is "a policy is fine if it fails fewer
than 150 checkouts a month."

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/example-dark.svg">
    <img src="assets/example-light.svg" alt="Worst-case regret per month for five retry policies against a 300 dollar threshold; only backoff then authorize later is safe" width="880">
  </picture>
</p>

With a $300 threshold, only the last option is safe. On everyday blips the usual rule accepts every retry policy, yet three
of them cost $600–700 a month in lost margins: counting failures misses that each failure costs money. Backoff alone
is enough *if* incidents are rare, and the sensitivity analysis tells you that's the number to pin down. (This is
the sample study shipped with the calculator.)

How firm is that choice? Deferring authorization costs a little to run, so the break-even price tells you how
expensive that overhead would have to get before plain backoff wins again:

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/break-even-dark.svg">
    <img src="assets/break-even-light.svg" alt="Total cost of two options as the price of overhead rises; the choice holds until the break-even price of about 42" width="880">
  </picture>
</p>

The choice holds unless a unit of its overhead is priced above about 42. If yours is nowhere near that, stop
deliberating.

## What you get

| Output | What it does for you |
|---|---|
| **Regret table** per option, in your own unit, with ranges | Compares a file-system flag, a database setting and an application fix on one scale |
| **Safe set** and the cheapest safe option | Stops you paying for protection against failures that cost nothing |
| **Triviality verdict** | Tells you when every safe option is good enough, so you can stop deliberating |
| **Frontier and break-even prices** | Shows how expensive overhead must be before the choice changes, which tells you how firm the decision is |
| **Usual-metric check** | Tells you whether "99.9%", "never lose a write" or "RPO 5 min" can be trusted for this decision |
| **Sensitivity** | Names the one number that would flip the decision, and what to measure next |
| **Decision record** | Leaves a defensible, revisitable decision behind for your team |

## Who it helps

- **Founders and small teams** deciding how much reliability to buy before they have an SRE: replicas, backups,
  multi-AZ, paid tiers.
- **Backend and systems developers** choosing durability settings, retry and timeout policies, delivery guarantees,
  cache freshness, failover.
- **Embedded and edge developers**, for whom every `fsync` wears flash or costs battery, and over-protection has a
  real price.
- **Engineering leads and reviewers** who need a design review to end with a decision and a reason, not a debate.
- **Teams after an incident** asking which mechanism to change, and whether the change is worth it.

It fits any decision where a fault has a cost you can estimate, even roughly, and the options differ in what they
cost to run. For a quick check of whether a decision fits, see
[Applicability check](vault/FaultRegret/Applicability%20check.md).

## Three ways to use it

- **Design support:** before you build, choose the mechanism.
- **Evaluation audit:** after you've chosen, check whether the metric you rely on is steering you right.
- **Incident analysis:** after something broke, price what the fault cost and decide what to change.

## Use it

### As an Agent Skill (Claude, Codex, ChatGPT, Gemini CLI and other compatible agents)

[`skills/faultregret`](skills/faultregret) is a skill in the open [Agent Skills](https://agentskills.io) format. It
includes:

- a `SKILL.md` with the procedure;
- references: cost modelling, a catalogue of common decisions and their faults, pitfalls, and worked examples;
- a calculator script;
- templates.

Copy the folder to wherever your agent looks for skills:

| Agent | Where to put `skills/faultregret` |
|---|---|
| Claude Code | `~/.claude/skills/faultregret/`, or `.claude/skills/faultregret/` in a project |
| Claude apps | zip the folder and upload it as a custom skill in settings |
| OpenAI Codex, ChatGPT desktop | `~/.agents/skills/faultregret/`, or `.agents/skills/faultregret/` in a repository |
| Gemini CLI | `~/.gemini/skills/faultregret/`, or `.agents/skills/faultregret/` in a workspace |

```bash
git clone https://github.com/Der4ven/FaultRegret
mkdir -p ~/.claude/skills && cp -r FaultRegret/skills/faultregret ~/.claude/skills/   # or your agent's folder
```

Then ask your agent about a real decision, for example:

- *"Our edge agent writes its state file on every event. Should we fsync each write?"*
- *"Is point-in-time recovery worth it for our Postgres?"*
- *"Should we retry the payment API, and how?"*

The agent asks for what it needs, estimates what you don't know as ranges, runs the calculator and gives you the
verdict and a decision record.

### With any assistant

[`prompt/faultregret-prompt.md`](prompt/faultregret-prompt.md) holds the same procedure as one block of
instructions. Use it with assistants that don't support Agent Skills: a custom GPT, a Gemini Gem, a Claude Project,
or any system prompt.

### With the calculator

```bash
python skills/faultregret/scripts/faultregret_calc.py skills/faultregret/assets/study-template.json
```

The calculator needs only Python. You describe five things, and any number can be a range:

- the options;
- how often faults happen;
- what each fault does under each option;
- what each option costs to run;
- your usual metric.

It prints everything a [decision record](skills/faultregret/assets/decision-record-template.md) needs: the regret
table, the frontier and break-even prices, the verdict, the usual-metric check and the sensitivity of the choice.

### For simulation-grade studies

When a decision deserves real traces, measured fault outcomes, paired simulation runs and bootstrap intervals, use
the FaultRegret Python library on the
[`framework-core`](https://github.com/Der4ven/FaultRegret/tree/framework-core) branch. It includes crash injectors
for testing persistence code.

```bash
pip install "git+https://github.com/Der4ven/FaultRegret@framework-core"
```

### A complete worked evaluation

The [`lab`](https://github.com/Der4ven/FaultRegret/tree/lab) branch applies FaultRegret end to end to one decision,
how an application should persist a small record. It holds 19 persistence designs crashed on five Linux file systems,
the pricing of each outcome on real retail demand, and an evaluation of FaultRegret's choice against five common
rules on fresh power losses, with every script and result needed to reproduce it.

## The knowledge base

[`vault/FaultRegret`](vault/FaultRegret) is an Obsidian vault covering the whole framework:

- the core value and the procedure;
- every concept: regret, the fault-free twin, outcome classes, materiality, the frontier, break-even prices, the
  triviality verdict, the robust choice, the usual-metric check;
- what each output gives you;
- the three modes of use;
- playbooks for common decisions: persisting state, retries and timeouts, backups, replication and failover,
  message delivery, caching;
- worked examples and templates.

Open the folder as a vault in Obsidian and start from `Home`, or open `FaultRegret Map.canvas`.

## What FaultRegret is not

- **Not a reliability metric.** It doesn't replace monitoring or SLOs. It decides which mechanism is worth having.
- **Not a fault injector.** It consumes fault outcomes, from estimates, incident history, or crash tests you run.
- **Not false precision.** Rough estimates with honest ranges are enough. The verdict tells you when the ranges are
  too wide to decide, and sensitivity tells you which one to narrow.

## License and citation

MIT, see [LICENSE](LICENSE). If you use FaultRegret in published work, please cite it (see
[CITATION.cff](CITATION.cff)).
