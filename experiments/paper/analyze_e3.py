"""E3: price the warm-start crash outcomes on real demand, real prices and the real store update stream.
Outputs v9/e3_results.json."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('FAULTREGRET_ROOT', os.path.abspath(os.path.join(HERE, '..', '..')))
import json, sys, time
import numpy as np
from scipy.stats import kendalltau
sys.path.insert(0, ROOT)
from faultregret.domains import retail_real as R
from faultregret.injectors.designs2 import DESIGNS, NAME

B = int(sys.argv[1]) if len(sys.argv) > 1 else 200
rows = json.load(open(ROOT + '/data/crash_v2.json'))
bench = {b['design']: b for b in json.load(open(ROOT + '/data/bench_v2.json'))}
W = R.load(ROOT + '/data/m5_episodes_v2.npz')
N = len(W['D'])
MODELS = ['posix', 'wb2', 'wb10', 'wb50']
cells = {(m, d): [r for r in rows if r['model'] == m and r['design'] == d] for m in MODELS for d in DESIGNS}
F = {k: R.Faults(v) for k, v in cells.items()}
updates_per_season = W['D'].sum(axis=1).mean()          # each sale of the item is one update of its record

def classical(m, d):
    rr = cells[(m, d)]
    loss = np.mean([r['acked'] if (r['status'] != 'ok' or r['recovered'] == 0) else max(0, r['acked'] - r['recovered']) for r in rr])
    incons = np.mean([r['status'] != 'ok' for r in rr])
    unusable = np.mean([(r['status'] != 'ok') or (r['recovered'] == 0) for r in rr])
    return dict(updates_lost=float(loss), inconsistency=float(incons), unusable=float(unusable),
                mean_lost_when_recovered=float(np.mean([max(0, r['acked'] - r['recovered']) for r in rr if r['status'] == 'ok' and r['recovered'] > 0] or [0])))

def tau(a, b):
    a, b = np.asarray(a), np.round(np.asarray(b), 2)
    if np.all(a == a[0]) or np.all(b == b[0]): return float('nan')
    return float(kendalltau(a, b)[0])

def perm_p(a, b, n=10000, seed=1):
    t0 = tau(a, b); rng = np.random.default_rng(seed); b = np.asarray(b); c = 0
    for _ in range(n):
        if abs(tau(a, rng.permutation(b))) >= abs(t0) - 1e-12: c += 1
    return (c + 1) / (n + 1)

out = dict(N=N, updates_per_season=float(updates_per_season), cells={}, models={}, B=B)
t0 = time.time()
for dm in ['ses', 'ma7', 'seasonal']:
    clean = R.simulate(W, model=dm)
    res = {}
    for m in MODELS:
        for d in DESIGNS:
            c = R.simulate(W, F[(m, d)], model=dm)
            r = c - clean
            res[(m, d)] = dict(dR=float(r.mean()), cvar=float(np.sort(r)[-max(1, int(0.05 * N)):].mean()),
                               p95=float(np.percentile(r, 95)))
            if dm == 'ses':
                res[(m, d)]['per_episode'] = [round(float(x), 4) for x in r]
                eb = np.random.default_rng(3).integers(0, N, (2000, N))
                res[(m, d)]['ci_episodes'] = [float(np.percentile(r[eb].mean(axis=1), 2.5)), float(np.percentile(r[eb].mean(axis=1), 97.5))]
    out['models'][dm] = dict(clean=float(clean.mean()),
                             cells={'%s|%s' % k: v for k, v in res.items()})
    print(dm, 'done %.0fs' % (time.time() - t0), flush=True)

# ---- primary analysis (SES): two-level bootstrap, phases, sweeps ----
dm = 'ses'
clean = R.simulate(W, model=dm)
rng = np.random.default_rng(11)
boot = {k: [] for k in cells}
for b in range(B):
    ep = rng.integers(0, N, N)
    Wb = {k: v[ep] for k, v in W.items()}
    cb = R.simulate(Wb, model=dm, seed=1000 + b)
    for k in cells:
        oi = rng.integers(0, F[k].n, F[k].n)           # resample crash outcomes within the cell
        boot[k].append(float((R.simulate(Wb, F[k], model=dm, seed=1000 + b, outcome_idx=oi) - cb).mean()))
    if b % 20 == 0: print('boot', b, '%.0fs' % (time.time() - t0), flush=True)
prim = out['models'][dm]['cells']
for k in cells:
    a = np.array(boot[k]); prim['%s|%s' % k]['ci'] = [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))] if B else None

# phases (exploratory)
for m in ['wb2', 'wb10']:
    for d in DESIGNS:
        pp = []
        for ph in range(3):
            pp.append(float((R.simulate(W, F[(m, d)], model=dm, onset=ph) - clean).mean() / R.exposure(W, ph)))
        prim['%s|%s' % (m, d)]['per_phase'] = pp
        mean = np.dot(pp, [R.exposure(W, p) for p in range(3)]) / 120.0
        prim['%s|%s' % (m, d)]['psi'] = float((max(pp) - min(pp)) / mean) if mean > 0 else 0.0

# rank agreement with bootstrap CIs and permutation tests
out['tau'] = {}
for m in MODELS:
    dr = [prim['%s|%s' % (m, d)]['dR'] for d in DESIGNS]
    cl = {d: classical(m, d) for d in DESIGNS}
    out['cells'][m] = cl
    entry = {}
    for meas in ['updates_lost', 'inconsistency']:
        x = [cl[d][meas] for d in DESIGNS]
        bt = [tau(x, [boot[(m, d)][b] for d in DESIGNS]) for b in range(B)] if B else []
        bt = [v for v in bt if not np.isnan(v)]
        entry[meas] = dict(tau=tau(x, dr), ci=[float(np.percentile(bt, 2.5)), float(np.percentile(bt, 97.5))] if bt else None,
                           p_perm=perm_p(x, dr))
    out['tau'][m] = entry

# sweeps (SES, wb2 and posix): fault rate, count interval, cost bands, stream granularity
out['sweeps'] = {}
Wi = R.load(ROOT + '/data/m5_episodes_v2.npz', item_stream=True)
for m in ['posix', 'wb2', 'wb10']:
    sw = {}
    for name, kw, WW in ([('lam=1/100', dict(lam=1 / 100), W), ('lam=1/10', dict(lam=1 / 10), W),
                          ('count=7', dict(count_every=7), W), ('count=28', dict(count_every=28), W),
                          ('item_stream', {}, Wi)] +
                         [('m=%.2f,h=%.2f' % (mg, hc), dict(margin=mg, carry=hc), W) for mg in (0.15, 0.237, 0.35) for hc in (0.15, 0.25, 0.35)]):
        c0 = R.simulate(WW, model=dm, **kw)
        sw[name] = {d: float((R.simulate(WW, F[(m, d)], model=dm, **kw) - c0).mean()) for d in DESIGNS}
        sw[name]['_clean'] = float(c0.mean())
    out['sweeps'][m] = sw
    print('sweeps', m, '%.0fs' % (time.time() - t0), flush=True)

out['boot'] = {'%s|%s' % k: v for k, v in boot.items()}
json.dump(out, open(HERE + '/e3_results.json', 'w'), indent=1)
print('done %.0fs' % (time.time() - t0))
