"""Acceptance tests: the decision-support output and the paper's v12 numbers."""
import json
import os

import numpy as np

from faultregret import decide as D
from faultregret.cli import main

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, 'experiments', 'paper')


def _j(name):
    return json.load(open(os.path.join(EXP, name)))


def test_real_platforms_two_unsafe_designs_and_trivial_choice():
    r = D.decide_storage()                                   # five real file systems
    assert sorted(r['unsafe']) == ['ow_none', 'rn_none'] and len(r['safe']) == 17
    assert r['cheapest_safe'] == 'log_none'
    assert round(r['trivial_below_kappa'], 3) == 0.115
    assert round(r['unsafe']['rn_none']['per_model']['XFS'], 2) == 108.15
    assert 'Btrfs' not in r['unsafe']['ow_none']['per_model']


def test_price_of_overhead_and_triviality():
    assert D.decide_storage(kappa=0.01)['trivial'] is True
    assert D.decide_storage(kappa=1.0)['trivial'] is False


def test_classical_filters_by_fault_model():
    real = D.decide_storage()['per_model']
    for p in ['ext4', 'ext4-noautoalloc', 'ext4-writeback', 'xfs']:
        assert real[p]['consistency']['precision'] == 1.0 and real[p]['consistency']['recall'] == 1.0
        assert len(real[p]['data_loss']['false_alarms']) == 9
    lz = D.decide_storage(view='lazyfs')['per_model']
    assert lz['posix']['consistency']['recall'] < 0.2 and lz['posix']['data_loss']['recall'] == 1.0


def test_classical_views_on_real_platforms():
    c = D.decide_storage()['classical']
    assert c == dict(durability='log_fdatasync1', consistency='log_none')


def test_recount_keeps_unsafe_designs_material():
    r = D.decide_storage(restart='recount')
    assert sorted(r['unsafe']) == ['ow_none', 'rn_none']
    assert round(r['worst_case']['ow_none'], 2) == 18.83


def test_lazyfs_break_even_interval_excludes_zero():
    be = {(b['cheaper'], b['protective']): b for b in D.decide_storage(view='lazyfs')['break_even']}
    b = be[('log_g10', 'log_fdatasync1')]
    assert b['ci'][0] > 0 and round(b['price'], 4) == 0.0046


def test_heldout_validation_nine_of_twelve():
    for f in ['e4_results.json', 'e4_heldout.json']:
        V = _j(f)
        inside = sum(V['replay'][k]['lo'] <= np.mean([x['regret'] for x in V['runs'][k]]) <= V['replay'][k]['hi'] for k in V['replay'])
        assert inside == 9 and len(V['replay']) == 12


def test_rank_agreement_table():
    t = _j('tau_boot2.json')
    assert round(t['wb2']['inconsistency']['cents']['tau'], 2) == 1.0
    assert round(t['wb10']['inconsistency']['cents']['tau'], 2) == 0.49
    assert round(t['wb50']['updates_lost']['cents']['tau'], 2) == 0.87
    assert round(t['wb2']['updates_lost']['raw']['tau'], 2) == -0.47


def test_network_decision():
    r = D.decide_network()
    assert r['ranked'][0][0] == 'delay:6'
    assert round(r['tau']['lost']['tau'], 2) == -0.10 and round(r['tau']['staleness']['tau'], 2) == 0.68


def test_cli_decide_runs(capsys):
    assert main(['decide', 'storage', '--kappa', '1']) == 0
    assert 'Rename, no sync' in capsys.readouterr().out
    assert main(['decide', 'storage', '--view', 'lazyfs']) == 0
    assert main(['decide', 'network']) == 0
