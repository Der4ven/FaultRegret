"""Figures for paper v9 (validated palette: blue #2a78d6, orange #eb6834, green #1baf7a; neutral greys)."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('FAULTREGRET_ROOT', os.path.abspath(os.path.join(HERE, '..', '..')))
import json, sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
sys.path.insert(0, ROOT)
from faultregret.injectors.designs2 import DESIGNS, NAME

BLUE, ORANGE, GREEN, GREY, INK = '#2a78d6', '#eb6834', '#1baf7a', '#9a9890', '#222222'
plt.rcParams.update({'font.size': 8, 'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': '#888',
                     'axes.labelcolor': INK, 'xtick.color': '#555', 'ytick.color': '#555', 'font.family': 'DejaVu Sans'})
OUT = HERE + '/figures/'
E = json.load(open(HERE + '/e3_report.json'))
tab = E['tables']['main']
MODELS = ['posix', 'wb2', 'wb10', 'wb50']
MLAB = {'posix': 'POSIX bound', 'wb2': 'writeback, 2 updates', 'wb10': 'writeback, 10', 'wb50': 'writeback, 50'}

# ---- Fig A: crash outcomes (stacked share: unusable / rolled back / intact) per design, 4 models ----
rows = json.load(open(ROOT + '/data/crash_v2.json'))
fig, axes = plt.subplots(1, 4, figsize=(7.1, 3.3), sharey=True)
for ax, m in zip(axes, MODELS):
    un, rb, ok = [], [], []
    for d in DESIGNS:
        rr = [r for r in rows if r['design'] == d and r['model'] == m]
        u = np.mean([(r['status'] != 'ok') or r['recovered'] == 0 for r in rr])
        lostany = np.mean([(r['status'] == 'ok' and r['recovered'] > 0 and r['stop_event'] - r['recovered'] > 0) for r in rr])
        un.append(u); rb.append(lostany); ok.append(1 - u - lostany)
    y = np.arange(len(DESIGNS))[::-1]
    ax.barh(y, un, color=ORANGE, height=0.72, label='no usable state / back to install')
    ax.barh(y, rb, left=un, color=BLUE, height=0.72, label='valid but stale (updates lost, incl. one in flight)')
    ax.barh(y, ok, left=np.array(un) + np.array(rb), color='#d9d7d0', height=0.72, label='nothing lost')
    ax.set_title(MLAB[m], fontsize=8, color=INK); ax.set_xlim(0, 1); ax.set_xticks([0, 0.5, 1]); ax.set_xticklabels(['0', '50%', '100%'])
    ax.tick_params(axis='y', length=0)
axes[0].set_yticks(np.arange(len(DESIGNS))[::-1]); axes[0].set_yticklabels([NAME[d] for d in DESIGNS], fontsize=7)
axes[0].legend(loc='upper center', bbox_to_anchor=(2.05, -0.12), ncol=3, frameon=False, fontsize=7)
fig.subplots_adjust(left=0.215, right=0.98, bottom=0.2, top=0.9, wspace=0.12); fig.savefig(OUT + 'crash_outcomes_v2.pdf'); plt.close(fig)

# ---- Fig B: regret vs overhead (writeback 2) + break-even frontier ----
fig, axes = plt.subplots(1, 2, figsize=(7.1, 2.7))
for ax, m in zip(axes, ['wb2', 'posix']):
    for r in tab:
        x = r['median_us']; yv = r[m]['dR']
        c = ORANGE if r[m]['unusable'] > 0.5 else (BLUE if yv > 0.01 else GREEN)
        ax.scatter(x, max(yv, 0.01), s=22, color=c, edgecolor='white', linewidth=0.8, zorder=3)
    fr = E['selection_cents'][m]['ses']['frontier']
    pts = sorted([(next(r['median_us'] for r in tab if r['design'] == d), max(next(r[m]['dR'] for r in tab if r['design'] == d), 0.01)) for d in fr])
    ax.plot([p[0] for p in pts], [p[1] for p in pts], color=INK, lw=1, ls='--', zorder=2, label='cost-optimal frontier')
    ax.set_xscale('log'); ax.set_yscale('log'); ax.set_xlabel('median latency per update (µs, ext4)')
    ax.set_title(MLAB[m], fontsize=8)
    ax.grid(True, which='major', color='#eee', lw=0.6)
axes[0].set_ylabel('regret per item-season ($, log)')
axes[0].scatter([], [], color=ORANGE, s=22, label='no usable state'); axes[0].scatter([], [], color=BLUE, s=22, label='stale state')
axes[0].scatter([], [], color=GREEN, s=22, label='no regret')
axes[0].legend(frameon=False, fontsize=7, loc='lower left')
fig.tight_layout(); fig.savefig(OUT + 'regret_overhead_v2.pdf'); plt.close(fig)

# ---- Fig C: end-to-end validation, development and held-out samples ----
LAB = {'log_fsync1': 'Log + fsync each', 'ow_none': 'Overwrite, no sync', 'rn_none': 'Rename, no sync', 'log_g10': 'Group commit 10', 'log_g100': 'Group commit 100', 'sq_wal_normal': 'SQLite WAL NORMAL'}
SAMPLES = [(HERE + '/e4_results.json', 'development sample (60 seasons)'), (HERE + '/e4_heldout.json', 'held-out sample (60 other seasons)')]
fig, axes = plt.subplots(1, 2, figsize=(7.1, 2.9), sharey=True)
for ax, (fn, title) in zip(axes, SAMPLES):
    V = json.load(open(fn)); keys = list(V['replay'])
    for i, k in enumerate(keys):
        e = np.mean([r['regret'] for r in V['runs'][k]]); rp = V['replay'][k]
        inside = rp['lo'] <= e <= rp['hi']
        ax.plot([rp['lo'], rp['hi']], [i, i], color=GREY, lw=3, solid_capstyle='butt')
        ax.scatter(rp['mean'], i, color=GREY, s=14, zorder=3)
        ax.scatter(e, i, color=BLUE if inside else ORANGE, s=24, marker='D', zorder=4)
    ax.set_xscale('symlog', linthresh=1); ax.set_xlabel('mean regret per item-season ($)'); ax.set_title(title, fontsize=8)
    ax.grid(True, axis='x', color='#eee', lw=0.6)
axes[0].set_yticks(range(len(keys)))
axes[0].set_yticklabels(['%s (%s)' % (LAB[k.split('|')[1]], 'POSIX' if k.startswith('posix') else 'wb 10') for k in keys], fontsize=6.5)
axes[1].scatter([], [], color=BLUE, marker='D', s=22, label='real process, inside range'); axes[1].scatter([], [], color=ORANGE, marker='D', s=22, label='real process, outside range')
axes[1].plot([], [], color=GREY, lw=3, label='replay pricing, 95% range of the mean')
fig.legend(*axes[1].get_legend_handles_labels(), frameon=False, fontsize=6.5, loc='lower center', ncol=3)
fig.subplots_adjust(left=0.2, right=0.98, bottom=0.25, top=0.91, wspace=0.08); fig.savefig(OUT + 'e2e_validation.pdf'); plt.close(fig)

# ---- Fig D: network faults: classical measures vs regret ----
N5 = json.load(open(HERE + '/e5_results.json'))['penalty']['10.0']
fig, axes = plt.subplots(1, 3, figsize=(7.1, 2.3), sharey=True)
kinds = {'outage': ORANGE, 'loss': ORANGE, 'reset': ORANGE, 'delay': BLUE, 'jitter': BLUE}
for ax, (meas, lab) in zip(axes, [('lost', 'share of samples lost'), ('staleness', 'mean staleness (intervals)'), ('rmse', 'estimate RMSE (instances)')]):
    for c, a in N5['agg'].items():
        ax.scatter(a[meas], 100 * a['rel'], color=kinds[c.split(':')[0]], s=20, edgecolor='white', linewidth=0.6)
    t = N5['tau'][meas]
    ax.set_xlabel(lab); ax.set_title('Kendall τ = %.2f' % t['tau'], fontsize=8)
    ax.grid(True, color='#eee', lw=0.6)
axes[0].set_ylabel('regret (% of fault-free cost)')
axes[0].scatter([], [], color=ORANGE, s=20, label='samples dropped (outage, loss, reset)')
axes[0].scatter([], [], color=BLUE, s=20, label='samples late (delay, jitter)')
axes[0].legend(frameon=False, fontsize=6.5, loc='upper right')
fig.tight_layout(); fig.savefig(OUT + 'network_faults.pdf'); plt.close(fig)
print('figures written')
