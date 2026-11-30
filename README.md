# FaultRegret

**Choose a fault-tolerance mechanism by what its faults cost your system, and know when the choice does not matter.**

Every product makes reliability decisions: `fsync` every write or not, retries or a fallback, hourly backups or
point-in-time recovery, one replica or three. They are usually made with proxy metrics such as uptime, data lost,
"recovers to a consistent state" or an RPO, or by copying what a bigger company does. Those metrics are cheap to
state but they are not what the business loses, and they mislead in both directions:

- **Over-engineering.** A safeguard can remove failures that cost nothing, such as data the next reconciliation
  re-derives or a retry nobody would notice.
- **A hidden costly failure.** A store that always recovers a perfectly valid state can still be expensive if that
  state is old.

FaultRegret prices each fault by its **regret**: the cost the system incurs with the fault minus the cost of the
same period without it. A mechanism is worth its overhead only if the regret it removes is worth more than what it
costs to run.

## The core value

| You get | So that you |
|---|---|
| Regret per option, in your business's unit, with ranges | compare a file-system flag, a database setting and an application fix on one scale |
| The safe set and the cheapest safe option | stop paying for protection against failures that cost nothing |
| A **triviality verdict** | know when every safe option is good enough, and stop deliberating |
| Break-even prices with ranges | know how expensive overhead must be before the choice changes |
| A check of your usual metric | learn whether "99.9%", "never lose a write" or "RPO 5 min" can be trusted for this kind of decision |
| Sensitivity | know which single number would flip the decision and how to pin it down |
| A decision record | leave a defensible, revisitable decision behind |

## Use it

### As an Agent Skill (Claude, Codex, ChatGPT, Gemini CLI and other compatible agents)

[`skills/faultregret`](skills/faultregret) is a skill in the open [Agent Skills](https://agentskills.io) format:
a `SKILL.md` with the procedure, plus references (cost modelling, a catalogue of common decisions and faults,
pitfalls, worked examples), a calculator script and templates. Copy the folder where your agent looks for skills:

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

Then ask your agent about a real decision, for example *"Our edge agent writes its state file on every event.
Should we fsync each write?"* or *"Is point-in-time recovery worth it for our Postgres?"*

### With any assistant

[`prompt/faultregret-prompt.md`](prompt/faultregret-prompt.md) holds the same procedure as one block of instructions
for assistants without Agent Skills: a custom GPT, a Gemini Gem, a Claude Project, or any system prompt.

### By hand, or with the calculator

```bash
python skills/faultregret/scripts/faultregret_calc.py skills/faultregret/assets/study-template.json
```

The calculator needs only Python. You describe the options, how often faults happen, what each fault does under
each option (a few outcome classes with probabilities and costs; any number can be a range), and what each option
costs to run. It prints the regret table, the frontier and break-even prices, the verdict, the check of your usual
metric and the sensitivity of the choice, ready for the
[decision record](skills/faultregret/assets/decision-record-template.md).

### For a full study

For simulation-grade studies (real traces, measured fault outcomes, paired runs, bootstrap intervals) use the
FaultRegret Python library on the [`framework-core`](https://github.com/Der4ven/FaultRegret/tree/framework-core)
branch. It also includes crash injectors for persistence code (LazyFS, and block-level power-loss snapshots on
ext4, XFS and Btrfs).

```bash
pip install "git+https://github.com/Der4ven/FaultRegret@framework-core"
```

## The knowledge base

[`vault/FaultRegret`](vault/FaultRegret) is an Obsidian vault of the framework: the core value, the concepts
(regret, the fault-free twin, materiality, the frontier, break-even prices, the triviality verdict, the robust
choice, the usual-metric check), the procedure, what each output gives you, the three modes of use (design
support, evaluation audit, incident analysis), playbooks for common decisions, worked examples and templates.
Open the folder as a vault in Obsidian and start from `Home`, or open `FaultRegret Map.canvas`.

## The method in one page

1. Frame the decision and its options (include the current setup).
2. Fix one cost unit and a materiality threshold before computing.
3. Price outcomes in business terms, including what recovery does.
4. For each option, what each kind of fault does (outcome classes), and how often faults happen.
5. Overhead of each option in one unit, and its price if not already money.
6. Regret = faults per period × Σ (probability × cost), with ranges.
7. Verdict: safe set, choice, triviality, break-even; if nothing is safe, fix the application, not the mechanism.
8. Check your usual metric: what it would wrongly reject or wrongly accept.
9. Sensitivity: which assumption flips the choice.
10. Write the decision record.

## Where it comes from

FaultRegret was developed as a decision-support framework for choosing operating-system fault-tolerance mechanisms.
Its first study crashed 19 persistence designs (`fsync`, `fdatasync`, `O_DSYNC`, atomic rename, logging, SQLite
journal modes) under LazyFS's modelled semantics and on real Linux file systems, and priced the outcomes in a
replenishment application on 3,073 real Walmart (M5) seasons. The quantity is in the performability tradition
(Meyer, 1980); what FaultRegret adds is the procedure: paired runs, a stated threshold, a verdict that recognizes
trivial choices, and a check of the cheaper metric you would otherwise use.

## License and citation

MIT, see [LICENSE](LICENSE). Copyright (c) 2026 Eardvyl Colita. If you use FaultRegret in published work, please
cite it (see [CITATION.cff](CITATION.cff)).
