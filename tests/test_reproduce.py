"""Acceptance tests: the prototype must reproduce the numbers reported in the paper."""
import json
import os

import pytest

from faultregret import adapter as A
from faultregret import select as S
from faultregret.engine import run

HERE = os.path.dirname(__file__)
ADAPTER = os.path.join(HERE, '..', 'adapters', 'retail_storage.yaml')
PAPER = os.path.join(HERE, 'paper_values.json')      # decision_results.json of the paper


@pytest.fixture(scope='module')
def R():
    return run(A.load(ADAPTER), log=lambda *a: None)


@pytest.fixture(scope='module')
def P():
    return json.load(open(PAPER))


def test_clean_cost(R, P):
    assert R['clean_cost'] == pytest.approx(P['clean'], rel=1e-9)


@pytest.mark.parametrize('model', ['posix', 'writeback'])
def test_regret_per_design(R, P, model):
    for d, v in P['designs'][model].items():
        assert R['designs'][model][d]['dR'] == pytest.approx(v['dR'], abs=1e-6), d
        assert R['designs'][model][d]['per_phase'] == pytest.approx(v['per_phase'], abs=1e-9), d


def test_rank_agreement(R):
    assert round(R['measures']['posix']['tau_updates_lost'], 2) == 0.89
    assert round(R['measures']['writeback']['tau_updates_lost'], 2) == 0.93
    assert round(R['measures']['writeback']['tau_consistency'], 2) == 0.52
    assert len(R['measures']['writeback']['consistent_but_costly']) == 4


def test_crash_outcomes(R):
    wb = R['designs']['writeback']
    assert round(100 * wb['rename_nofsync']['classical']['p_total_loss']) == 94
    assert all(R['designs'][m][d]['classical']['p_corrupt'] == 0 for m in R['models'] for d in R['designs'][m])


def test_cost_optimal_selection(R):
    sel = R['selection']['writeback']
    assert sel['frontier'] == ['log_fsync10', 'log_fsync1']
    assert round(sel['break_even'][0]['price']) == 3232
    assert round(R['selection']['posix']['break_even'][0]['price'], -2) == 2700
    assert sel['best_for_price']['design'] == 'log_fsync1'          # kappa = 1000 < break-even


def test_timing_and_tail(R):
    g = R['designs']['writeback']['log_fsync10']
    assert [round(x, 1) for x in g['per_phase']] == [7.0, 16.6, 0.2]
    assert round(g['psi'], 1) == 2.0
    assert round(g['cvar'] / g['dR'], 1) == 5.1


def test_selection_rules():
    items = [dict(name='a', dR=10, O=1), dict(name='b', dR=0, O=3), dict(name='c', dR=12, O=2)]
    r = S.select(items, kappa=4, budget=2)
    assert r['dominated'] == ['c'] and r['break_even'][0]['price'] == 5
    assert r['best_for_price']['design'] == 'b' and r['best_within_budget']['design'] == 'a'


def test_applicability_rejects():
    a = A.load(ADAPTER)
    a['applicability']['cost_can_be_stated'] = False
    with pytest.raises(A.AdapterError):
        A.validate(a)
