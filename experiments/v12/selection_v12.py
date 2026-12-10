"""Selection on saved regret arrays: frontier, break-even prices with BCa intervals, verdicts, single-platform view.
Overhead = median persist latency on ext4 (loop device, this machine) x the item's updates per season."""
import json
import os
import pickle
import sys

import numpy as np

sys.path.insert(0, os.environ.get('FR_CORE', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'fr-core')))  # framework-core branch checkout
from faultregret.result import Result
from faultregret.mechanisms.storage import DESIGNS, NAME

HERE = os.path.dirname(os.path.abspath(__file__))
LAT = {(b['platform'], b['design']): b for b in json.load(open(HERE + '/bench_latency.json'))}
UPS = None
out = {}
for fam in ['lazyfs', 'real']:
    P = pickle.load(open(HERE + '/v12_%s_config.pkl' % fam, 'rb'))
    ups = json.load(open(HERE + '/v12_%s_config.json' % fam))['updates_per_item_season']
    over = {d: LAT[('ext4', d)]['p50_us'] * ups / 1e6 for d in DESIGNS}
    models = sorted({c[0] for c in P['regret']}, key=lambda m: [c[0] for c in P['regret']].index(m))
    r = Result(name=fam, mechanisms=list(DESIGNS), models=models, twin=P['twin'], regret=P['regret'], inner=[],
               overhead=over, overhead_unit='s of persist time per item-season', materiality=P['materiality'],
               boot=2000, seed=2026, labels=dict(NAME))
    r._reps = P['reps']                                    # the two-level replicates of the original run
    o = dict(overhead=over, frontier=r.frontier(), break_even=[dict(b, ci=list(b['ci'])) for b in r.break_even()],
             verdict=r.verdict(), verdict_k=dict())
    safe = [d for d in DESIGNS if r.worst(d)[0] <= r.materiality]
    o['safe'] = safe
    o['unsafe'] = {d: dict(worst=r.worst(d)[0], model=r.worst(d)[1]) for d in DESIGNS if d not in safe}
    span = max(over[d] for d in safe) - min(over[d] for d in safe)
    o['safe_span_s'] = span
    o['trivial_below_kappa'] = r.materiality / span if span > 0 else float('inf')
    for k in [0.01, 0.1, 1.0]:
        o['verdict_k'][str(k)] = dict(choice=r.choose(k), text=r.verdict(kappa=k))
    # single-platform view: what each platform alone would say, and what that choice costs elsewhere
    if fam == 'real':
        o['single'] = {}
        for m in models:
            safe_m = [d for d in DESIGNS if r.mean(m, d) <= r.materiality]
            cheap = min(safe_m, key=lambda d: over[d])
            o['single'][m] = dict(safe=safe_m, cheapest_safe=cheap, worst_elsewhere=r.worst(cheap)[0],
                                  where=r.worst(cheap)[1], unsafe_here=[d for d in DESIGNS if d not in safe_m])
    out[fam] = o
    print('==', fam)
    print(' frontier', [(f['mechanism'], round(f['regret'], 4), round(f['overhead'], 3)) for f in o['frontier']])
    print(' break-even', [(b['cheaper'], b['protective'], round(b['price'], 4), [round(x, 4) for x in b['ci']]) for b in o['break_even']])
    print(' safe', len(safe), 'unsafe', {d: (round(v['worst'], 2), v['model']) for d, v in o['unsafe'].items()})
    print(' span of safe overhead %.3f s; trivial if kappa < %.3f $/s' % (span, o['trivial_below_kappa']))
    print(' verdict', o['verdict'])
    if 'single' in o:
        for m, v in o['single'].items():
            print(' single', m, 'cheapest safe', v['cheapest_safe'], 'worst elsewhere %.2f on %s' % (v['worst_elsewhere'], v['where']), 'unsafe here', v['unsafe_here'])
json.dump(out, open(HERE + '/v12_selection.json', 'w'), indent=1, default=float)
