"""Case study: how should an application persist a small, frequently updated record?

19 persistence mechanisms (faultregret.mechanisms.storage) were crashed under LazyFS's modelled semantics (POSIX
bound; writeback every 2, 10 or 50 updates) and on real Linux file systems by block-level snapshot (ext4 with
default options, ext4 without auto_da_alloc, ext4 data=writeback, XFS, Btrfs). The outcomes are priced in a store
replenishment advisor on real Walmart (M5) seasons: the record is the advisor's stock record, updated by every sale
in the store, and a bad record means wrong orders until the next physical count.

    python prepare_m5.py /path/to/m5-forecasting-accuracy        # once; M5 data from Kaggle
    python study.py --models real                                # or lazyfs, or all

Crash outcomes are included in data/; rerun them with run_crashes.py on Linux (root, loop devices, LazyFS).
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, '..', '..')))
sys.path.insert(0, HERE)
import faultregret as fr
from faultregret.mechanisms.storage import DESIGNS, NAME
import retail as R


OPEN_SECONDS = 16 * 3600


class Measured(fr.FaultModel):
    """Crash outcomes measured for one persistence semantics or platform, replayed into the advisor."""

    def __init__(self, name, rows):
        self.name = name
        self.rate = rows[0].get('rate') if rows else None      # real-platform crashes: updates per second
        self.rows = {d: [r for r in rows if r['design'] == d] for d in DESIGNS}
        self._f = {d: R.Faults(v) for d, v in self.rows.items() if v}

    def faults(self, mechanism):
        return self._f[mechanism]

    def resample(self, rng):
        rows = []
        for d, v in self.rows.items():
            rows += [v[i] for i in rng.integers(0, len(v), len(v))]
        return Measured(self.name, rows)


def fault_models(which):
    out = []
    if which in ('lazyfs', 'all'):
        rows = json.load(open(os.path.join(HERE, 'data', 'lazyfs_outcomes.json')))
        for m in ['posix', 'wb2', 'wb10', 'wb50']:
            out.append(Measured('LazyFS ' + m, [r for r in rows if r['model'] == m]))
    if which in ('real', 'all'):
        rows = json.load(open(os.path.join(HERE, 'data', 'platform_outcomes.json')))
        for p in ['ext4', 'ext4-noautoalloc', 'ext4-writeback', 'xfs', 'btrfs']:
            sel = [r for r in rows if r.get('platform', 'ext4') == p and r['rate'] == 1.0]
            if sel:
                out.append(Measured(p, sel))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--models', default='real', choices=['real', 'lazyfs', 'all'])
    ap.add_argument('--episodes', default=os.path.join(HERE, 'data', 'm5_episodes.npz'))
    ap.add_argument('--restart', default='config', choices=['config', 'recount'])
    ap.add_argument('--boot', type=int, default=2000)
    ap.add_argument('--inner', type=int, default=0)
    ap.add_argument('--kappa', type=float, default=None, help='price of one second of persist time per item-season')
    a = ap.parse_args()
    W = R.load(a.episodes)
    bench = {b['design']: b for b in json.load(open(os.path.join(HERE, 'data', 'overhead.json'))) if b['platform'] == 'ext4'}
    per_season = W['D'].sum(axis=1).mean()                                     # the item's own updates per season
    overhead = {d: bench[d]['p50_us'] * per_season / 1e6 for d in DESIGNS}     # seconds of persist time per season

    scaled = {}

    def stream(rate):
        """The seasons with the store-wide update stream scaled to the rate the crashes were run at (16-hour day)."""
        if rate not in scaled:
            Wr = dict(W)
            Wr['S'] = W['S'] * (rate * OPEN_SECONDS / W['S'].mean())
            scaled[rate] = Wr
        return scaled[rate]

    def system(mechanism, faults, seed):
        if faults is None:
            return R.simulate(W, None, seed=seed, restart=a.restart)
        Wx = W if faults.rate is None else stream(faults.rate)
        return R.simulate(Wx, faults.faults(mechanism), seed=seed, restart=a.restart)

    study = fr.Study(system=system, batch=True, scenarios=range(len(W['D'])), mechanisms=DESIGNS, labels=NAME,
                     fault_models=fault_models(a.models), overhead=overhead,
                     overhead_unit='s of persist time per item-season', name='persistence of a stock record',
                     seed=2026)
    res = study.evaluate(boot=a.boot, inner=a.inner, progress=lambda s: print(s, file=sys.stderr))
    print(res.report(kappa=a.kappa))


if __name__ == '__main__':
    main()
