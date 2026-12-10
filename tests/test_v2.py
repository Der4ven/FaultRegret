"""Tests for the v2 components: warm-start designs, real-cost pricing, explain, selection."""
import json, os, tempfile
import numpy as np
import pytest
from faultregret.injectors.designs2 import DESIGNS, make, load_state
from faultregret.domains import retail_real as R
from faultregret import select as S

DATA = os.path.join(os.path.dirname(__file__), '..', 'data', 'm5_episodes_v2.npz')


@pytest.mark.parametrize('design', DESIGNS)
def test_designs_roundtrip(design):
    d = tempfile.mkdtemp()
    ds = make(design, d); ds.setup(dict(n=0, stock=1000, sales_today=0, history=[30] * 7))
    for n in range(1, 30):
        for _ in ds.persist(dict(n=n, stock=1000 - n, sales_today=n, history=[30] * 7)): pass
    if hasattr(ds, 'c') and ds.c is not None: ds.c.close()
    if getattr(ds, 'fd', None): os.close(ds.fd)
    n, st = type(make(design, d)).recover(d)
    assert (n, st) == (29, 'ok')
    assert load_state(design, d)['n'] == 29


@pytest.fixture(scope='module')
def W():
    return R.load(DATA, episodes=300)


def test_no_fault_no_regret(W):
    rows = [dict(status='ok', recovered=10, stop_event=10, acked=10)] * 5
    F = R.Faults(rows)
    assert np.allclose(R.simulate(W, F), R.simulate(W))


def test_total_loss_costs_more_than_partial(W):
    tot = R.Faults([dict(status='empty', recovered=0, stop_event=150, acked=150)])
    part = R.Faults([dict(status='ok', recovered=145, stop_event=150, acked=150)])
    c0 = R.simulate(W)
    assert (R.simulate(W, tot) - c0).mean() > (R.simulate(W, part) - c0).mean() >= -0.01


def test_pairing_is_exact(W):
    assert np.array_equal(R.simulate(W, seed=3), R.simulate(W, seed=3))


def test_explain_shapley_sums_to_regret(W):
    from faultregret.explain import explain
    F = R.Faults([dict(status='empty', recovered=0, stop_event=150, acked=150)])
    r = explain(W, F, 0, lam=0.08, max_crashes=6)
    assert abs(sum(c['shapley'] for c in r['crashes']) - r['regret']) < 1e-6


def test_break_even_rule():
    items = [dict(name='cheap', dR=10.0, O=1.0), dict(name='safe', dR=0.0, O=3.0)]
    r = S.select(items, kappa=4)
    assert r['break_even'][0]['price'] == 5 and r['best_for_price']['design'] == 'safe'
