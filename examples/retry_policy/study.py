"""Quickstart: choosing a retry policy for a checkout service that calls a flaky payment API.

Everything here is synthetic and runs in seconds; the point is the shape of a FaultRegret study.

    system      a day of checkouts; each checkout calls the payment API; a failed checkout loses its basket margin,
                and every second a customer waits beyond 2 s costs a little goodwill
    mechanisms  no retry, 3 immediate retries, 3 retries with exponential backoff, a hedged second request, and
                backoff followed by accepting the order and authorizing the payment later (some are then declined)
    faults      API outages: short blips (seconds) or incidents (about a minute), two fault models
    overhead    extra API calls per day (the provider bills per call)
    classical   availability (share of checkouts that eventually succeed): is it an adequate guide here?

Run:  python examples/retry_policy/study.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
import faultregret as fr

MECH = {
    'none':    dict(retries=0, backoff=0.0, hedge=False),
    'retry3':  dict(retries=3, backoff=0.0, hedge=False),
    'backoff': dict(retries=3, backoff=1.0, hedge=False),       # waits 1, 2, 4 s
    'hedge':   dict(retries=0, backoff=0.0, hedge=True),        # a second request after 0.5 s, first answer wins
    'defer':   dict(retries=3, backoff=1.0, hedge=False, defer=True),   # backoff, then accept and authorize later
}
DEFER_FAIL = 0.03          # share of deferred payments later declined: the goods are gone, the basket value is lost
LABELS = {'none': 'no retry', 'retry3': '3 immediate retries', 'backoff': '3 retries, backoff', 'hedge': 'hedged request',
          'defer': 'backoff, then defer'}


class Outages(fr.FaultModel):
    """Outages arrive as a Poisson process; each lasts an exponential time with the given mean (seconds)."""

    def __init__(self, name, per_day, mean_s):
        self.name, self.per_day, self.mean_s = name, per_day, mean_s

    def windows(self, rng):
        k = rng.poisson(self.per_day)
        start = np.sort(rng.uniform(0, 86400, k))
        return np.stack([start, start + rng.exponential(self.mean_s, k)], axis=1) if k else np.zeros((0, 2))


def _down(t, w):
    """Vectorized: is the API down at each time in t, given outage windows w (sorted by start)?"""
    if not len(w):
        return np.zeros(len(t), bool)
    reach = np.maximum.accumulate(w[:, 1])
    i = np.searchsorted(w[:, 0], t, side='right') - 1
    return (i >= 0) & (reach[np.maximum(i, 0)] > t)


def system(scenario, mechanism, faults, streams):
    """One day: lost margin of failed checkouts + waiting cost. Returns (cost, classical measures)."""
    m = MECH[mechanism]
    arr = streams('checkouts')
    n = arr.poisson(scenario['checkouts'])
    times = np.sort(arr.uniform(0, 86400, n))
    margin = arr.gamma(2.0, scenario['margin'] / 2.0, n)
    w = faults.windows(streams('outages')) if faults else np.zeros((0, 2))
    tries = [0.0] + [m['backoff'] * (2 ** i) if m['backoff'] else 0.05 * (i + 1) for i in range(m['retries'])]
    ok = np.zeros(n, bool)
    wait = np.zeros(n)
    calls = 0
    for dt in tries:
        todo = ~ok
        calls += int(todo.sum())
        up = todo & ~_down(times + dt, w)
        wait[up] = dt
        ok |= up
    if m['hedge']:
        calls += n
        late = ~ok & ~_down(times + 0.5, w)
        wait[late] = 0.5
        ok |= late
    wait[~ok] = tries[-1]
    lost = margin[~ok].sum()
    if m.get('defer'):                      # the order goes through; some deferred payments are declined later
        declined = streams('declines').random(n) < DEFER_FAIL
        lost = (margin / 0.25)[~ok & declined].sum()
    cost = float(lost + 0.02 * np.maximum(0.0, wait - 2.0).sum())
    return cost, {'failed checkouts': float((~ok).sum()), 'API calls': float(calls)}


def overhead_calls_per_day(scenario_mean=4000):
    # extra API calls per checkout on a healthy day (no outage): retries cost nothing then, hedging doubles calls
    return {'none': 0.0, 'retry3': 0.0, 'backoff': 0.0, 'hedge': float(scenario_mean), 'defer': 0.0}


if __name__ == '__main__':
    rng = np.random.default_rng(1)
    days = [dict(checkouts=int(rng.integers(3000, 5000)), margin=float(rng.uniform(4, 8))) for _ in range(120)]
    study = fr.Study(system=system, scenarios=days, mechanisms=list(MECH), labels=LABELS,
                     fault_models=[Outages('blips (3 s, 30/day)', 30, 3.0), Outages('incidents (1 min, 2/day)', 2, 60.0)],
                     overhead=overhead_calls_per_day(), overhead_unit='extra API calls per day', name='retry policy',
                     materiality=10.0)        # a regret under $10 a day is not worth acting on
    res = study.evaluate(boot=2000)
    print(res.report(kappa=0.0004))       # the provider charges $0.0004 per call
    # Is a cheap measure, failed checkouts per day, an adequate guide? A builder would reject a policy that fails
    # more than 5 checkouts a day.
    print()
    failed = res.measure('failed checkouts')
    for fm, c in res.classical_check(failed, flag=5.0, measure='failed checkouts').items():
        print('%-28s failed checkouts as a filter: precision %.2f, recall %.2f, misses %s, false alarms %s'
              % (fm, c['precision'], c['recall'], c['misses'], c['false_alarms']))
