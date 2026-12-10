"""Figures for paper v12."""
import json
import os
import sys

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

sys.path.insert(0, os.environ.get('FR_CORE', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'fr-core')))  # framework-core branch checkout
from faultregret.mechanisms.storage import DESIGNS, NAME

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('OUT', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out')) + '/'
os.makedirs(OUT, exist_ok=True)
BLUE, ORANGE, GREEN, GREY, INK = '#2a78d6', '#eb6834', '#1baf7a', '#9a9890', '#222222'
plt.rcParams.update({'font.size': 8, 'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': '#888',
                     'axes.labelcolor': INK, 'xtick.color': '#555', 'ytick.color': '#555', 'font.family': 'DejaVu Sans'})
O = json.load(open(HERE + '/v12_outcomes.json'))['outcomes']
COLS = [('LazyFS posix', 'LazyFS:\nPOSIX bound'), ('LazyFS wb10', 'LazyFS:\nwriteback 10'), ('ext4', 'ext4'),
        ('ext4-noautoalloc', 'ext4,\nnoauto_da_alloc'), ('ext4-writeback', 'ext4,\ndata=writeback'), ('xfs', 'XFS'), ('btrfs', 'Btrfs')]

# Fig 1: outcome classes per design and fault model
fig, axes = plt.subplots(1, len(COLS), figsize=(7.1, 3.6), sharey=True)
for ax, (c, lab) in zip(axes, COLS):
    y = np.arange(len(DESIGNS))[::-1]
    E = np.array([O[c][d]['empty'] for d in DESIGNS]); I = np.array([O[c][d]['back'] for d in DESIGNS])
    A = np.array([(O[c][d]['any_acked_lost'] or 0) * (1 - O[c][d]['empty'] - O[c][d]['back']) for d in DESIGNS])
    ax.barh(y, E, color=ORANGE, height=0.72, label='no usable state')
    ax.barh(y, I, left=E, color='#f2b27e', height=0.72, label='initial state recovered')
    ax.barh(y, A, left=E + I, color=BLUE, height=0.72, label='acknowledged updates lost')
    ax.barh(y, 1 - E - I - A, left=E + I + A, color='#d9d7d0', height=0.72, label='nothing acknowledged lost')
    ax.set_title(lab, fontsize=7, color=INK); ax.set_xlim(0, 1); ax.set_xticks([0, 0.5, 1]); ax.set_xticklabels(['0', '', '1'], fontsize=6)
    ax.tick_params(axis='y', length=0)
axes[0].set_yticks(np.arange(len(DESIGNS))[::-1]); axes[0].set_yticklabels([NAME[d] for d in DESIGNS], fontsize=6.5)
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, l, loc='lower center', ncol=4, frameon=False, fontsize=7)
fig.text(0.6, 0.085, 'share of crashes', ha='center', fontsize=7, color='#555')
fig.subplots_adjust(left=0.215, right=0.99, bottom=0.2, top=0.9, wspace=0.1)
fig.savefig(OUT + 'crash_outcomes_v12.pdf'); plt.close(fig)

# Fig 2: worst-case regret over real platforms vs median latency on ext4, and the LazyFS POSIX bound
R = json.load(open(HERE + '/v12_real_config.json'))
L = json.load(open(HERE + '/v12_lazyfs_config.json'))
B = {b['design']: b for b in json.load(open(HERE + '/bench_latency.json')) if b['platform'] == 'ext4'}
fig, axes = plt.subplots(1, 2, figsize=(7.1, 2.7), sharey=True)
for ax, res, title, models in [(axes[0], R, 'worst case over five real platforms', ['ext4', 'ext4-noautoalloc', 'ext4-writeback', 'xfs', 'btrfs']),
                               (axes[1], L, 'LazyFS POSIX bound', ['posix'])]:
    xs, ys = [], []
    for d in DESIGNS:
        w = max(res['cells']['%s|%s' % (m, d)]['dR'] for m in models)
        x = B[d]['p50_us']; y = max(w, 0.01)
        xs.append(x); ys.append(y)
        mat = w > res['materiality']
        ax.scatter(x, y, s=16, color=ORANGE if mat else BLUE, zorder=3, edgecolor='white', linewidth=0.5)
        if mat and len(models) > 1:
            ax.annotate(NAME[d].replace('SQLite ', 'SQLite\n'), (x, y), fontsize=5.5, xytext=(4, -9 if 'Rename' in NAME[d] else 3),
                        textcoords='offset points', color='#444')
    if len(models) == 1:
        ax.text(0.02, 0.83, '6 designs at \\$108: rename without sync, and\nevery design that never syncs (rolled back)', transform=ax.transAxes, fontsize=6, color='#444')
        ax.annotate('periodic fsync every 100', (B['log_g100']['p50_us'], 0.163), fontsize=5.5, xytext=(5, 0), textcoords='offset points', color='#444')
    nsafe = sum(1 for d in DESIGNS if max(res['cells']['%s|%s' % (m, d)]['dR'] for m in models) <= res['materiality'])
    ax.text(0.02, 0.06, '%d designs with immaterial regret\n(drawn at $0.01 when below it)' % nsafe, transform=ax.transAxes, fontsize=6, color='#444')
    ax.axhline(res['materiality'], color=GREY, lw=0.8, ls='--'); ax.text(1.0, res['materiality'] * 1.25, 'materiality threshold', fontsize=6, color=GREY, transform=ax.get_yaxis_transform(), ha='right')
    ax.set_xscale('log'); ax.set_yscale('log'); ax.set_title(title, fontsize=8, color=INK)
    ax.set_xlabel('median persist latency per update on ext4 (µs)')
axes[0].set_ylabel('regret per item-season ($)')
fig.subplots_adjust(left=0.08, right=0.99, bottom=0.17, top=0.9, wspace=0.08)
fig.savefig(OUT + 'regret_overhead_v12.pdf'); plt.close(fig)
print('figures written')

# Fig 3: end-to-end validation (relabelled: periodic fsync)
P = os.path.join(HERE, '..', 'paper')
LAB = {'log_fsync1': 'Log + fsync each', 'ow_none': 'Overwrite, no sync', 'rn_none': 'Rename, no sync',
       'log_g10': 'Periodic fsync 10', 'log_g100': 'Periodic fsync 100', 'sq_wal_normal': 'SQLite WAL NORMAL'}
SAMPLES = [(P + '/e4_results.json', 'development sample (60 seasons)'), (P + '/e4_heldout.json', 'held-out sample (60 other seasons)')]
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
fig.subplots_adjust(left=0.2, right=0.98, bottom=0.25, top=0.91, wspace=0.08); fig.savefig(OUT + 'e2e_validation_v12.pdf'); plt.close(fig)
print('e2e figure written')
