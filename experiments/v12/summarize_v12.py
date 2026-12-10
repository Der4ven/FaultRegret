"""Crash-outcome summaries for v12: per design, LazyFS semantics and real platforms; rate dependence on ext4."""
import collections
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.environ.get('FR_CORE', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'fr-core')))  # framework-core branch checkout
from faultregret.mechanisms.storage import DESIGNS, NAME

HERE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.abspath(os.path.join(HERE, '..', '..'))
lz = json.load(open(LAB + '/data/crash_v2.json'))
e4 = json.load(open(HERE + '/ext4_results.json'))
pf = json.load(open(HERE + '/platform_results.json'))


def summ(rows, real):
    n = len(rows)
    if n == 0:
        return dict(n=0, empty=0, back=0, lost_mean=float("nan"), lost_max=None, lost_acked_mean=None, any_acked_lost=None)
    empty = sum(r['status'] != 'ok' for r in rows) / n
    back = sum(r['status'] == 'ok' and r['recovered'] == 0 for r in rows) / n
    ok = [r for r in rows if r['status'] == 'ok' and r['recovered'] > 0]
    lost = [(r['stop_event'] - r['recovered']) / (r['rate'] if real else 1.0) for r in ok]
    lost_acked = [max(0, r['acked'] - r['recovered']) for r in ok]
    return dict(n=n, empty=empty, back=back, lost_mean=float(np.mean(lost)) if lost else None,
                lost_max=float(np.max(lost)) if lost else None, lost_acked_mean=float(np.mean(lost_acked)) if lost_acked else None,
                any_acked_lost=float(np.mean([x > 0 for x in lost_acked])) if lost_acked else None)


cols = collections.OrderedDict()
for m in ['posix', 'wb2', 'wb10', 'wb50']:
    cols['LazyFS ' + m] = ([r for r in lz if r['model'] == m], False)
cols['ext4'] = ([r for r in e4 if r['rate'] == 1.0], True)
for p in ['ext4-noautoalloc', 'ext4-writeback', 'xfs', 'btrfs']:
    cols[p] = ([r for r in pf if r['platform'] == p], True)
out = dict(outcomes={}, rates={})
for c, (rows, real) in cols.items():
    out['outcomes'][c] = {d: summ([r for r in rows if r['design'] == d], real) for d in DESIGNS}
for rate in [0.1, 1.0, 10.0, 100.0]:
    out['rates'][str(rate)] = {d: summ([r for r in e4 if r['rate'] == rate and r['design'] == d], True) for d in DESIGNS}
json.dump(out, open(HERE + '/v12_outcomes.json', 'w'), indent=1)


def cell(s):
    if s['empty'] > 0 or s['back'] > 0:
        parts = []
        if s['empty']: parts.append('%d%%E' % round(100 * s['empty']))
        if s['back']: parts.append('%d%%I' % round(100 * s['back']))
        return '+'.join(parts)
    return '%.1f' % s['lost_mean']


print('%-30s' % 'design' + ''.join('%15s' % c[:15] for c in cols))
for d in DESIGNS:
    print('%-30s' % NAME[d] + ''.join('%15s' % cell(out['outcomes'][c][d]) for c in cols))
print('\nrates on ext4 (mean lost seconds incl. in flight / share of crashes losing an acknowledged update)')
for d in DESIGNS:
    print('%-30s' % NAME[d] + ''.join('%15s' % ('%s / %.2f' % (cell(out['rates'][r][d]), out['rates'][r][d]['any_acked_lost'] or 0)) for r in out['rates']))
