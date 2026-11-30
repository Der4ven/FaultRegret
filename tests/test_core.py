import math
import os
import subprocess
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import faultregret as fr
from faultregret.stats import bca, kendall_tau_b, mean_ci, tie_share

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


# ---------------------------------------------------------------- a tiny system with known regret
class Lose(fr.FaultModel):
    """Each scenario has one fault; mechanism m loses `loss[m]` units with probability p."""
    def __init__(self, name, p):
        self.name, self.p = name, p


LOSS = {'none': 10.0, 'cheap': 4.0, 'safe': 0.0}
OVER = {'none': 0.0, 'cheap': 1.0, 'safe': 3.0}


def system(scenario, mechanism, faults, streams):
    base = streams('demand').normal(100, 5)           # shared by twin and every mechanism
    if faults is None:
        return base
    hit = streams('faults').random() < faults.p
    return base + (LOSS[mechanism] if hit else 0.0), {'hits': float(hit)}


def make(p=0.5, n=400, **kw):
    return fr.Study(system=system, scenarios=list(range(n)), mechanisms=list(LOSS), fault_models=[Lose('f', p)],
                    overhead=OVER, overhead_unit='ms', materiality=1.0, **kw)


def test_pairing_removes_scenario_noise():
    res = make().evaluate(boot=500)
    # regret = loss x hit indicator exactly: no trace of the N(100, 5) demand noise
    for m in LOSS:
        r = res.regret[('f', m)]
        assert set(np.round(r, 9)) <= {0.0, LOSS[m]}


def test_regret_and_interval_cover_truth():
    res = make(p=0.5, n=2000).evaluate(boot=1000)
    assert abs(res.mean('f', 'none') - 5.0) < 0.5
    lo, hi = res.interval('f', 'none')
    assert lo < 5.0 < hi
    assert res.mean('f', 'safe') == 0.0


def test_frontier_break_even_and_choice():
    res = make(p=0.5, n=2000).evaluate(boot=500)
    front = [x['mechanism'] for x in res.frontier()]
    assert front == ['none', 'cheap', 'safe']
    be = res.break_even()
    # none -> cheap: (5 - 2) / 1 = 3 per ms; cheap -> safe: (2 - 0) / 2 = 1 per ms
    assert abs(be[0]['price'] - 3.0) < 0.4 and abs(be[1]['price'] - 1.0) < 0.2
    assert be[0]['ci'][0] < be[0]['price'] < be[0]['ci'][1]
    assert res.choose(kappa=10.0) == 'none' and res.choose(kappa=0.1) == 'safe'


def test_verdict_cases():
    res = make(p=0.5, n=500).evaluate(boot=200)
    v = res.verdict()
    assert 'safe is the cheapest mechanism whose regret is immaterial' in v
    rare = make(p=0.01, n=500).evaluate(boot=200)
    assert 'immaterial for every mechanism' in rare.verdict()


def test_classical_check_and_recorded_measures():
    res = make(p=0.5, n=500).evaluate(boot=200)
    hits = res.measure('hits')
    assert set(hits) == {('f', m) for m in LOSS}
    # 'hits' is the same for every mechanism: as a filter it flags all three, but only two are material
    c = res.classical_check(hits, flag=0.1, measure='faults seen')['f']
    assert c['recall'] == 1.0 and abs(c['precision'] - 2 / 3) < 1e-9 and c['false_alarms'] == ['safe']


def test_two_level_bootstrap_with_replay():
    outcomes = {'none': [10.0] * 5 + [0.0] * 5, 'cheap': [4.0] * 3 + [0.0] * 7, 'safe': [0.0] * 10}
    rp = fr.Replay('measured', outcomes)

    def sys2(scenario, mechanism, faults, streams):
        base = streams('d').normal(50, 2)
        return base if faults is None else base + faults.outcome(mechanism, streams('u').random())
    st = fr.Study(system=sys2, scenarios=list(range(300)), mechanisms=list(outcomes), fault_models=[rp],
                  overhead=OVER, materiality=1.0)
    one = st.evaluate(boot=500)
    two = st.evaluate(boot=500, inner=20)
    w1 = np.diff(one.interval('measured', 'none'))[0]
    w2 = np.diff(two.interval('measured', 'none'))[0]
    assert w2 > w1            # resampling the 10 measured outcomes widens the interval


def test_stats():
    rng = np.random.default_rng(0)
    x = rng.exponential(1.0, 300)
    est, (lo, hi) = mean_ci(x, boot=2000)
    assert lo < est < hi and hi - lo < 0.5
    assert kendall_tau_b([1, 2, 3, 4], [1, 2, 3, 4]) == 1.0
    assert kendall_tau_b([1, 2, 3, 4], [4, 3, 2, 1]) == -1.0
    assert math.isnan(kendall_tau_b([1, 1, 1], [1, 2, 3]))
    try:
        from scipy.stats import kendalltau
        a, b = [1, 2, 2, 3, 5, 5], [2, 1, 3, 3, 4, 6]
        assert abs(kendall_tau_b(a, b) - kendalltau(a, b)[0]) < 1e-12
    except ImportError:
        pass
    assert tie_share([0.0, 0.001, 0.002, 5.0], 0.01) == 0.5
    assert bca([1.0] * 10, 1.0, [1.0] * 5) == (1.0, 1.0)


def test_quickstart_runs():
    out = subprocess.run([sys.executable, os.path.join(ROOT, 'examples', 'retry_policy', 'study.py')],
                         capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr
    assert 'verdict:' in out.stdout and 'backoff, then defer' in out.stdout
