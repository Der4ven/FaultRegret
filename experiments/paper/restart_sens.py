"""Sensitivity of Study 1 to the restart rule: 'config' (primary) versus 'recount' (physical count on restart)."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('FAULTREGRET_ROOT', os.path.abspath(os.path.join(HERE, '..', '..')))
import json, sys
import numpy as np
sys.path.insert(0, ROOT)
from faultregret.domains import retail_real as R
from faultregret.injectors.designs2 import DESIGNS
rows = json.load(open(ROOT + '/data/crash_v2.json'))
W = R.load(ROOT + '/data/m5_episodes_v2.npz')
out = {}
for rs in ['config', 'recount']:
    c0 = R.simulate(W, model='ses', restart=rs)
    out[rs] = {'_clean': float(c0.mean())}
    for m in ['posix', 'wb2', 'wb10', 'wb50']:
        for d in DESIGNS:
            F = R.Faults([r for r in rows if r['model'] == m and r['design'] == d])
            out[rs]['%s|%s' % (m, d)] = float((R.simulate(W, F, model='ses', restart=rs) - c0).mean())
json.dump(out, open(HERE + '/restart_sens.json', 'w'), indent=1)
for k in ['posix|ow_none', 'posix|rn_none', 'wb2|rn_none', 'wb10|rn_none', 'posix|log_g100', 'wb2|ow_none']:
    print(k, round(out['config'][k], 2), round(out['recount'][k], 2))
print('max non-unusable recount', max(v for k, v in out['recount'].items() if not k.startswith('_') and out['config'][k] < 1))
