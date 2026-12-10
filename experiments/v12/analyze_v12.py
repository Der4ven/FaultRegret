"""v12 analysis: Study 1 priced with the open-source FaultRegret package.

Fault models: LazyFS (POSIX bound; writeback every 2, 10, 50 updates) and five real platforms (block-level snapshot,
1 update/s). Two-level BCa intervals (2,000 replicates; inner level drawn from `INNER` resamples of the outcomes).
Outputs v12_results.json.
"""
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.environ.get('FR_CORE', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'fr-core')))  # framework-core branch checkout

import faultregret as fr                                     # the open-source package
from faultregret.stats import kendall_tau_b, tie_share
from faultregret.mechanisms.storage import DESIGNS, NAME
sys.path.insert(0, os.environ.get('FR_EXAMPLE', os.path.join(os.environ.get('FR_CORE', '../fr-core'), 'examples', 'storage_durability')))
import retail as R

FAMILY = sys.argv[1] if len(sys.argv) > 1 else 'lazyfs'      # lazyfs | real
INNER = int(sys.argv[2]) if len(sys.argv) > 2 else 40
RESTART = sys.argv[3] if len(sys.argv) > 3 else 'config'
W = R.load(LAB + '/data/m5_episodes_v2.npz')
UPS = float(W['D'].sum(axis=1).mean())


OPEN_SECONDS = 16 * 3600


def scaled(rate):
    """The seasons with the store-wide update stream scaled to `rate` updates per second over a 16-hour trading day,
    keeping its daily pattern: the stream of a store whose record is updated at the rate the crashes were run at
    (M5 covers 3,049 products; a full assortment is updated far more often)."""
    Wr = dict(W)
    Wr['S'] = W['S'] * (rate * OPEN_SECONDS / W['S'].mean())
    return Wr


class Measured(fr.FaultModel):
    def __init__(self, name, rows):
        self.name = name
        self.rate = rows[0].get('rate') if rows else None
        self.rows = {d: [r for r in rows if r['design'] == d] for d in DESIGNS}
        self._f = {d: R.Faults(v) for d, v in self.rows.items()}

    def faults(self, m):
        return self._f[m]

    def resample(self, rng):
        rows = []
        for d, v in self.rows.items():
            rows += [v[i] for i in rng.integers(0, len(v), len(v))]
        return Measured(self.name, rows)  # keeps the rate of the rows


def models(family):
    if family == 'lazyfs':
        rows = json.load(open(LAB + '/data/crash_v2.json'))
        return [Measured(m, [r for r in rows if r['model'] == m]) for m in ['posix', 'wb2', 'wb10', 'wb50']]
    e = json.load(open(HERE + '/ext4_results.json'))
    if family == 'rates':
        return [Measured('ext4@%g' % r, [x for x in e if x['rate'] == r]) for r in [0.1, 1.0, 10.0, 100.0]]
    p = json.load(open(HERE + '/platform_results.json'))
    out = [Measured('ext4', [r for r in e if r['rate'] == 1.0])]
    for pf in ['ext4-noautoalloc', 'ext4-writeback', 'xfs', 'btrfs']:
        out.append(Measured(pf, [r for r in p if r['platform'] == pf]))
    return out


def classical(fm, d):
    rr = fm.rows[d]
    lost = np.mean([r['acked'] if (r['status'] != 'ok' or r['recovered'] == 0) else max(0, r['acked'] - r['recovered']) for r in rr])
    incons = np.mean([r['status'] != 'ok' for r in rr])
    rollback = np.mean([r['status'] == 'ok' and r['recovered'] == 0 for r in rr])
    return dict(lost=float(lost), inconsistency=float(incons), rollback=float(rollback))


t0 = time.time()
fms = models(FAMILY)
bench = json.load(open(HERE + '/bench_latency.json')) if os.path.exists(HERE + '/bench_latency.json') else None
if bench:
    lat = {(b['platform'], b['design']): b for b in bench}
    over = {d: lat[('ext4', d)]['p50_us'] * UPS / 1e6 for d in DESIGNS}
else:
    over = {b['design']: b['median_us'] * UPS / 1e6 for b in json.load(open(LAB + '/data/bench_v2.json'))}


WS = {}


def system(m, faults, seed):
    if faults is None:
        return R.simulate(W, None, seed=seed, restart=RESTART)
    if faults.rate is None:
        return R.simulate(W, faults.faults(m), seed=seed, restart=RESTART)
    if faults.rate not in WS:
        WS[faults.rate] = scaled(faults.rate)
    return R.simulate(WS[faults.rate], faults.faults(m), seed=seed, restart=RESTART)


study = fr.Study(system=system, batch=True, scenarios=range(len(W['D'])), mechanisms=DESIGNS, labels=NAME,
                 fault_models=fms, overhead=over, overhead_unit='s of persist time per item-season',
                 materiality=0.05 * 14.06, seed=2026, name='Study 1 (%s)' % FAMILY)
res = study.evaluate(boot=2000, inner=INNER if RESTART == 'config' else 0,
                     progress=lambda s: print('%5.0fs %s' % (time.time() - t0, s), flush=True))
print(res.report())

out = dict(family=FAMILY, restart=RESTART, inner=INNER, twin=float(res.twin.mean()), materiality=res.materiality,
           updates_per_item_season=UPS, overhead=over, cells={}, classical={}, frontier=res.frontier(),
           break_even=[dict(b, ci=list(b['ci'])) for b in res.break_even()], verdict=res.verdict())
for fm in fms:
    for d in DESIGNS:
        lo, hi = res.interval(fm.name, d)
        r = res.regret[(fm.name, d)]
        out['cells']['%s|%s' % (fm.name, d)] = dict(dR=res.mean(fm.name, d), ci=[lo, hi], material=res.material(fm.name, d),
                                                    cvar5=float(np.sort(r)[-max(1, len(r) // 20):].mean()),
                                                    **classical(fm, d))
# save the core arrays first, so post-processing can be redone without rerunning the simulations
import pickle
pickle.dump(dict(regret=res.regret, reps=res._reps, cells=res.cells, twin=res.twin, materiality=res.materiality,
                 overhead=over), open(HERE + '/v12_%s_%s.pkl' % (FAMILY, RESTART), 'wb'))
# classical measures as filters and as rankings, with two-level bootstrap intervals for tau-b at cent resolution
reps = res._reps
idx = {c: i for i, c in enumerate(res.cells)}
unit = 'updates'
vals_loss = {(fm.name, d): out['cells']['%s|%s' % (fm.name, d)]['lost'] for fm in fms for d in DESIGNS}
vals_inc = {(fm.name, d): out['cells']['%s|%s' % (fm.name, d)]['inconsistency'] for fm in fms for d in DESIGNS}
CK = {'data_loss': res.classical_check(vals_loss, flag=0.5, measure='data loss (%s)' % unit, resolution=0.01),
      'consistency': res.classical_check(vals_inc, flag=0.0, measure='inconsistency', resolution=0.01)}
for fm in fms:
    out['classical'][fm.name] = {}
    for key, vals in (('data_loss', vals_loss), ('consistency', vals_inc)):
        ck = CK[key][fm.name]
        x = [vals[(fm.name, d)] for d in DESIGNS]
        tb = []
        for b in range(reps.shape[0]):
            dr = np.round(np.array([reps[b, idx[(fm.name, d)]] for d in DESIGNS]), 2)
            t = kendall_tau_b(x, dr)
            if not np.isnan(t):
                tb.append(t)
        ck['tau_b_ci'] = [float(np.percentile(tb, 2.5)), float(np.percentile(tb, 97.5))] if tb else None
        ck['tau_b_unrounded'] = kendall_tau_b(x, [res.mean(fm.name, d) for d in DESIGNS])
        ck['tied_share_cents'] = tie_share([res.mean(fm.name, d) for d in DESIGNS], 0.01)
        out['classical'][fm.name][key] = ck
json.dump(out, open(HERE + '/v12_%s_%s.json' % (FAMILY, RESTART), 'w'), indent=1, default=float)
print('done %.0fs' % (time.time() - t0))
