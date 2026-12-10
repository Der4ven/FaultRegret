"""E4 / H5: end-to-end runs of the real advisor process on LazyFS versus replay pricing on the same seasons."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('FAULTREGRET_ROOT', os.path.abspath(os.path.join(HERE, '..', '..')))
import json, os, sys, time, random
import numpy as np
sys.path.insert(0, ROOT)
from faultregret.domains import retail_real as R
from faultregret.e2e import run_episode

LAM = 0.1
DESIGNS = ['log_fsync1', 'ow_none', 'rn_none', 'log_g10', 'log_g100', 'sq_wal_normal']
MODELS = sys.argv[1].split(',') if len(sys.argv) > 1 else ['posix', 'wb10']
OUTF = sys.argv[2] if len(sys.argv) > 2 else HERE + '/e4_results.json'
CRASHF = sys.argv[3] if len(sys.argv) > 3 else ROOT + '/data/crash_v2.json'
NE = 60
W = R.load(ROOT + '/data/m5_episodes_v2.npz', item_stream=True)
EPSEED = int(os.environ.get('EPSEED', 7)); SEEDBASE = int(os.environ.get('SEEDBASE', 1000))
if EPSEED == 7:
    eps = random.Random(7).sample(range(len(W['D'])), NE)
else:  # held-out: seasons disjoint from the development sample, fresh crash seeds
    dev = set(random.Random(7).sample(range(len(W['D'])), NE))
    eps = random.Random(EPSEED).sample([e for e in range(len(W['D'])) if e not in dev], NE)
Ws = {k: v[eps] for k, v in W.items()}
out = dict(episodes=eps, epseed=EPSEED, seedbase=SEEDBASE, lam=LAM, runs={}, replay={})
t0 = time.time()
clean = []
for i, e in enumerate(eps):
    ep = {k: v[e] for k, v in W.items()}
    clean.append(run_episode(ep, 'log_fsync1', 'posix', '/tmp/lfs2.mnt', '/tmp/faults2.fifo', crashes=False)[0])
out['clean'] = clean
for m in MODELS:
    for d in DESIGNS:
        rr = []
        for i, e in enumerate(eps):
            ep = {k: v[e] for k, v in W.items()}
            c, n, o = run_episode(ep, d, m, '/tmp/lfs2.mnt', '/tmp/faults2.fifo', lam=LAM, seed=SEEDBASE + i)
            rr.append(dict(regret=c - clean[i], crashes=n, restarts=o.count('restart')))
        out['runs']['%s|%s' % (m, d)] = rr
        while True:
            try:
                rows = json.load(open(CRASHF))
            except Exception:
                time.sleep(5); continue
            cell = [r for r in rows if r['model'] == m and r['design'] == d]
            if len(cell) >= 160: break
            time.sleep(30)
        F = R.Faults(cell)
        c0 = R.simulate(Ws, model='ses', lam=LAM)
        means = [float((R.simulate(Ws, F, model='ses', lam=LAM, seed=s) - R.simulate(Ws, model='ses', lam=LAM, seed=s)).mean()) for s in range(200)]
        out['replay']['%s|%s' % (m, d)] = dict(mean=float(np.mean(means)), lo=float(np.percentile(means, 2.5)), hi=float(np.percentile(means, 97.5)))
        e2e = float(np.mean([r['regret'] for r in rr]))
        print('%-5s %-14s e2e %7.2f  replay %7.2f [%7.2f, %7.2f]  %s  %.0fs' % (m, d, e2e, *[out['replay']['%s|%s' % (m, d)][k] for k in ('mean', 'lo', 'hi')],
              'IN' if out['replay']['%s|%s' % (m, d)]['lo'] <= e2e <= out['replay']['%s|%s' % (m, d)]['hi'] else 'OUT', time.time() - t0), flush=True)
        json.dump(out, open(OUTF, 'w'), indent=1)
