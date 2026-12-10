"""Real-demand (M5) study: the qualitative findings must hold on real Walmart sales."""
import os

import pytest

from faultregret import adapter as A
from faultregret.engine import run

ADAPTER = os.path.join(os.path.dirname(__file__), '..', 'adapters', 'retail_m5_storage.yaml')


@pytest.fixture(scope='module')
def R():
    return run(A.load(ADAPTER), log=lambda *a: None)


def test_episodes_are_real(R):
    assert R['episodes'] == 3073


def test_consistent_but_costly_survives(R):
    wb = R['designs']['writeback']
    cb = R['measures']['writeback']['consistent_but_costly']
    assert len(cb) == 4
    assert all(0.2 < wb[d]['dR'] / R['clean_cost'] < 0.3 for d in cb)
    assert round(R['measures']['writeback']['tau_consistency'], 2) == 0.52


def test_same_cost_optimal_choice(R):
    for m in R['models']:
        assert R['selection'][m]['frontier'] == ['log_fsync10', 'log_fsync1']
    assert 3000 < R['selection']['writeback']['break_even'][0]['price'] < 4000


def test_real_timing_effect_is_weekly_and_small(R):
    g = R['designs']['writeback']['log_fsync10']
    assert g['per_phase'][1] > g['per_phase'][0]          # a crash before/at the weekend costs more
    assert g['psi'] < 0.5
