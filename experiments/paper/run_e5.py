"""E5: autoscaler on 14 real AWS load traces, 15 transport-level fault configurations over real TCP sockets.
Regret vs classical measures (samples lost, staleness, estimate RMSE). Output v9/e5_results.json."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('FAULTREGRET_ROOT', os.path.abspath(os.path.join(HERE, '..', '..')))
import json, sys, time
import numpy as np
from scipy.stats import kendalltau
sys.path.insert(0, ROOT)
from faultregret.domains import autoscaler as A

L = A.load_traces(os.environ.get('NAB_DIR', ROOT + '/data/nab'))
SEEDS = [1, 2, 3]
out = dict(traces=list(L), configs=['%s:%s' % c for c in A.CONFIGS], penalty={})
t0 = time.time()
for pen in [3.0, 10.0, 30.0]:
    per = {}
    for name, x in L.items():
        c0 = A.run(x, penalty=pen)['cost']
        for k, lv in A.CONFIGS:
            rs = [A.run(x, k, lv, seed=s, penalty=pen) for s in SEEDS]
            per.setdefault('%s:%s' % (k, lv), []).append(dict(
                regret=float(np.mean([r['cost'] for r in rs]) - c0), rel=float((np.mean([r['cost'] for r in rs]) - c0) / c0),
                lost=float(np.mean([r['lost'] for r in rs])), staleness=float(np.mean([r['staleness'] for r in rs])),
                rmse=float(np.mean([r['rmse'] for r in rs]))))
    cfgs = list(per)
    agg = {c: {m: float(np.mean([v[m] for v in per[c]])) for m in ['regret', 'rel', 'lost', 'staleness', 'rmse']} for c in cfgs}
    reg = [agg[c]['rel'] for c in cfgs]
    taus = {}
    rng = np.random.default_rng(5)
    for meas in ['lost', 'staleness', 'rmse']:
        x = [agg[c][meas] for c in cfgs]
        t = float(kendalltau(x, reg)[0])
        bt = []
        for _ in range(2000):                                   # bootstrap over traces
            idx = rng.integers(0, len(L), len(L))
            rb = [np.mean([per[c][i]['rel'] for i in idx]) for c in cfgs]
            xb = [np.mean([per[c][i][meas] for i in idx]) for c in cfgs]
            bt.append(kendalltau(xb, rb)[0])
        perm = sum(abs(kendalltau(x, np.random.default_rng(i).permutation(reg))[0]) >= abs(t) for i in range(5000))
        taus[meas] = dict(tau=t, ci=[float(np.nanpercentile(bt, 2.5)), float(np.nanpercentile(bt, 97.5))], p_perm=(perm + 1) / 5001)
    neg = {c: sum(v['regret'] < 0 for v in per[c]) for c in cfgs}
    out['penalty'][str(pen)] = dict(agg=agg, tau=taus, negative_regret_traces=neg, per=per)
    print('penalty', pen, {m: round(v['tau'], 2) for m, v in taus.items()}, '%.0fs' % (time.time() - t0), flush=True)
json.dump(out, open(HERE + '/e5_results.json', 'w'), indent=1)
