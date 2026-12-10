# FaultRegret Lab

The FaultRegret Lab is the evaluation companion of the paper *FaultRegret: A Decision-Support Framework for
Choosing Fault-Tolerance Mechanisms*. It holds the code and data behind every number in the paper: the
persistence-design study (Study 1) and the Lab's own evaluation of FaultRegret against the rules developers use
(Experiments 1 and 2).

FaultRegret prices each fault in the unit of the system that depends on the mechanism (fault-induced regret, from
paired faulted and fault-free runs) and weighs it against measured overhead, J(m) = W(m) + κ·O(m). The library
itself is on the `framework-core` branch; the Agent Skill, calculator and knowledge base are on `main`.

## Layout

| Path | What it holds |
|---|---|
| `faultregret/` | the Lab package: adapter, engine, measures, selection, the 19 persistence designs and crash injectors (`injectors/`), the replenishment application (`domains/`), `decide`, `explain`, and the evaluation (`evaluation.py`, `plug.py`, `e2e.py`) |
| `bin/fr` | the evaluation command: `fr setup`, `fr decide`, `fr eval`, `fr e2e`, `fr report`, `fr live` |
| `data/` | stored evidence: LazyFS crash outcomes (12,160), real-platform outcomes, M5 seasons |
| `experiments/v12/` | Study 1 campaign on five real Linux platforms and its analysis (Table 3, Figures 1–3, selection) |
| `experiments/paper/` | pricing, hypotheses, end-to-end validation, torn writes, the analysis plan and the evaluation checklist |
| `experiments/lab/` | `paper_tables.py`: Tables 7–9 and Figure 5 of the paper from the Lab's results |
| `results/lab-eval/` | the Lab results reported in the paper (decisions, 150 fresh crashes, costs, end-to-end runs, live sample) |
| `docs/EVALUATION.md` | the design of Experiments 1 and 2 |
| `tests/` | 56 tests |

## Quick start (any machine, stored data)

```bash
pip install -e .                       # numpy, scipy, pyyaml
python -m faultregret decide storage   # unsafe designs, triviality verdict, break-even prices, classical measures
python -m faultregret decide storage --kappa 1
python -m faultregret explain rn_none wb2
pytest -q
```

## Reproducing the paper

Tables and figures from the stored results:

```bash
experiments/paper/reproduce.sh                                    # Study 1 pricing, hypotheses, end-to-end validation
python experiments/lab/paper_tables.py results/lab-eval out.tex out.pdf   # Lab Tables 7–9 and Figure 5
```

The Study 1 analysis scripts in `experiments/v12/` need the library from the `framework-core` branch; point
`FR_CORE` at a checkout of it.

Rerunning the experiments needs Linux with root (loop devices, mkfs, mount) and, for the LazyFS semantics, FUSE
and LazyFS:

```bash
bin/fr setup                           # tools and file-system images
bin/fr eval --parallel 2               # Experiment 1: 150 fresh power losses, held-out seasons (about 1.5 h)
bin/fr e2e                             # Experiment 2: the real application through whole seasons
bin/fr report
bin/fr live                            # four fresh power losses, priced on the spot (about 2 min)
bin/fr decide --kappa 0.115            # the five steps of the choice, computed from the evidence
```

Results go to `/var/lib/faultregret/eval`. The paper's results were produced on a cloud VM with 2 vCPUs, 8 GB of
memory and Linux 6.18.

## Applying FaultRegret to another system

Fill the five adapter slots (decision, cost, phases, data path and fault model, classical measure) in a YAML file
under `adapters/`. For a new domain or fault source, add a plug-in with
`Domain.simulate(fault=None, lam=None, cs=None, onset=None)` or `Injector.outcomes(design, model)`; the engine,
measures and selection rule do not change. `adapters/` also holds an exploratory network pilot that the paper does
not report.

## Data

The demand data are the M5 Forecasting Accuracy data (Kaggle; archived at https://doi.org/10.5281/zenodo.12636070).
The NAB traces in `data/nab/` keep their own license.

## License

MIT.
