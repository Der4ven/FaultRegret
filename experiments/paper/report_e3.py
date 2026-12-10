"""Turn e3_results.json + bench_v2.json into tables, hypothesis verdicts, cost-optimal selection, baselines, figures."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('FAULTREGRET_ROOT', os.path.abspath(os.path.join(HERE, '..', '..')))
import json, sys
import numpy as np
from scipy.stats import kendalltau
sys.path.insert(0, ROOT)
from faultregret.injectors.designs2 import DESIGNS, NAME
from faultregret import select as S

E = json.load(open(HERE + '/e3_results.json'))
bench = {b['design']: b for b in json.load(open(ROOT + '/data/bench_v2.json'))}
UPS = E['updates_per_season']                      # updates of one item's record per season
MODELS = ['posix', 'wb2', 'wb10', 'wb50']
DM = ['ses', 'ma7', 'seasonal']
rep = dict(hyp={}, selection={}, baselines={}, tables={})

def O(d):  # seconds of persist time per item-season
    return bench[d]['median_us'] * UPS / 1e6

def dR(dm, m, d):
    return E['models'][dm]['cells']['%s|%s' % (m, d)]['dR']

# ---------- main table ----------
tab = []
for d in DESIGNS:
    r = dict(design=d, name=NAME[d], median_us=bench[d]['median_us'], p99_us=bench[d]['p99_us'],
             syncs=bench[d]['syncs_per_update'], O=O(d))
    for m in MODELS:
        c = E['cells'][m][d]
        r[m] = dict(unusable=c['unusable'], inconsistency=c['inconsistency'], updates_lost=c['updates_lost'],
                    lost_when_recovered=c['mean_lost_when_recovered'], dR=dR('ses', m, d),
                    ci=E['models']['ses']['cells']['%s|%s' % (m, d)].get('ci'))
    tab.append(r)
rep['tables']['main'] = tab
rep['clean'] = {dm: E['models'][dm]['clean'] for dm in DM}

# ---------- H1, H2 ----------
for m in MODELS:
    t = E['tau'][m]
    rep['hyp'].setdefault('tau', {})[m] = t
H1 = E['tau']['wb2']['updates_lost']; H2 = E['tau']['wb2']['inconsistency']
rep['hyp']['H1'] = dict(test='tau_b(updates lost, regret) >= 0.8 and CI lower > 0.5 under wb2', tau=H1['tau'], ci=H1['ci'],
                        verdict=bool(H1['tau'] >= 0.8 and H1['ci'] and H1['ci'][0] > 0.5))
rep['hyp']['H2'] = dict(test='tau_b(inconsistency, regret) < 0.6 under wb2', tau=H2['tau'], ci=H2['ci'],
                        verdict=bool(np.isnan(H2['tau']) or H2['tau'] < 0.6))
# robustness of tau across decision models (point estimates)
rob = {}
for dm in DM:
    for m in MODELS:
        x = [E['cells'][m][d]['updates_lost'] for d in DESIGNS]; y = [dR(dm, m, d) for d in DESIGNS]
        z = [E['cells'][m][d]['inconsistency'] for d in DESIGNS]
        rob['%s|%s' % (dm, m)] = dict(tau_loss=float(kendalltau(x, y)[0]),
                                     tau_incons=float(kendalltau(z, y)[0]) if len(set(z)) > 1 else float('nan'))
rep['hyp']['tau_by_decision_model'] = rob

# ---------- selection (H3) ----------
def sel(dm, m, regrets=None):
    items = [dict(name=d, dR=(regrets[d] if regrets else dR(dm, m, d)), O=O(d)) for d in DESIGNS]
    return S.select(items)
for m in MODELS:
    rep['selection'][m] = {dm: sel(dm, m) for dm in DM}
bands = {}
for m in ['posix', 'wb2', 'wb10']:
    for name, v in E['sweeps'][m].items():
        regs = {d: v[d] for d in DESIGNS}
        bands['%s|%s' % (m, name)] = sel('ses', m, regs)
rep['selection']['sweeps'] = bands
fr = [tuple(v['frontier']) for v in bands.values()] + [tuple(rep['selection'][m][dm]['frontier']) for m in ['posix', 'wb2', 'wb10'] for dm in DM]
rep['hyp']['H3'] = dict(test='same frontier (cost-optimal set) across cost bands, sweeps and decision models',
                        distinct_frontiers=sorted(set(fr)), verdict=len(set(fr)) == 1)

# ---------- baselines: which design would each view choose? ----------
def performability(m, d, lam=1 / 30, T=120):
    c = E['cells'][m][d]
    frac_lost = min(1.0, lam * T * c['updates_lost'] / UPS)
    return (1e6 / bench[d]['median_us']) * (1 - frac_lost)
for m in MODELS:
    perf = {d: performability(m, d) for d in DESIGNS}
    loss = {d: E['cells'][m][d]['updates_lost'] for d in DESIGNS}
    inc = {d: E['cells'][m][d]['inconsistency'] for d in DESIGNS}
    zero_loss = [d for d in DESIGNS if loss[d] == 0]
    consistent = [d for d in DESIGNS if inc[d] == 0]
    rep['baselines'][m] = dict(
        performability_choice=max(perf, key=perf.get),
        min_loss_then_fastest=min(zero_loss, key=lambda d: bench[d]['median_us']) if zero_loss else min(loss, key=loss.get),
        consistent_then_fastest=min(consistent, key=lambda d: bench[d]['median_us']) if consistent else None,
        faultregret_frontier=rep['selection'][m]['ses']['frontier'],
        faultregret_break_even=rep['selection'][m]['ses']['break_even'],
        consistent_but_costly=[d for d in DESIGNS if inc[d] == 0 and dR('ses', m, d) > 0.05 * E['models']['ses']['clean']],
        regret_of_choice={k: dR('ses', m, v) for k, v in [('performability', max(perf, key=perf.get)),
                                                           ('consistent_then_fastest', min(consistent, key=lambda d: bench[d]['median_us']) if consistent else DESIGNS[0])]})
json.dump(rep, open(HERE + '/e3_report.json', 'w'), indent=1)

print('clean $', {k: round(v, 2) for k, v in rep['clean'].items()})
print('%-16s %7s %5s | %s' % ('design', 'med us', 'syncs', ' | '.join('%-24s' % m for m in MODELS)))
for r in tab:
    print('%-16s %7.1f %5.2f | %s' % (r['design'], r['median_us'], r['syncs'],
          ' | '.join('U%.2f L%6.1f dR %6.2f' % (r[m]['unusable'], r[m]['updates_lost'], r[m]['dR']) for m in MODELS)))
for k in ['H1', 'H2', 'H3']:
    print(k, {kk: v for kk, v in rep['hyp'][k].items() if kk != 'test'})
for m in MODELS:
    print(m, 'tau', {k: (round(v['tau'], 2), v['ci'] and [round(x, 2) for x in v['ci']], round(v['p_perm'], 4)) for k, v in E['tau'][m].items()})
    b = rep['baselines'][m]
    print('   baselines:', b['performability_choice'], b['min_loss_then_fastest'], b['consistent_then_fastest'], '| FR frontier', b['faultregret_frontier'],
          [round(x['price'], 1) for x in b['faultregret_break_even']], '| consistent-but-costly', b['consistent_but_costly'])

# ======================= additions: materiality, robust choice, raw vs rounded tau =======================
clean = E['models']['ses']['clean']
MAT = 0.05 * clean                                   # material regret: > 5% of a fault-free season
mat = {}
for m in MODELS:
    costly = {d for d in DESIGNS if dR('ses', m, d) > MAT}
    loss = {d: E['cells'][m][d]['updates_lost'] for d in DESIGNS}
    inc = {d: E['cells'][m][d]['inconsistency'] for d in DESIGNS}
    unus = {d: E['cells'][m][d]['unusable'] for d in DESIGNS}
    flag_inc = {d for d in DESIGNS if inc[d] > 0}                 # crash-consistency view: fails to recover a valid state
    flag_loss = {d for d in DESIGNS if loss[d] > 0.5}             # durability view: loses acknowledged updates
    def pr(flag):
        tp = len(flag & costly)
        return dict(flagged=sorted(flag), precision=tp / len(flag) if flag else None, recall=tp / len(costly) if costly else None)
    mat[m] = dict(costly=sorted(costly), consistency=pr(flag_inc), data_loss=pr(flag_loss),
                  tau_raw=dict(loss=float(kendalltau([loss[d] for d in DESIGNS], [dR('ses', m, d) for d in DESIGNS])[0]),
                               incons=float(kendalltau([inc[d] for d in DESIGNS], [dR('ses', m, d) for d in DESIGNS])[0]) if len(set(inc.values())) > 1 else None))
rep['materiality'] = dict(threshold=MAT, by_model=mat)

# cost-optimal choice per model at cent resolution, and the robust (minimax across models) choice
def sel_c(m, dm='ses'):
    items = [dict(name=d, dR=round(max(dR(dm, m, d), 0.0), 2), O=O(d)) for d in DESIGNS]
    return S.select(items)
rep['selection_cents'] = {m: {dm: sel_c(m, dm) for dm in DM} for m in MODELS}
worst = {d: max(round(max(dR('ses', m, d), 0), 2) for m in MODELS) for d in DESIGNS}
robust = S.select([dict(name=d, dR=worst[d], O=O(d)) for d in DESIGNS])
rep['robust'] = dict(worst_case_regret=worst, selection=robust)
# what each view would choose at a typical price of overhead (a range of kappa, $ per second of persist time)
choices = {}
for kappa in [0.01, 0.1, 1.0, 10.0, 100.0]:
    fr = min(DESIGNS, key=lambda d: (worst[d] + kappa * O(d), O(d)))
    choices[str(kappa)] = fr
rep['robust']['choice_by_kappa'] = choices
rep['classical_choice'] = dict(
    durability='cheapest design that loses no acknowledged update in any model: ' +
               min([d for d in DESIGNS if all(E['cells'][m][d]['updates_lost'] < 0.5 for m in MODELS)], key=lambda d: O(d)),
    consistency='cheapest design that always recovers a valid state in every model: ' +
               min([d for d in DESIGNS if all(E['cells'][m][d]['inconsistency'] == 0 for m in MODELS)], key=lambda d: O(d)))
json.dump(rep, open(HERE + '/e3_report.json', 'w'), indent=1)
print('\nmaterial threshold $%.2f' % MAT)
for m in MODELS:
    x = mat[m]; print(m, 'costly', x['costly'], '| consistency P/R', x['consistency']['precision'], x['consistency']['recall'],
                      '| data loss P/R', round(x['data_loss']['precision'] or 0, 2), x['data_loss']['recall'], '| tau raw', x['tau_raw'])
print('robust frontier', robust['frontier'], [round(b['price'], 3) for b in robust['break_even']])
print('robust choice by kappa', choices); print(rep['classical_choice'])
print('worst-case regret', {d: v for d, v in worst.items()})
