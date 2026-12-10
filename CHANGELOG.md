# Changelog



## 1.0.0 — the evaluation

A major revision, modelled on how a systems library is evaluated (applied by a real application, on real machines,
against the baseline, over varied conditions, with replications).

- **`fr eval`, Experiment 1.** Six ways of choosing how the replenishment application persists its stock record: the
  common default (rename without fsync), the textbook-safe way (rename + fsync of file and directory), SQLite with
  its defaults, the zero-data-loss rule, the crash-consistency rule, and FaultRegret. Every rule chooses from the
  paper's evidence (1,140 real crashes at one update per second, development half of the seasons); every choice is
  evaluated on fresh power losses measured on this machine, persist time measured on this machine and the held-out
  half of the seasons, over five file systems, three prices of persist time and two kinds of demand. Reported as
  cost per item-season and as FaultRegret's percent cost improvement over each rule, with the dollar saving and
  whether it is material.
- **`fr e2e`, Experiment 2.** The replenishment advisor runs as a real process through whole held-out seasons on a
  real file system; on crash days it is killed and restarts from exactly what a fresh power loss on that file
  system left. The season's actual cost is compared with Experiment 1's pricing of the same seasons.
- **`fr decide`** runs FaultRegret in full, live, on the paper's raw crash evidence: the candidates, what each
  power loss did, its cost replayed through real seasons, the price of persist time, the choice, the range of
  prices over which it holds, the practical ties and where the choice really matters (`--kappa`, `--fs`).
- **`fr report`** prints the setup, the tables, a cost figure and the end-to-end agreement (80 columns);
  **`fr live`** cuts four fresh runs at once in class; **`fr setup`** checks the machine.
- Results live in `/var/lib/faultregret/eval`, outside the Lab folder.
- The presentation Lab (3D store, story and demo pages, store app, browser experiment, three-act terminal demo,
  Docker presentation scripts) moved to `archive/lab-v0.12/`. The login banner is unchanged.

## 0.12.0 — live experiment

- **`fr`, the terminal demo** (`faultregret/plug.py`, `bin/fr`): `fr disk xfs`, `fr run rn_none`, pull the plug
  (force-stop the VM, or `fr cut`), boot, `fr after`. A real power cut of the whole Linux machine; the kernel's
  journal replay, `ls -l` of what survived, the outcome and its price on 3,073 seasons are shown in the terminal.
- A large FaultRegret title in the terminal: at login (installed by `scripts/live_setup.sh`), at the top of
  `fr disk`, `fr run` and `fr after`, and with `fr banner`.
- The demo in three acts: the problem (`fr run rn_none`, sudden stop, `fr after`), FaultRegret's answer
  (`fr decide`: what to avoid, the recommended design, the break-even, what data loss would have chosen) and the
  proof (`fr run log_none`, sudden stop, `fr after`: immaterial). The login screen lists the three acts.
- `fr` needs no `sudo` on the demo VM (it raises its own privileges); Enter during `fr run` pulls the plug; the
  login screen shows the title first, with the demo's commands, and Ubuntu's update notices are quieted.

- **`/experiment`**: a live demonstration of the paper's method, not an analogy. A real workload writes to a real
  ext4, XFS or Btrfs disk image; the power is cut at a time drawn from the paper's 40–100 s window with the paper's
  block-snapshot harness; the snapshot is remounted (journal replay) and the file that survived is shown; the outcome
  is priced live on all 3,073 seasons with the paper's pricing code and seed, next to the paper's figure. Two lanes
  run side by side (default: rename without sync on XFS and on Btrfs).
- `faultregret/live.py`: environment check, live crashes, live pricing, background jobs.
- The paper's harness (`injectors/ext4crash.py`) gains optional progress hooks, a view of the recovered files and
  cleanup when a trial fails; without hooks it runs exactly the paper's trial.
- `scripts/live_setup.sh` and `docs/LIVE_DEMO.md`: running it in a UTM virtual machine on a Mac.
- Tests: re-pricing the paper's own crash rows through the live path reproduces the paper's figures.

## 0.11.0
- **Real file systems.** A store can be opened on ext4 (defaults), ext4 `noauto_da_alloc`, ext4 `data=writeback`, XFS
  or Btrfs: `store init --design rn_none --platform xfs`. Each power cut replays one of the losses measured for that
  design and file system by atomic block-level snapshot (paper v12, 1,824 crashes, `data/platform_outcomes.json`).
  LazyFS stays the default (`--platform lazyfs`), with live power loss when mounted. `platforms` lists them.
- **`faultregret decide storage`** follows paper v12: the designs that are unsafe on any real file system and where,
  the triviality verdict for the other 17, break-even prices with 95% intervals, the classical measures as filters
  per file system, and what the classical views would choose. `--view lazyfs` gives the modelled semantics.
- `faultregret price --last` prices a real-platform crash with the store-wide stream at the campaign's rate and
  compares it with the full campaign for that file system.
- **3D Lab page** (/lab): same 3D store and parallax scroll; the hero, the HUD (design and file system), the guided
  steps (rename-without-sync on XFS, then on Btrfs, then `decide`), the price card and the recommendation card follow
  v12. The story, demo and workbench pages use the v12 numbers.
- **Story page**: every scene's platform selector now includes the five real file systems; the crash lab replays
  measured power losses ("measured on XFS, 12 power losses"), and the cost and classical scenes use the real cells.
- **2D demo**: guided steps follow the XFS → Btrfs → `decide` flow, the mode label shows the file system, and a
  missing brace that stopped the page's script from running is fixed.
- A power cut in the middle of a day (`day crash`) no longer replays the whole day on restart: the store resumes
  after the customers already served and does not receive the morning delivery twice (it could show a false
  negative regret). `status` notes when the twin is shown as of the previous evening. Test: `test_store_resume.py`.
- A real-platform crash counts only acknowledged updates as lost (the measured `lost`), not the update in flight.
- "Group commit" is renamed periodic fsync throughout. The network study is labelled an exploratory pilot.
- 62 tests.

## 0.10.0
- **FaultRegret Lab page** at http://localhost:8250/lab (opened by `docker/present_mac.sh`): a low-poly 3D store
  (three.js) on the left and the title on the right; scrolling moves the camera into the store as the front wall
  lifts away, and the right side becomes a minimal terminal. Commands typed there run the real store app; in the 3D
  store, customers walk to the shelves (and leave without buying when stock runs out), the shelves empty, record
  tags turn red, the lights dim on a power cut, the computer on the counter switches off and on, and the regret,
  page-cache and disk figures update. three.js and the fonts are bundled, so the page works offline.

## 0.9.0
- **Visual live demo** at http://localhost:8250/demo (`docker/present_mac.sh` opens it):
  - a scroll-driven parallax intro (the store, the stock record, write() -> page cache -> disk, the power cut, the
    twin and regret), then
  - a split screen: the store on the left, a terminal on the right. You type the real commands (`store init`,
    `store`, `day`, `plug`, `status`, `order`, `faultregret price --last`, ...); they run the real store app, and the
    store reacts: customers come and leave, shelves empty, record tags turn red, the page cache drains or is lost,
    the lights go out on a power cut, the twin store and the regret counter update.
  - a closing section comparing the crashes you priced.
  Guided steps, Tab completion and history in the terminal. Without LazyFS, power-cut outcomes are replayed from the
  stored campaign and labelled as such.

## 0.8.0
- **Hand-operated demo**: `store`, a replenishment app for four real M5 items that saves every purchase with the
  persistence design you choose, on LazyFS. Run days of real sales (`day`), sell and receive by hand, cut the power
  yourself (`plug`, `day crash`, or `faultregret plug` from another terminal), restart and see what survived:
  no usable state, reverted to installation, recent updates lost, or nothing lost. A fault-free **twin** store with
  the same customers runs alongside and shows the regret accumulating live.
- `faultregret price --last`: prices the crash you just caused on 3,073 real seasons.
- `DEMO.md`: a 10-minute script of commands and talking points.
- Docker image: `store` and `faultregret` commands on the PATH.

## 0.7.0
- **FaultRegret Workbench** (`faultregret serve`, http://localhost:8250): the framework's use cases, operated live.
  - *Design support*: fill the five adapter slots (decision model, margin and carrying cost, crash rate, count
    interval, restart policy, platform semantics, classical measures) -> pick candidate mechanisms -> run a fault
    campaign (live LazyFS power losses, or the stored campaign) -> price on 3,073 real seasons (regret, 95% interval,
    CVaR) -> decide with a price-of-overhead slider (frontier, break-even) -> download a decision record (.md).
  - *Evaluation audit*: do crash consistency and data loss flag the costly designs (per platform)? Which evaluation
    standards does the run meet? One click audits the paper's full campaign.
  - *Incident analysis*: pick a mechanism and platform; see the worst (or a random) season's stock trace and the
    exact Shapley attribution of its regret to each crash.
- The 10-scene presentation moved to `/story`.

## 0.6.0
- Visual Lab for presentations: `faultregret serve` opens a 10-scene browser app at http://localhost:8250
  (benchmarks, page cache, live crash lab, the consequence in a real season, regret vs overhead, the decision with a
  price slider, classical measures vs regret, network stack, takeaway). Live power losses through LazyFS when
  mounted; otherwise outcomes are replayed from the stored campaign and labelled as such.
- `docker/present_mac.sh`: one command on macOS to build, start with live injection, and open the browser.
- Simulator: optional daily `trace` (true vs recorded stock, orders, lost sales) for visualization.

## 0.5.0
- Framed as a decision-support framework (data, model, dialogue); Study 1 = storage stack, Study 2 = network stack.
- New `faultregret decide storage|network`: robust choice, break-even price, choice at a price of overhead,
  materiality filters (precision/recall of crash consistency and data loss), what the classical views would choose.
- `crash` and `campaign` use the four persistence models of the paper (posix, wb2, wb10, wb50); `crash` prints a
  readable outcome (`--json` for the raw record).
- `experiments/v9` -> `experiments/paper`, portable paths, `reproduce.sh`; `PREREGISTRATION.md` -> `ANALYSIS_PLAN.md`.
- Bundled `data/study1_regret.json`, `data/study2_network.json`, `data/nab/`.
- `demo/present.sh`: seven-step presentation (page cache, live crashes, pricing, decision, network).
- macOS: `fdatasync` falls back to `fsync` (macOS has no fdatasync).
- Tests: 51 (adds decision-support output, held-out validation, Table 5, network agreement).

## 0.4.0
- Held-out end-to-end validation; LazyFS clear-cache acknowledgement; restart-rule sensitivity (`restart='recount'`).
