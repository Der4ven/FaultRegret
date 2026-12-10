"""Build the Lab results tables (LaTeX) and figure from the Lab's result files.

usage: python3 gen_lab.py RESULTS_DIR OUT_TEX OUT_FIG_PDF
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from faultregret.injectors.designs2 import DESIGNS, NAME  # noqa: E402

RES, OUT_TEX, OUT_FIG = sys.argv[1:4]
FS = ['ext4', 'ext4-noautoalloc', 'ext4-writeback', 'xfs', 'btrfs']
FSN = {'ext4': 'ext4', 'ext4-noautoalloc': 'noauto', 'ext4-writeback': 'data=wb', 'xfs': 'XFS', 'btrfs': 'Btrfs'}
RULES = [('default', 'Common default'), ('textbook', 'Textbook safe'), ('sqlite', 'Just use SQLite'),
         ('dataloss', 'Zero data loss'), ('consistency', 'Crash consistency'), ('faultregret', 'FaultRegret')]
K = [0.01, 0.115, 1.0]
KAP = 0.115
TIE = 0.005


def load(n):
    p = os.path.join(RES, n)
    return json.load(open(p)) if os.path.exists(p) else None


dec, ev, lat, crashes, cmp_ = (load(n) for n in ('decisions.json', 'evaluation.json', 'latency.json', 'crashes.json',
                                                 'e2e_compare.json'))
mat = dec['materiality']
fss = [f for f in FS if ('%g|%s|all' % (KAP, f)) in ev['table']]
ch = dec['choice'][str(KAP)]
designs = sorted({d for c in dec['choice'].values() for d in c.values()}, key=DESIGNS.index)


def money(v):
    if abs(v) < 0.0005:
        return '0.00'
    if abs(v) < 0.01:
        return '%.3f' % v
    if abs(v) >= 100:
        return '{:,.2f}'.format(v)
    return '%.2f' % v


out = []
stats = {}

# Table: fresh crash outcomes and persist time of the chosen designs
rows = []
for d in designs:
    who = ', '.join(lbl for r, lbl in RULES if ch[r] == d)
    cells = []
    for f in fss:
        rr = [r for r in crashes if r['platform'] == f and r['design'] == d]
        n = len(rr)
        e = sum(r['status'] != 'ok' for r in rr)
        if n == 0:
            cells.append('--')
        elif e:
            cells.append(r'\textbf{%d/%d\,E}' % (e, n))
        else:
            cells.append('%.1f' % np.mean([max(0, r['acked'] - r['recovered']) for r in rr]))
        stats.setdefault('crash', {})['%s|%s' % (f, d)] = (n, e)
    o = [lat['%s|%s' % (f, d)]['per_season_s'] for f in fss if '%s|%s' % (f, d) in lat]
    pmin, pmax = min(o), max(o)
    rows.append('%s & %s & %s & %s \\\\' % (NAME[d], who, ' & '.join(cells),
                                           ('%.2f' % pmin) if '%.2f' % pmin == '%.2f' % pmax else '%.2f--%.2f' % (pmin, pmax)))
n_cr = len(crashes)
out.append(r"""\begin{table*}[t]
\caption{Experiment 1: the designs the six rules choose (at every price tested), the outcome of the fresh power losses on the Lab's machine and the persist time measured there. Outcome: \textbf{E} crashes leaving no usable record, otherwise mean acknowledged updates lost (%d fresh crashes in all, one update per second). Persist time: seconds per item-season, range over the platforms.}
\label{tab:labcrash}
\small
\begin{tabular}{@{}ll%sr@{}}
\toprule
Design & Chosen by & %s & Persist s \\
\midrule
%s
\bottomrule
\end{tabular}
\end{table*}
""" % (n_cr, 'r' * len(fss), ' & '.join(FSN[f] for f in fss), '\n'.join(rows)))

# Table: cost per rule by platform at KAP, plus maximum improvement and savings by kappa and demand
body = []
wins = ties = losses = 0
for rule, label in RULES:
    js = []
    for f in fss:
        c = ev['table']['%g|%s|all' % (KAP, f)].get(rule)
        js.append(money(c['J']) if c else '--')
    imp = []
    for k in K:
        best = None
        for f in fss:
            c = ev['table'].get('%g|%s|all' % (k, f), {})
            if rule == 'faultregret' or rule not in c:
                continue
            diff = c[rule]['J'] - c['faultregret']['J']
            if diff > TIE:
                wins += 1
                if best is None or c[rule]['improvement'] > best:
                    best = c[rule]['improvement']
            elif diff < -TIE:
                losses += 1
            else:
                ties += 1
        imp.append('' if rule == 'faultregret' else ('%.1f' % best if best is not None else '='))
    save = {}
    for k in (KAP, 1.0):
        top = 0.0
        for f in fss:
            c = ev['table'].get('%g|%s|all' % (k, f), {})
            if rule in c and 'faultregret' in c:
                top = max(top, c[rule]['J'] - c['faultregret']['J'])
        save[k] = top
    stats.setdefault('save', {})[rule] = save
    sv = lambda v: '' if rule == 'faultregret' else ('=' if v <= TIE else (r'\textbf{%s}' % money(v) if v > mat else money(v)))
    dem = []
    for g in ('stable', 'volatile'):
        best = None
        for f in fss:
            c = ev['table'].get('%g|%s|%s' % (KAP, f, g), {})
            if rule != 'faultregret' and rule in c and c[rule]['J'] - c['faultregret']['J'] > TIE:
                best = max(best or -1e9, c[rule]['improvement'])
        dem.append('' if rule == 'faultregret' else ('%.1f' % best if best is not None else '='))
    body.append('%s & %s & %s & %s & %s & %s \\\\' % (label, ' & '.join(js), ' & '.join(imp), sv(save[KAP]), sv(save[1.0]),
                                                    ' & '.join(dem)))
stats['wins'], stats['ties'], stats['losses'] = wins, ties, losses
out.append(r"""\begin{table*}[t]
\caption{Experiment 1: cost per item-season of each rule's choice on the held-out seasons with the fresh crashes, $J=\Dr+\kappa\,O$ in dollars at $\kappa=\$0.115$ per second, by platform; FaultRegret's maximum percent cost improvement over each rule across the platforms at three prices of persist time; its largest saving in dollars per item-season (bold: above the \$%.2f materiality threshold); and its maximum improvement for the most stable and most volatile thirds of the seasons. ``='': a tie, within half a cent.}
\label{tab:labcost}
\small
\setlength{\tabcolsep}{3.5pt}
\begin{tabular}{@{}l%srrrrrrr@{}}
\toprule
& \multicolumn{%d}{c}{Cost $J$, \$ per item-season ($\kappa=0.115$)} & \multicolumn{3}{c}{Max.\ improvement, \%%} & \multicolumn{2}{c}{Saving, \$} & \multicolumn{2}{c}{By demand, \%%} \\
\cmidrule(lr){2-%d}\cmidrule(lr){%d-%d}\cmidrule(lr){%d-%d}\cmidrule(l){%d-%d}
Rule & %s & 0.01 & 0.115 & 1 & 0.115 & 1 & stable & volatile \\
\midrule
%s
\bottomrule
\end{tabular}
\end{table*}
""" % (mat, 'r' * len(fss), len(fss), len(fss) + 1, len(fss) + 2, len(fss) + 4, len(fss) + 5, len(fss) + 6,
       len(fss) + 7, len(fss) + 8, ' & '.join(FSN[f] for f in fss), '\n'.join(body)))

# Table: end to end
if cmp_:
    er = []
    for key, v in sorted(cmp_.items(), key=lambda kv: (FS.index(kv[0].split('|')[0]), DESIGNS.index(kv[0].split('|')[1]))):
        f, d = key.split('|')
        er.append('%s & %s & %s & %s [%s, %s] & %d & %s \\\\' % (FSN[f], NAME[d], money(v['e2e']), money(v['priced']),
                                                              money(v['lo']), money(v['hi']), v['crashes'],
                                                              'yes' if v['agree'] else r'\textbf{no}'))
    ok = sum(v['agree'] for v in cmp_.values())
    stats['e2e'] = (ok, len(cmp_))
    out.append(r"""\begin{table}[t]
\caption{Experiment 2: mean regret per item-season of the real application run end to end through %d held-out seasons, against the pricing of the same seasons with the same fresh crash outcomes (mean and 95\%% range over 200 crash seeds). Crashes: crash days over the seasons. Agreement in %d of %d cells.}
\label{tab:labe2e}
\scriptsize
\setlength{\tabcolsep}{2.5pt}
\begin{tabular}{@{}llrrrl@{}}
\toprule
FS & Design & E2E \$ & Priced \$ [95\%%] & Crashes & Agree \\
\midrule
%s
\bottomrule
\end{tabular}
\end{table}
""" % (len(load('e2e.json')['episodes']), ok, len(cmp_), '\n'.join(er)))

open(OUT_TEX, 'w').write('\n'.join(out))
json.dump(stats, open(OUT_TEX + '.stats.json', 'w'), indent=1)

# Figure: cost per rule by platform, log scale
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

plt.rcParams.update({'font.family': 'serif', 'font.size': 8})
fig, ax = plt.subplots(figsize=(7.0, 2.3))
cols = ['#8C959F', '#59636E', '#1B2A41', '#2A78D6', '#7FB0E8', '#B04A22']
w = 0.13
x = np.arange(len(fss)) * 1.0
ax.set_xlim(-0.55, len(fss) - 0.45)
for i, (rule, label) in enumerate(RULES):
    v = [max(ev['table']['%g|%s|all' % (KAP, f)][rule]['J'], 1e-4) if rule in ev['table']['%g|%s|all' % (KAP, f)] else np.nan
         for f in fss]
    ax.bar(x + (i - 2.5) * w, v, w * 0.92, color=cols[i], label=label, zorder=3)
ax.set_yscale('log')
ax.set_ylim(1e-4, 1e3)
ax.axhline(mat, color='#3D444D', ls='--', lw=0.8, zorder=2)
ax.text(-0.5, mat * 1.4, 'materiality \\$%.2f' % mat, color='#3D444D', ha='left', fontsize=7)
ax.set_xticks(x)
ax.set_xticklabels([{'ext4': 'ext4', 'ext4-noautoalloc': 'ext4\nnoauto_da_alloc', 'ext4-writeback': 'ext4\ndata=writeback',
                     'xfs': 'XFS', 'btrfs': 'Btrfs'}[f] for f in fss])
ax.set_ylabel('cost J, \\$ per item-season')
ax.grid(axis='y', color='#D1D9E0', lw=0.5, zorder=0)
for s in ('top', 'right'):
    ax.spines[s].set_visible(False)
ax.legend(ncol=6, fontsize=7, handlelength=1.2, columnspacing=1.0, frameon=False, loc='upper center', bbox_to_anchor=(0.5, 1.18))
fig.tight_layout()
fig.savefig(OUT_FIG, bbox_inches='tight')
print('ok', stats)
