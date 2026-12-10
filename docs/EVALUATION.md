# The FaultRegret evaluation

Modelled on how a systems library is evaluated: the framework is used by a real application, on a real machine,
against the rules developers use today, over varied conditions, with replications.

## Experiment 1: what each way of choosing picks, and what that costs

| Way of choosing | What it picks |
|---|---|
| Common default | rename without fsync |
| Textbook safe | rename + fsync of file and directory |
| Just use SQLite | SQLite defaults (rollback journal, `synchronous=FULL`) |
| Zero-data-loss rule | the cheapest design that never lost an acknowledged update in the evidence |
| Crash-consistency rule | the cheapest design that always recovered a valid state in the evidence |
| FaultRegret | the least worst-case cost of faults plus priced persist time |

- **Evidence for the choices** (available before deployment): the paper's 1,140 real-platform crashes at one
  update per second and the development half of the 3,073 Walmart seasons.
- **Evaluation** (evidence no rule saw): fresh power losses measured on this machine (5 per design and file system
  by default), persist time measured on this machine, and the held-out half of the seasons.
- **Conditions:** ext4 (defaults), ext4 `noauto_da_alloc`, ext4 `data=writeback`, XFS, Btrfs; the price of persist
  time ($0.01, $0.115 (the paper's reference price κ0), $1 per second per item-season); all, stable and volatile items.
- **Metric:** cost per item-season J = regret + κ × persist time; FaultRegret's percent cost improvement over each
  rule, with the saving in dollars and whether it exceeds the $0.70 materiality threshold.

## Experiment 2: the real application through whole seasons

The replenishment advisor runs as a real process for whole held-out seasons on a real file system, saving its record
after every sale. On crash days it is killed and restarts from exactly what one of the fresh power losses for that
design and file system left (an unusable file, or the updates of the seconds that were lost, counted at the item's
own rate). The season's actual cost is compared with Experiment 1's pricing of the same seasons.

## Running it (Linux VM, see the one-time setup in scripts/live_setup.sh)

Before class, once (about an hour on 4 CPUs; both are resumable if interrupted):
```
fr eval
fr e2e
```
In class:
```
fr setup      the experimental setup and a check of the machine
fr decide     FaultRegret run now on the paper's raw crash evidence (about 30 s):
              the candidates, what each crash did, what it cost on real seasons,
              the price of saving, the choice and how firm it is
              (fr decide --kappa 1 for dearer persist time; --fs xfs for one file system)
fr live       four fresh power losses at once (about 2 minutes)
fr report     the tables, the figure and the end-to-end agreement
```
Results are kept in `/var/lib/faultregret/eval`.
