"""Incident analysis (Mode C): replay one season against its fault-free twin and attribute the regret to each
crash with exact Shapley values (the average marginal cost of a crash over all orders in which crashes occur)."""
import itertools
import math

import numpy as np

from .domains import retail_real as R


def _episode(W, i):
    return {k: v[i:i + 1] for k, v in W.items()}


def explain(W, faults, episode, model='ses', lam=1 / 30, seed=2026, max_crashes=10, **kw):
    N, T = W['D'].shape
    U, TAU, PICK, BIN = R.draws(N, T, seed)
    Wi = _episode(W, episode)
    u, tau, pick, b = U[episode:episode + 1], TAU[episode:episode + 1], PICK[episode:episode + 1], BIN[episode:episode + 1]
    days = [int(t) for t in np.where(u[0] < lam)[0]][:max_crashes]
    clean = float(R.simulate(Wi, model=model, lam=lam, rand=(u, tau, pick, b), **kw)[0])

    def cost_of(subset):
        uu = np.ones_like(u)
        for t in subset:
            uu[0, t] = 0.0
        return float(R.simulate(Wi, faults, model=model, lam=lam, rand=(uu, tau, pick, b), **kw)[0])

    memo = {}
    def v(S):
        S = tuple(sorted(S))
        if S not in memo:
            memo[S] = cost_of(S) - clean if S else 0.0
        return memo[S]

    n = len(days); phi = {}
    for i, d in enumerate(days):
        others = [x for x in days if x != d]; tot = 0.0
        for k in range(n):
            for S in itertools.combinations(others, k):
                w = math.factorial(k) * math.factorial(n - k - 1) / math.factorial(n)
                tot += w * (v(S + (d,)) - v(S))
        phi[d] = tot
    o = [int(pick[0, t] % faults.n) for t in days]
    rows = [dict(day=d, phase=['weekday', 'weekend', 'event day'][int(W['P'][episode, d])], time_of_day=float(tau[0, d]),
                 outcome='unusable' if faults.unusable[o[j]] else 'lost %d updates' % faults.lost[o[j]],
                 shapley=phi[d], alone=v((d,))) for j, d in enumerate(days)]
    return dict(episode=episode, item=str(W['item'][episode]), store=str(W['store'][episode]), start=str(W['start'][episode]),
                clean_cost=clean, regret=v(tuple(days)), crashes=rows,
                interaction=v(tuple(days)) - sum(r['alone'] for r in rows))


def worst_episode(W, faults, model='ses', lam=1 / 30, seed=2026, **kw):
    r = R.simulate(W, faults, model=model, lam=lam, seed=seed, **kw) - R.simulate(W, model=model, lam=lam, seed=seed, **kw)
    return int(np.argmax(r)), r
