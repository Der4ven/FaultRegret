"""The fixed core: paired runs, regret and companion measures, for any domain and injector plug-in."""
import importlib
import json
import time

import numpy as np

from . import measures as M
from . import select as S
from .adapter import resolve

DOMAINS = {'retail': 'faultregret.domains.retail', 'retail_m5': 'faultregret.domains.retail_m5'}
INJECTORS = {'replay': 'faultregret.injectors.replay'}


def _plugin(table, name, kind):
    mod = table.get(name, name)        # a registered name or a dotted module path
    try:
        return importlib.import_module(mod)
    except ImportError as e:
        raise ImportError('%s plug-in %r not found: %s' % (kind, name, e))


def load_overhead(a, domain):
    o = a['overhead']
    bench = {b['design']: b for b in json.load(open(resolve(a, o['data'])))}
    ev = o.get('events_per_season') or domain.events_per_season()
    per = {}
    for d in a['designs']:
        b = bench[d['id']]
        per[d['id']] = dict(median_us=b['median_us'], p99_us=b.get('p99_us'), syncs_per_update=b.get('syncs_per_event'),
                            O=b['median_us'] * ev / 1e6)
    return per, ev, o.get('unit', 'seconds of synchronous I/O per season')


def run(a, log=print, sweeps=True, phases=True):
    t0 = time.time()
    dmod = _plugin(DOMAINS, a['domain']['plugin'], 'domain')
    imod = _plugin(INJECTORS, a['injector']['plugin'], 'injector')
    dom = dmod.Domain(**{k: (resolve(a, v) if k == 'data' else v) for k, v in a['domain'].items() if k != 'plugin'})
    inj = imod.Injector(**{k: (resolve(a, v) if k == 'data' else v) for k, v in a['injector'].items() if k != 'plugin'})
    models = a['contract']['data_path'].get('models') or inj.models()
    over, ev, unit = load_overhead(a, dom)

    clean = dom.simulate()
    clean_cs = {cs: dom.simulate(cs=cs) for cs in a.get('sweeps', {}).get('stockout', [])} if sweeps else {}
    R = dict(adapter=a.get('name'), contract=a['contract'], branches=a['branches'], models=models,
             clean_cost=float(clean.mean()), episodes=int(len(clean)), events_per_season=ev, overhead_unit=unit,
             phases=dom.phases, designs={}, measures={}, selection={})
    for model in models:
        R['designs'][model] = {}
        for d in a['designs']:
            did = d['id']
            out = inj.outcomes(did, model)
            r = M.regret(dom.simulate(out), clean)
            row = dict(name=d.get('name', did), mitigation=d.get('mitigation'), dR=float(r.mean()), ci=M.boot_ci(r),
                       cvar=M.cvar(r), p95=float(np.percentile(r, 95)), classical=out.summary(), overhead=over[did])
            if phases:
                pp = [float((dom.simulate(out, onset=p) - clean).mean() / dom.exposure(p)) for p in range(len(dom.phases))]
                row['per_phase'] = pp
                row['psi'] = M.psi_weighted(pp, dom.phase_lengths) if any(pp) else 0.0
            if sweeps:
                sw = {}
                for lam in a.get('sweeps', {}).get('fault_rate', []):
                    sw['fault_rate=%g' % lam] = float((dom.simulate(out, lam=lam) - clean).mean())
                for cs, c0 in clean_cs.items():
                    sw['stockout=%g' % cs] = float((dom.simulate(out, cs=cs) - c0).mean())
                row['sweep'] = sw
            R['designs'][model][did] = row
            log('  %-9s %-28s dR %8.0f   [%s]' % (model, row['name'], row['dR'], ', '.join('%.0f' % x for x in row['ci'])))
        ds = R['designs'][model]
        ids = [d['id'] for d in a['designs']]
        rg = [ds[i]['dR'] for i in ids]
        R['measures'][model] = dict(
            tau_updates_lost=M.rank_agreement([ds[i]['classical']['updates_lost'] for i in ids], rg),
            tau_consistency=M.rank_agreement([ds[i]['classical']['inconsistency'] for i in ids], rg),
            consistent_but_costly=[i for i in ids if ds[i]['classical']['inconsistency'] == 0 and ds[i]['dR'] > 0])
        items = [dict(name=i, dR=ds[i]['dR'], O=ds[i]['overhead']['O']) for i in ids]
        R['selection'][model] = S.select(items, kappa=a.get('selection', {}).get('kappa'), budget=a.get('selection', {}).get('budget'))
    # stability of the ranking across models and sweeps (P7)
    R['measures']['ranking_stability'] = _stability(R, [d['id'] for d in a['designs']])
    R['runtime_s'] = round(time.time() - t0, 1)
    return R


def _stability(R, ids):
    out = {}
    for model, ds in R['designs'].items():
        base = [ds[i]['dR'] for i in ids]
        keys = list(next(iter(ds.values())).get('sweep', {}).keys())
        out[model] = {k: M.rank_agreement(base, [ds[i]['sweep'][k] for i in ids]) for k in keys}
    return out
