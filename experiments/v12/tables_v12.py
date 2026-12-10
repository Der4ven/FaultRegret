"""LaTeX tables for paper v12."""
import json
import os
import sys

sys.path.insert(0, os.environ.get('FR_CORE', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'fr-core')))  # framework-core branch checkout
from faultregret.mechanisms.storage import DESIGNS, NAME

HERE = os.path.dirname(os.path.abspath(__file__))
O = json.load(open(HERE + '/v12_outcomes.json'))['outcomes']
L = json.load(open(HERE + '/v12_lazyfs_config.json'))
R = json.load(open(HERE + '/v12_real_config.json'))
B = {(b['platform'], b['design']): b for b in json.load(open(HERE + '/bench_latency.json'))}
REAL = ['ext4', 'ext4-noautoalloc', 'ext4-writeback', 'xfs', 'btrfs']


def oc(s, real):
    if s['empty'] > 0:
        return r'\textbf{%d\%%\,E}' % round(100 * s['empty'])
    if s['back'] > 0 and not real:
        return r'\textbf{%d\%%\,I}' % round(100 * s['back'])
    v = s['lost_mean'] if s['lost_mean'] == s['lost_mean'] else 0.0
    return '%.1f' % v


def rg(x, mat):
    s = '%.2f' % x if abs(x) < 10 else '%.0f' % x
    if s == '-0.00':
        s = '0.00'
    return r'\textbf{%s}' % s if mat else s


rows = []
for i, d in enumerate(DESIGNS, 1):
    b = B[('ext4', d)]
    cells = [str(i), NAME[d].replace('_', r'\_').replace('O_DSYNC', r'O\_DSYNC'), '%.0f' % b['p50_us'], '%.0f' % b['p999_us']]
    cells += [oc(O['LazyFS posix'][d], False), oc(O['LazyFS wb10'][d], False)]
    cells += [oc(O[p][d], True) for p in REAL]
    for m in ['posix', 'wb10']:
        c = L['cells']['%s|%s' % (m, d)]
        cells.append(rg(c['dR'], c['material']))
    w = max(REAL, key=lambda p: R['cells']['%s|%s' % (p, d)]['dR'])
    c = R['cells']['%s|%s' % (w, d)]
    cells.append(rg(c['dR'], c['material']))
    rows.append(' & '.join(cells) + r' \\')
head = r'''\begin{table*}[t]
\caption{Persistence designs: overhead on ext4 (loop device on the study's virtual machine), crash outcomes and regret per item-season (exponential smoothing; fault-free season \$14.06). Outcome: \textbf{E} share of crashes leaving no usable state, \textbf{I} share rolling back to the installation state (LazyFS only), otherwise mean updates lost including the one in flight (LazyFS: 160 crashes per cell; real platforms: 12 per cell at one update per second). Regret in bold is material ($>$5\% of a fault-free season); real: worst case over the five platforms.}
\label{tab:main}
\scriptsize
\setlength{\tabcolsep}{3.2pt}
\begin{tabular}{@{}rlrrrrrrrrrrrr@{}}
\toprule
& & \multicolumn{2}{c}{Latency, $\mu$s} & \multicolumn{2}{c}{LazyFS} & \multicolumn{5}{c}{Real platforms} & \multicolumn{3}{c}{Regret \$ per item-season} \\
\cmidrule(lr){3-4}\cmidrule(lr){5-6}\cmidrule(lr){7-11}\cmidrule(l){12-14}
\# & Design & p50 & p99.9 & POSIX & wb 10 & ext4 & noauto & data=wb & XFS & Btrfs & POSIX & wb 10 & real \\
\midrule
'''
tail = r'''\bottomrule
\end{tabular}
\end{table*}
'''
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'maintable.tex'), 'w').write(head + '\n'.join(rows) + '\n' + tail)
print(head + '\n'.join(rows) + '\n' + tail)
