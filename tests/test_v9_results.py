"""The headline values of the paper (v9) must be reproduced from the released crash outcomes and M5 data."""
import json, os
import pytest
from faultregret.domains import retail_real as R

HERE = os.path.dirname(__file__)
W = R.load(os.path.join(HERE, '..', 'data', 'm5_episodes_v2.npz'))
ROWS = json.load(open(os.path.join(HERE, '..', 'data', 'crash_v2.json')))
C0 = R.simulate(W)


def regret(design, model):
    F = R.Faults([r for r in ROWS if r['design'] == design and r['model'] == model])
    return float((R.simulate(W, F) - C0).mean())


def test_fault_free_cost():
    assert round(float(C0.mean()), 2) == 14.06


@pytest.mark.parametrize('design,model,value', [('rn_none', 'wb2', 60.66), ('ow_none', 'posix', 108.15), ('log_g100', 'posix', 0.16)])
def test_headline_regret(design, model, value):
    assert round(regret(design, model), 2) == value


def test_restart_recount_sensitivity():
    """With a stock recount on restart, an unusable state costs much less but stays material (> 5% of a clean season)."""
    F = R.Faults([r for r in ROWS if r['design'] == 'ow_none' and r['model'] == 'posix'])
    c0 = R.simulate(W, restart='recount')
    v = float((R.simulate(W, F, restart='recount') - c0).mean())
    assert round(v, 2) == 18.83 and v > 0.05 * float(c0.mean())
