# Case study: persisting a small, frequently updated record

How should an application persist a record that every event updates (a stock level, a cursor, a session table)?
This study compares 19 persistence mechanisms from `faultregret.mechanisms.storage`: overwrite, atomic rename, an
append-only log and SQLite's journal modes, with `fsync`, `fdatasync`, `O_DSYNC`, periodic `fsync` or no sync.

**Fault models.** Power loss, measured two ways:

- LazyFS's modelled semantics: the POSIX bound (nothing reaches the disk unless synced) and count-driven writeback
  every 2, 10 or 50 updates. LazyFS applies `create`, `rename` and `unlink` at once while caching data, so it is a
  model, not a file system.
- Real Linux file systems with the kernel's own writeback and journalling, by block-level snapshot of a loop device
  at the crash instant: ext4 (defaults), ext4 with `noauto_da_alloc`, ext4 with `data=writeback`, XFS and Btrfs.

**Cost.** A store replenishment advisor on real Walmart (M5) seasons keeps its stock record in the store; every sale
updates it, and every evening it orders from it. A lost update means a slightly wrong stock record until the next
count; an unusable or reverted record means ordering against a wrong record for up to two weeks.

## Run

```bash
pip install "git+https://github.com/Der4ven/FaultRegret@framework-core" scipy pandas
python prepare_m5.py /path/to/m5-forecasting-accuracy -o data/m5_episodes.npz   # M5 data from Kaggle
python study.py --models real          # five real platforms
python study.py --models lazyfs        # LazyFS semantics
python study.py --models real --restart recount --kappa 0.03
```

The crash outcomes are in `data/`. `run_crashes.py` reruns them (Linux, root, loop devices; LazyFS for the
modelled semantics).

## What it found

Regret is bimodal: an empty or reverted record costs up to $108 per item-season (eight times a fault-free season),
while losing the last seconds of updates costs fractions of a cent. On real kernels, overwrite in place without
`fsync` left an empty record even on default ext4 at one update per second, and rename without `fsync` did so on
XFS and on ext4 with `noauto_da_alloc`; Btrfs produced none. Crash consistency, used as a filter, selected exactly the
costly designs on every real platform; data loss also flagged nine harmless ones. Among the other 17 designs the
choice is trivial unless a second of persist time per item-season costs more than about $0.12.
`lazyfs_semantics.py` is the probe showing which operations LazyFS treats as immediately durable.
