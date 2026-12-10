"""Dialogue component of FaultRegret: the answer a builder acts on.

decide_storage  Study 1 (storage stack, paper v12): which persistence designs are unsafe and where, whether the choice
                among the safe ones is trivial, the frontier with break-even prices, the choice at a price of overhead,
                and what the classical views would choose. Views: the five real Linux file systems (block-level power
                loss, default) or LazyFS's modelled semantics.
decide_network  Exploratory pilot on transport faults (not in the paper: its fault model is not calibrated against TCP).
"""
import json
import os

from . import select as S
from .injectors.designs2 import DESIGNS, NAME

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = ['posix', 'wb2', 'wb10', 'wb50']
MLAB = {'posix': 'LazyFS, POSIX bound', 'wb2': 'LazyFS, writeback every 2', 'wb10': 'LazyFS, writeback every 10',
        'wb50': 'LazyFS, writeback every 50', 'ext4': 'ext4 (defaults)', 'ext4-noautoalloc': 'ext4, noauto_da_alloc',
        'ext4-writeback': 'ext4, data=writeback', 'xfs': 'XFS', 'btrfs': 'Btrfs'}
VIEWS = {'real': 'five real Linux file systems (block-level power loss, 12 per design and file system)',
         'lazyfs': 'LazyFS modelled semantics (160 power losses per design and semantics)'}


def _load(p):
    return json.load(open(p if os.path.isabs(p) else os.path.join(HERE, p)))


def decide_storage(view='real', kappa=None, restart='config', file='data/study1_v12.json', decision='ses'):
    if decision != 'ses':
        raise ValueError('paper v12 stores the primary (SES) advisor; other decision models are in data/study1_regret.json')
    D = _load(file)
    V = D[view]
    models = V['models']
    if restart == 'recount':
        dR = {k: v for k, v in V['recount'].items()}
    else:
        dR = {k: c['dR'] for k, c in V['cells'].items()}
    thr = D['materiality']
    O = V['selection']['overhead']                       # s of persist time per item-season (ext4, loop device)
    worst = {d: max(dR['%s|%s' % (m, d)] for m in models) for d in DESIGNS}
    where = {d: max(models, key=lambda m: dR['%s|%s' % (m, d)]) for d in DESIGNS}
    safe = [d for d in DESIGNS if worst[d] <= thr]
    unsafe = {d: dict(worst=worst[d], where=MLAB[where[d]],
                      per_model={MLAB[m]: dR['%s|%s' % (m, d)] for m in models if dR['%s|%s' % (m, d)] > thr})
              for d in DESIGNS if d not in safe}
    cheapest = min(safe, key=lambda d: O[d]) if safe else min(DESIGNS, key=lambda d: worst[d])
    span = (max(O[d] for d in safe) - min(O[d] for d in safe)) if safe else 0.0
    cents = lambda v: round(max(v, 0.0), 2)
    robust = S.select([dict(name=d, dR=cents(worst[d]), O=O[d]) for d in DESIGNS], kappa=kappa)
    stored = V['selection'] if restart == 'config' else None
    cl = {m: V['classical'][m] for m in models} if restart == 'config' else {}
    lost_ok = [d for d in DESIGNS if all(V['cells']['%s|%s' % (m, d)]['lost'] < 0.5 for m in models)]
    valid_ok = [d for d in DESIGNS if all(V['cells']['%s|%s' % (m, d)]['inconsistency'] == 0 for m in models)]
    classical = dict(durability=min(lost_ok, key=O.get) if lost_ok else None,
                     consistency=min(valid_ok, key=O.get) if valid_ok else None)
    choice = min(DESIGNS, key=lambda d: (worst[d] + kappa * O[d], O[d])) if kappa is not None else cheapest
    return dict(view=view, restart=restart, models=models, clean=D['twin'], material_threshold=thr, O=O, worst_case=worst,
                safe=safe, unsafe=unsafe, cheapest_safe=cheapest, safe_span_s=span,
                trivial_below_kappa=(thr / span if span > 0 else float('inf')), kappa=kappa, choice=choice,
                trivial=(kappa is not None and kappa * span < thr), robust=robust,
                break_even=(stored['break_even'] if stored else None), classical=classical, per_model=cl)


def print_storage(res, out=print):
    out('FaultRegret decision support - storage stack (Study 1)')
    out('  view: %s' % VIEWS[res['view']])
    out('  fault-free season $%.2f per item-season; regret above $%.2f is material; restart rule: %s'
        % (res['clean'], res['material_threshold'], res['restart']))
    out('\nUnsafe designs (material regret on at least one %s)' % ('file system' if res['view'] == 'real' else 'semantics'))
    for d, u in sorted(res['unsafe'].items(), key=lambda kv: -kv[1]['worst']):
        out('  %-30s up to $%.2f per item-season · %s' % (NAME[d], u['worst'], ', '.join('%s $%.2f' % (k, v) for k, v in u['per_model'].items())))
    out('\nSafe designs: %d of %d' % (len(res['safe']), len(DESIGNS)))
    out('  cheapest safe design: %s' % NAME[res['cheapest_safe']])
    out('  their overheads differ by %.2f s of persist time per item-season, so the choice among them is trivial'
        % res['safe_span_s'])
    out('  unless one second of persist time per item-season is worth more than $%.3f' % res['trivial_below_kappa'])
    if res['kappa'] is not None:
        out('  at kappa = $%g per second: choose %s%s' % (res['kappa'], NAME[res['choice']],
            ' (the choice among the safe designs is trivial at this price)' if res['trivial'] else ''))
    if res['break_even']:
        out('\nFrontier (worst-case regret vs persist time) and break-even prices, 95% intervals')
        for b in res['break_even']:
            out('  %s -> %s: $%.4f per second [%.4f, %.4f]' % (NAME[b['cheaper']], NAME[b['protective']], b['price'], b['ci'][0], b['ci'][1]))
    if res['per_model']:
        out('\nThe classical measures as filters, per %s' % ('file system' if res['view'] == 'real' else 'semantics'))
        for m, c in res['per_model'].items():
            f = lambda x: '-' if x is None or x != x else '%.2f' % x
            out('  %-26s consistency P %s R %s · data loss P %s R %s (%d false alarms)' % (MLAB[m], f(c['consistency']['precision']),
                f(c['consistency']['recall']), f(c['data_loss']['precision']), f(c['data_loss']['recall']), len(c['data_loss']['false_alarms'])))
    c = res['classical']
    out('\nWhat the classical views would choose')
    out('  durability view (cheapest design that never loses an acknowledged update): %s' % NAME.get(c['durability'], '-'))
    out('  consistency view (cheapest design that always recovers a valid state):     %s' % NAME.get(c['consistency'], '-'))
    out('  FaultRegret: %s, or any safe design (the choice among them is trivial)' % NAME[res['cheapest_safe']])


def decide_network(penalty='10.0', file='data/study2_network.json'):
    N = _load(file)
    p = N['penalty'][penalty]
    ranked = sorted(p['agg'].items(), key=lambda kv: -kv[1]['rel'])
    return dict(penalty=penalty, ranked=ranked, tau=p['tau'], traces=len(N['traces']))


def print_network(res, out=print):
    out('FaultRegret decision support - network stack (exploratory pilot, not in the paper), stock-out penalty %s, %d traces' % (res['penalty'], res['traces']))
    out('  %-12s %10s %10s %11s %8s' % ('fault', 'regret %', 'lost %', 'staleness', 'RMSE'))
    for c, a in res['ranked']:
        out('  %-12s %10.1f %10.1f %11.2f %8.2f' % (c, 100 * a['rel'], 100 * a['lost'], a['staleness'], a['rmse']))
    out('\nAgreement of the classical measures with regret (Kendall tau_b, 95% interval, permutation p)')
    for k, lab in [('lost', 'share of samples lost'), ('staleness', 'mean staleness'), ('rmse', 'estimate RMSE')]:
        t = res['tau'][k]
        out('  %-22s %5.2f  [%5.2f, %5.2f]  p = %.4f' % (lab, t['tau'], t['ci'][0], t['ci'][1], t['p_perm']))
    out('\nReading: late, in-order samples (delay, jitter) cost more than lost ones; protect freshness, not completeness.')
