"""The evaluation (fr): rules choose from the paper's evidence; FaultRegret is never costlier than a rule on the
same evidence; the report fits an 80-column terminal."""
import json
import os

import pytest

from faultregret import evaluation as E


@pytest.fixture(scope='module')
def out(tmp_path_factory):
    d = tmp_path_factory.mktemp('eval')
    E.OUT = str(d)
    return d


def test_rules_choose_from_the_papers_evidence(out):
    dec = E.decisions(lambda m: None)
    c = dec['choice'][str(E.KAPPA)]
    assert c['default'] == 'rn_none' and c['textbook'] == 'rn_full' and c['sqlite'] == 'sq_del_full'
    assert c['dataloss'] == 'log_fdatasync1'            # the paper's durability view
    assert c['consistency'] == 'log_none'               # the paper's consistency view
    assert dec['worst_dev'][c['faultregret']] <= dec['materiality']


def test_faultregret_never_costs_more_on_the_same_evidence(out):
    # evaluate on the paper's own crashes as if they were fresh, with the paper's overheads as persist times
    rows = E.paper_rows()
    need = E.designs_needed(E.decisions(lambda m: None))
    json.dump([r for r in rows if r['design'] in need and r['platform'] in ('xfs', 'btrfs')], open(os.path.join(out, 'crashes.json'), 'w'))
    O = E.world()['O_paper']
    json.dump({'%s|%s' % (f, d): dict(p50_s=0, per_season_s=O[d]) for f in ('xfs', 'btrfs') for d in need},
              open(os.path.join(out, 'latency.json'), 'w'))
    ev = E.evaluate(lambda m: None)
    for key, cost in ev['table'].items():
        if 'faultregret' in cost:
            for rule, c in cost.items():
                assert cost['faultregret']['J'] <= c['J'] + 0.05, (key, rule)
    lines = E.report_lines()
    assert any('TABLE 3' in l for l in lines)
    assert max(len(l) for l in lines) <= 80


def test_report_without_results(tmp_path):
    E.OUT = str(tmp_path)
    try:
        lines = E.report_lines()
    finally:
        pass
    assert lines[-1].startswith('No results yet')


def test_decide_live_reaches_the_evaluations_decision():
    """`fr decide` recomputes FaultRegret from the raw crash evidence; it must reach the stored decision."""
    import tempfile, os
    from faultregret import evaluation as E
    with tempfile.TemporaryDirectory() as t:
        old = E.OUT
        E.OUT = t
        try:
            dec = E.decisions(lambda m: None)
            lines = []
            got = E.decide_live(out=lambda m='': lines.append(m))
        finally:
            E.OUT = old
    assert got['choice'] == dec['choice'][str(E.KAPPA)]['faultregret']
    for d, v in dec['worst_dev'].items():
        assert abs(got['worst'][d] - v) < 1e-9
    assert all(len(l) <= 80 for l in lines)
    assert lines[-1].startswith('  d*  ')
