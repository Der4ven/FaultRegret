"""Rank-agreement intervals that resample BOTH rankings.

The original analysis resampled seasons and crash outcomes for regret but kept the classical measures fixed,
which makes the interval degenerate whenever the classical ranking has many ties. This script replays the
exact random draws of analyze_e3.py (same generator, same call order) to recover the crash-outcome indices of
every bootstrap replicate, recomputes the classical measures on those same resampled outcomes, and pairs them
with the stored bootstrap regrets. Reports tau_b at cent resolution and unrounded.
"""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('FAULTREGRET_ROOT', os.path.abspath(os.path.join(HERE, '..', '..')))
import json, sys
import numpy as np
from scipy.stats import kendalltau
sys.path.insert(0, ROOT)
from faultregret.injectors.designs2 import DESIGNS

E = json.load(open(HERE + '/e3_results.json'))
rows = json.load(open(ROOT + '/data/crash_v2.json'))
MODELS = ['posix', 'wb2', 'wb10', 'wb50']
cells = {(m, d): [r for r in rows if r['model'] == m and r['design'] == d] for m in MODELS for d in DESIGNS}
N, B = E['N'], E['B']

rng = np.random.default_rng(11)                      # same generator and order as analyze_e3.py
OI = {k: [] for k in cells}
for b in range(B):
    rng.integers(0, N, N)
    for k in cells:
        n = len(cells[k]); OI[k].append(rng.integers(0, n, n))
    # analyze_e3 draws nothing else from rng inside the loop

def classical(rr):
    loss = np.mean([r['acked'] if (r['status'] != 'ok' or r['recovered'] == 0) else max(0, r['acked'] - r['recovered']) for r in rr])
    return dict(updates_lost=float(loss), inconsistency=float(np.mean([r['status'] != 'ok' for r in rr])))

def tau(a, b, cents):
    a = np.asarray(a); b = np.round(np.asarray(b), 2) if cents else np.asarray(b)
    if np.all(a == a[0]) or np.all(b == b[0]): return float('nan')
    return float(kendalltau(a, b)[0])

out = {}
for m in MODELS:
    out[m] = {}
    pt = {meas: [classical(cells[(m, d)])[meas] for d in DESIGNS] for meas in ('updates_lost', 'inconsistency')}
    dr = [E['models']['ses']['cells']['%s|%s' % (m, d)]['dR'] for d in DESIGNS]
    for meas in ('updates_lost', 'inconsistency'):
        res = {}
        for cents in (True, False):
            bt = []
            for b in range(B):
                x = [classical([cells[(m, d)][i] for i in OI[(m, d)][b]])[meas] for d in DESIGNS]
                y = [E['boot']['%s|%s' % (m, d)][b] for d in DESIGNS]
                bt.append(tau(x, y, cents))
            nan = int(np.sum(np.isnan(bt))); bt = [v for v in bt if not np.isnan(v)]
            res['cents' if cents else 'raw'] = dict(tau=tau(pt[meas], dr, cents),
                                                   ci=[float(np.percentile(bt, 2.5)), float(np.percentile(bt, 97.5))] if bt else None,
                                                   undefined=nan, B=B)
        out[m][meas] = res
json.dump(out, open(HERE + '/tau_boot2.json', 'w'), indent=1)
for m in MODELS:
    for meas in ('updates_lost', 'inconsistency'):
        r = out[m][meas]
        print('%-5s %-13s cents %5.2f %s | raw %5.2f %s' % (m, meas, r['cents']['tau'], r['cents']['ci'] and [round(v, 2) for v in r['cents']['ci']],
                                                       r['raw']['tau'], r['raw']['ci'] and [round(v, 2) for v in r['raw']['ci']]))
