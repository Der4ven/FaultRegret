"""FaultRegret evaluation: the framework used as a developer would use it, against the rules developers use today.

Experiment 1 (decision quality). A developer must choose how the replenishment application persists its stock
record. Six ways of choosing are compared:

    Common default          rename without fsync, the idiom most applications use
    Textbook safe           rename with fsync of the file and the directory
    Just use SQLite         SQLite with its defaults (rollback journal, synchronous=FULL)
    Zero-data-loss rule     the cheapest design that never lost an acknowledged update in the evidence
    Crash-consistency rule  the cheapest design that always recovered a valid state in the evidence
    FaultRegret             the least worst-case cost: fault-induced regret + priced persist time

Every rule chooses from the same evidence, available before deployment: the paper's 1,824 real-platform crashes
and the development half of the 3,073 Walmart seasons. Every choice is then evaluated on evidence it never saw:
fresh power losses measured on this machine, persist time measured on this machine, and the held-out half of the
seasons. Conditions: five Linux file systems, three prices of persist time, three kinds of demand (all, stable,
volatile). The metric is the application's cost per item-season, J = regret + kappa x persist time, and
FaultRegret's percent cost improvement over each rule.

Experiment 2 (end to end). The replenishment advisor runs as a real process for whole held-out seasons on a real
file system, persisting its record after every sale. On crash days it is killed and restarted, and the store it
recovers from holds exactly what one of this machine's fresh power losses for that design and file system left
(an unusable file, or the updates of the seconds that were lost). The season's actual cost is compared with what
Experiment 1's pricing predicts for the same seasons.

Requires Linux, root, loop devices, mkfs for each file system and a reflink-capable work directory.
"""
import copy
import json
import math
import os
import random
import shutil
import subprocess
import sys
import textwrap
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .domains import retail_real as R
from .injectors import ext4crash as X
from .injectors.designs2 import DESIGNS, NAME, load_state, make

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
OUT = os.environ.get('FAULTREGRET_EVAL', '/var/lib/faultregret/eval')
WORK = os.path.join(os.environ.get('FAULTREGRET_WORK', '/mnt/rl'), 'eval')
FS = ['ext4', 'ext4-noautoalloc', 'ext4-writeback', 'xfs', 'btrfs']
FSNAME = {'ext4': 'ext4', 'ext4-noautoalloc': 'ext4 noauto', 'ext4-writeback': 'ext4 wback', 'xfs': 'XFS', 'btrfs': 'Btrfs'}
KAPPAS = [0.01, 0.115, 1.0]          # $ per second of persist time per item-season: cheap, the paper's break-even, dear
KAPPA = 0.115
RATE = 1.0                           # updates per second, as in the paper's real-platform campaign
WINDOW = (40.0, 100.0)               # the paper's crash window
SEED = 2026
LAM = 1 / 30                         # crash days per day, as in the paper's pricing
RULES = [
    ('default', 'Common default', 'rename without fsync'),
    ('textbook', 'Textbook safe', 'rename + fsync file and directory'),
    ('sqlite', 'Just use SQLite', 'SQLite defaults (journal, FULL)'),
    ('dataloss', 'Zero-data-loss rule', 'cheapest design with no lost update'),
    ('consistency', 'Consistency rule', 'cheapest design always valid'),
    ('faultregret', 'FaultRegret', 'least regret + priced persist time'),
]
FIXED = {'default': 'rn_none', 'textbook': 'rn_full', 'sqlite': 'sq_del_full'}


def say(msg=''):
    print(msg, flush=True)


def _path(name):
    os.makedirs(OUT, exist_ok=True)
    return os.path.join(OUT, name)


def _load(name, default=None):
    try:
        return json.load(open(_path(name)))
    except (OSError, ValueError):
        return default


def _save(name, obj):
    tmp = _path(name) + '.tmp'
    json.dump(obj, open(tmp, 'w'), indent=1)
    os.replace(tmp, _path(name))


# ---------------------------------------------------------------- the world: seasons, split, demand groups
_W = {}


def world():
    if not _W:
        W = R.load(os.path.join(ROOT, 'data', 'm5_episodes_v2.npz'))
        N = W['D'].shape[0]
        idx = np.arange(N)
        dev, held = idx[idx % 2 == 0], idx[idx % 2 == 1]
        cfg = json.load(open(os.path.join(ROOT, 'experiments', 'v12', 'v12_real_config.json')))
        cv = W['D'].std(axis=1) / np.maximum(W['D'].mean(axis=1), 1e-9)
        lo, hi = np.percentile(cv[held], [100 / 3, 200 / 3])
        hcv = cv[held]
        groups = {'all': np.arange(len(held)), 'stable': np.where(hcv <= lo)[0], 'volatile': np.where(hcv >= hi)[0]}
        _W.update(W=W, N=N, dev=dev, held=held, ups=cfg['updates_per_item_season'], O_paper=cfg['overhead'],
                  groups=groups, materiality=cfg['materiality'], twin_all=cfg['twin'])
    return _W


def _sub(W, rows):
    n = W['D'].shape[0]
    return {k: (v[rows] if isinstance(v, np.ndarray) and v.ndim >= 1 and v.shape[0] == n else v) for k, v in W.items()}


def _scaled(W):
    Wr = dict(W)
    full = world()['W']['S'].mean()                                    # the paper's scale: all 3,073 seasons
    Wr['S'] = W['S'] * (RATE * R.OPEN_SECONDS / full)                  # store-wide stream at the campaign's rate
    return Wr


def regret_vector(rows, part='held', item_stream=False):
    """Per-season regret of crashes drawn from `rows`, the paper's way (seed 2026, fault-free twin, restart from
    configuration), on the development or the held-out seasons."""
    w = world()
    sel = w['held'] if part == 'held' else w['dev']
    W = _sub(w['W'], sel)
    twin = R.simulate(W, None, restart='config')
    F = R.Faults([{k: r[k] for k in ('design', 'platform', 'rate', 'status', 'recovered', 'stop_event', 'acked')} for r in rows])
    return R.simulate(_scaled(W), F, restart='config') - twin


# ---------------------------------------------------------------- the rules: what each would choose
def paper_rows():
    """The paper's real-platform crashes at one update per second: default ext4 from the ext4 campaign, the other four
    file systems from the platform campaign."""
    ex = json.load(open(os.path.join(ROOT, 'experiments', 'v12', 'ext4_results.json')))
    pf = json.load(open(os.path.join(ROOT, 'experiments', 'v12', 'platform_results.json')))
    return [r for r in ex if r['platform'] == 'ext4' and abs(r['rate'] - 1.0) < 1e-9] + [r for r in pf if abs(r['rate'] - 1.0) < 1e-9]


def _lost(r):
    return r['acked'] if r['status'] != 'ok' else max(0, r['acked'] - r['recovered'])


def decisions(progress=say):
    """Each rule's choice from the paper's evidence (its real-platform crashes, development seasons)."""
    got = _load('decisions.json')
    if got:
        return got
    w = world()
    rows = paper_rows()
    O = w['O_paper']
    progress('  pricing the paper\'s 1,140 crashes at one update per second (12 per design and file system) on the development seasons')
    worst = {}
    for d in DESIGNS:
        worst[d] = max(float(regret_vector([r for r in rows if r['design'] == d and r['platform'] == f], 'dev').mean())
                       for f in FS)
    zero_loss = [d for d in DESIGNS if all(_lost(r) == 0 for r in rows if r['design'] == d)]
    always_ok = [d for d in DESIGNS if all(r['status'] == 'ok' for r in rows if r['design'] == d)]
    choice = {}
    for k in KAPPAS:
        c = dict(FIXED)
        c['dataloss'] = min(zero_loss, key=lambda d: O[d])
        c['consistency'] = min(always_ok, key=lambda d: O[d])
        c['faultregret'] = min(DESIGNS, key=lambda d: (worst[d] + k * O[d], O[d]))
        choice[str(k)] = c
    out = dict(choice=choice, worst_dev=worst, overhead_paper=O, zero_loss=zero_loss, always_valid=always_ok,
               materiality=w['materiality'])
    _save('decisions.json', out)
    return out


def designs_needed(dec):
    return sorted({d for c in dec['choice'].values() for d in c.values()}, key=DESIGNS.index)


# ---------------------------------------------------------------- live measurements on this machine
def _mount(fs, tag):
    """A fresh disk with file system `fs`, mounted with the paper's options. Returns (img, mnt, loop, store dir)."""
    os.makedirs(WORK, exist_ok=True)
    img = os.path.join(WORK, '%s.img' % tag); mnt = os.path.join(WORK, 'm-%s' % tag)
    os.makedirs(mnt, exist_ok=True)
    mk, mb, opts = X.PLATFORMS[fs]
    if fs == 'btrfs':                                   # a fresh file system each time: copies would share its fsid
        X._sh('truncate', '-s', '%dM' % mb, img); X._sh(*(mk + [img]))
    else:
        X._copy(X.template(os.path.join(WORK, 'template-%s.img' % fs), fs), img)
    loop = X._sh('losetup', '-f', '--show', img)
    X._sh(*(['mount'] + (['-o', opts] if opts else []) + [loop, mnt]))
    d = os.path.join(mnt, 'store')
    os.makedirs(d, exist_ok=True)
    return img, mnt, loop, d


def _unmount(img, mnt, loop):
    subprocess.run(['umount', mnt], capture_output=True)
    subprocess.run(['losetup', '-d', loop], capture_output=True)
    for p in (img,):
        if os.path.exists(p):
            os.remove(p)
    shutil.rmtree(mnt, ignore_errors=True)


def _release(ds):
    if getattr(ds, 'fd', None) is not None:
        os.close(ds.fd); ds.fd = None
    if getattr(ds, 'c', None) is not None:
        ds.c.close(); ds.c = None


def latency(fs, design, n=500):
    img, mnt, loop, d = _mount(fs, 'lat-%s-%s' % (fs, design))
    try:
        ds = make(design, d); ds.setup(X._state(0))
        lat = []
        for i in range(1, n + 1):
            t = time.perf_counter()
            for _ in ds.persist(X._state(i)):
                pass
            lat.append(time.perf_counter() - t)
        _release(ds)
    finally:
        _unmount(img, mnt, loop)
    return float(np.median(lat))


_tlock = threading.Lock()


def _templates():
    os.makedirs(WORK, exist_ok=True)
    with _tlock:
        return {f: X.template(os.path.join(WORK, 'template-%s.img' % f), f) for f in FS if f != 'btrfs'} | \
               {'btrfs': X.template(os.path.join(WORK, 'template-btrfs.img'), 'btrfs')}


def measure(reps=5, parallel=None, fss=None, progress=say):
    """Persist time and fresh power losses on this machine for every design some rule chooses. Resumable."""
    dec = decisions(progress)
    need = designs_needed(dec)
    fss = fss or FS
    w = world()
    lat = _load('latency.json', {})
    todo = [(f, d) for f in fss for d in need if '%s|%s' % (f, d) not in lat]
    if todo:
        progress('  persist time on this machine: %d design x file-system pairs, 500 updates each' % len(todo))
    for f, d in todo:
        p50 = latency(f, d)
        lat['%s|%s' % (f, d)] = dict(p50_s=p50, per_season_s=p50 * w['ups'])
        _save('latency.json', lat)
        progress('    %-12s %-34s %8.0f us per update  %7.2f s per item-season' % (FSNAME[f], NAME[d], p50 * 1e6, p50 * w['ups']))
    rows = _load('crashes.json', [])
    have = {}
    for r in rows:
        have[(r['platform'], r['design'])] = have.get((r['platform'], r['design']), 0) + 1
    jobs = [(f, d, i) for f in fss for d in need for i in range(have.get((f, d), 0), reps)]
    if not jobs:
        return rows
    par = parallel or max(1, min(4, os.cpu_count() or 1))
    progress('  fresh power losses on this machine: %d crashes, %d at a time, 40-100 s each (about %d min)'
             % (len(jobs), par, math.ceil(len(jobs) * 70 / par / 60)))
    _templates()
    lock = threading.Lock()
    done = [0]
    rng = random.Random()

    def one(job):
        f, d, i = job
        r = X.crash_once(WORK, os.path.join(WORK, 'template-%s.img' % f), d, RATE, rng.uniform(*WINDOW),
                         'e%s%d%s' % (f, i, d), f)
        r['when'] = time.strftime('%Y-%m-%d %H:%M:%S')
        with lock:
            rows.append(r)
            _save('crashes.json', rows)
            done[0] += 1
            out = ('UNUSABLE (%s)' % r['status']) if r['status'] != 'ok' else \
                  ('recovered %d of %d' % (r['recovered'], r['acked']))
            progress('    [%3d/%d] %-12s %-30s cut at %5.1f s: %s' % (done[0], len(jobs), FSNAME[f], NAME[d][:30], r['crash_at'], out))
        return r

    with ThreadPoolExecutor(par) as ex:
        list(ex.map(one, jobs))
    return rows


# ---------------------------------------------------------------- Experiment 1: pricing the choices
def evaluate(progress=say):
    """Cost of each rule's choice on fresh crashes, measured persist time and held-out seasons."""
    dec = decisions(progress)
    rows = _load('crashes.json', [])
    lat = _load('latency.json', {})
    w = world()
    need = designs_needed(dec)
    vec = {}
    for f in FS:
        for d in need:
            rr = [r for r in rows if r['platform'] == f and r['design'] == d]
            if rr:
                vec[(f, d)] = regret_vector(rr, 'held')
    rng = np.random.default_rng(SEED)
    res = dict(cells={}, table={}, n_crashes=len(rows), seasons_held=int(len(w['held'])))
    for (f, d), v in vec.items():
        o = lat.get('%s|%s' % (f, d), {}).get('per_season_s')
        for g, ix in w['groups'].items():
            x = v[ix]
            boot = x[rng.integers(0, len(x), size=(1000, len(x)))].mean(axis=1)
            res['cells']['%s|%s|%s' % (f, d, g)] = dict(regret=float(x.mean()), lo=float(np.percentile(boot, 2.5)),
                                                         hi=float(np.percentile(boot, 97.5)), overhead_s=o,
                                                         crashes=len([r for r in rows if r['platform'] == f and r['design'] == d]),
                                                         unusable=sum(r['status'] != 'ok' for r in rows if r['platform'] == f and r['design'] == d))
    for k in KAPPAS:
        ch = dec['choice'][str(k)]
        for f in FS:
            for g in w['groups']:
                cost = {}
                for rule, _, _ in RULES:
                    c = res['cells'].get('%s|%s|%s' % (f, ch[rule], g))
                    if c is None or c['overhead_s'] is None:
                        continue
                    cost[rule] = dict(design=ch[rule], J=c['regret'] + k * c['overhead_s'], regret=c['regret'],
                                      overhead=k * c['overhead_s'], lo=c['lo'] + k * c['overhead_s'], hi=c['hi'] + k * c['overhead_s'])
                if 'faultregret' in cost:
                    jf = cost['faultregret']['J']
                    for rule in cost:
                        jr = cost[rule]['J']
                        cost[rule]['improvement'] = (100.0 * (jr - jf) / jr) if jr > 1e-9 else 0.0
                res['table']['%g|%s|%s' % (k, f, g)] = cost
    _save('evaluation.json', res)
    return res


# ---------------------------------------------------------------- Experiment 2: the real application, end to end
def _season(ep_index, design, fs, pool, seed, lam=LAM, crashes=True, margin=0.237, carry=0.25, count_every=14):
    """One held-out season of one item: the advisor runs as a real process on a real file system."""
    from scipy.stats import norm
    from .e2e import HIST, Advisor, Proc
    w = world()
    W = w['W']
    D, price, base, prev = W['D'][ep_index], float(W['price'][ep_index]), float(W['base'][ep_index]), W['prev'][ep_index]
    T = len(D)
    cs = margin * price; ch = carry * (1 - margin) * price / 365.0
    z = norm.ppf(cs / (cs + ch))
    sd0 = max(float(np.std(prev[-HIST:], ddof=1)), 1.0)
    stock0 = float(math.ceil(base + z * sd0))
    cfg = dict(base=base, stock0=stock0, z=z, fifo='/dev/null')
    init = dict(n=0, u=0, recI=stock0, hist=[base] * HIST, lvl=base, today=0.0)
    rng = random.Random(seed)
    img, mnt, loop, d = _mount(fs, 's%d%s%s%d' % (ep_index, design, fs, seed))
    t0 = time.time()
    try:
        make(design, d).setup(init)
        p = Proc(design, d, cfg, copy.deepcopy(init))
        mirror = Advisor(cfg, copy.deepcopy(init))       # the same advisor, kept by the driver to know past states
        past = deque([copy.deepcopy(init)], maxlen=4096)
        I = stock0; q_prev = 0.0; cost = 0.0; ncrash = 0; restarts = 0; lost_total = 0

        def step(cmd, apply):
            out = p.send(cmd)
            apply()
            past.append(copy.deepcopy(mirror.s))
            return out

        for t in range(T):
            I += q_prev
            sales = int(min(I, D[t]))
            short = D[t] - sales
            at = rng.randrange(sales) if crashes and sales > 0 and rng.random() < lam else None
            for e in range(sales):
                step('sale', mirror.sale)
                if at is not None and e == at:           # the machine stops: kill, then the disk as a power loss left it
                    p.kill()
                    r = rng.choice(pool)
                    if r['status'] != 'ok':
                        st = copy.deepcopy(init); restarts += 1
                    else:                                 # seconds lost, at this item's own rate of updates
                        lost_s = max(0, r['stop_event'] - r['recovered']) / RATE
                        L = int(round(lost_s * D[t] / R.OPEN_SECONDS))
                        st = copy.deepcopy(past[-1 - L]) if L < len(past) else copy.deepcopy(init)
                        lost_total += L
                    shutil.rmtree(d); os.makedirs(d)
                    make(design, d).setup(st)
                    rec = load_state(design, d)          # the application's own recovery reads the real file system
                    st = rec if rec is not None else copy.deepcopy(init)
                    p = Proc(design, d, cfg, copy.deepcopy(st))
                    mirror.s = copy.deepcopy(st)
                    past.clear(); past.append(copy.deepcopy(st))
                    ncrash += 1
            I -= sales
            if (t + 1) % count_every == 0:
                step('count %r' % float(I), lambda: mirror.count(float(I)))
            q = float(p.send('eod').split('\n')[0]); p.r.readline()
            mirror.end_of_day(); past.append(copy.deepcopy(mirror.s))
            q_prev = q
            cost += cs * short + ch * I
        p.stop()
    finally:
        _unmount(img, mnt, loop)
        if fs == 'btrfs':
            subprocess.run(['btrfs', 'device', 'scan', '--forget'], capture_output=True)
    return dict(cost=cost, crashes=ncrash, restarts=restarts, lost_updates=lost_total, seconds=time.time() - t0)


def e2e(seasons=6, fss=('xfs', 'btrfs', 'ext4'), parallel=None, progress=say):
    """Experiment 2: whole held-out seasons through the real process. Resumable."""
    dec = decisions(progress)
    designs = sorted(set(dec['choice'][str(KAPPA)].values()), key=DESIGNS.index)
    rows = _load('crashes.json', [])
    w = world()
    eps = [int(e) for e in random.Random(7).sample(list(w['held']), seasons)]
    got = _load('e2e.json', dict(episodes=eps, clean={}, runs={}))
    got['episodes'] = eps
    par = parallel or max(1, min(4, os.cpu_count() or 1))
    lock = threading.Lock()
    jobs = [('clean', e, None) for e in eps if str(e) not in got['clean']]
    jobs += [((f, d), e, i) for f in fss for d in designs for i, e in enumerate(eps)
             if '%s|%s|%d' % (f, d, e) not in got['runs']]
    if not jobs:
        return got
    progress('  %d season runs of the real advisor process, %d at a time' % (len(jobs), par))
    done = [0]

    def one(job):
        key, e, i = job
        if key == 'clean':
            r = _season(e, 'log_none', 'ext4', [], 0, crashes=False)
            with lock:
                got['clean'][str(e)] = r['cost']; done[0] += 1; _save('e2e.json', got)
                progress('    [%3d/%d] season %4d without crashes: $%.2f' % (done[0], len(jobs), e, r['cost']))
            return
        f, d = key
        pool = [r for r in rows if r['platform'] == f and r['design'] == d]
        if not pool:
            return
        r = _season(e, d, f, pool, 1000 + i)
        with lock:
            got['runs']['%s|%s|%d' % (f, d, e)] = r; done[0] += 1; _save('e2e.json', got)
            progress('    [%3d/%d] %-6s %-30s season %4d: %d crashes, %d restarts, %4.0f s'
                     % (done[0], len(jobs), FSNAME[f], NAME[d][:30], e, r['crashes'], r['restarts'], r['seconds']))

    clean = [j for j in jobs if j[0] == 'clean']
    with ThreadPoolExecutor(par) as ex:
        list(ex.map(one, clean))
    with ThreadPoolExecutor(par) as ex:
        list(ex.map(one, [j for j in jobs if j[0] != 'clean']))
    return got


def e2e_compare(seeds=200):
    """End-to-end regret per cell against the pricing of the same seasons with the same fresh crashes."""
    got = _load('e2e.json')
    rows = _load('crashes.json', [])
    if not got or not got['runs']:
        return None
    Wi = R.load(os.path.join(ROOT, 'data', 'm5_episodes_v2.npz'), item_stream=True)
    eps = got['episodes']
    Ws = _sub(Wi, np.array(eps))
    out = {}
    for key in sorted({k.rsplit('|', 1)[0] for k in got['runs']}):
        f, d = key.split('|')
        rr = [got['runs'].get('%s|%d' % (key, e)) for e in eps]
        if any(r is None for r in rr) or any(str(e) not in got['clean'] for e in eps):
            continue
        reg = [r['cost'] - got['clean'][str(e)] for r, e in zip(rr, eps)]
        pool = [r for r in rows if r['platform'] == f and r['design'] == d]
        F = R.Faults([{k: r[k] for k in ('design', 'platform', 'rate', 'status', 'recovered', 'stop_event', 'acked')} for r in pool])
        F.lost_sec = F.lost / RATE
        means = [float((R.simulate(Ws, F, lam=LAM, seed=s) - R.simulate(Ws, None, lam=LAM, seed=s)).mean()) for s in range(seeds)]
        lo, hi = np.percentile(means, [2.5, 97.5])
        out[key] = dict(e2e=float(np.mean(reg)), priced=float(np.mean(means)), lo=float(lo), hi=float(hi),
                        agree=bool(lo - 0.05 <= np.mean(reg) <= hi + 0.05), crashes=sum(r['crashes'] for r in rr),
                        restarts=sum(r['restarts'] for r in rr), seconds=float(np.mean([r['seconds'] for r in rr])))
    _save('e2e_compare.json', out)
    return out


# ---------------------------------------------------------------- the report (terminal, 80 columns)
TIE = 0.005                          # cost differences below half a cent per item-season are ties


def _money(v):
    return '0.00' if abs(v) < 0.005 else '%.2f' % v


def _machine():
    try:
        mem = int(open('/proc/meminfo').read().split()[1]) / 1048576
    except (OSError, ValueError, IndexError):
        mem = 0
    return '%d CPUs, %.0f GB memory, Linux %s' % (os.cpu_count() or 1, mem, os.uname().release)


def setup_lines():
    w = world()
    rows = _load('crashes.json', [])
    L = ['SETUP',
         '  machine        %s' % _machine(),
         '  application    replenishment advisor, Walmart M5, 3,073 item-seasons x 120 d',
         '  split          development %s, held-out %s; demand: stable, volatile'
         % ('{:,}'.format(len(w['dev'])), '{:,}'.format(len(w['held']))),
         '  file systems   ext4, ext4 noauto_da_alloc, ext4 data=writeback, XFS, Btrfs',
         '  fault          block snapshot at t ~ U(40,100) s; 1 update/s; remount, recover',
         '  evidence       decide: 1,140 paper crashes; evaluate: %d fresh crashes here' % len(rows),
         '  cost           J = W + kappa*O   kappa $%.3f/s   material $%.2f   tie $%.3f'
         % (KAPPA, w['materiality'], TIE),
         '',
         'RULES',
         '  %-20s %s' % ('Common default', 'rename, no fsync                      (fixed)'),
         '  %-20s %s' % ('Textbook safe', 'rename + fsync file + fsync dir       (fixed)'),
         '  %-20s %s' % ('Just use SQLite', 'rollback journal, synchronous=FULL    (fixed)'),
         '  %-20s %s' % ('Zero-data-loss rule', 'argmin O  s.t. lost = 0 in every crash'),
         '  %-20s %s' % ('Consistency rule', 'argmin O  s.t. usable after every crash'),
         '  %-20s %s' % ('FaultRegret', 'argmin W + kappa * O')]
    return L


def _family(d):
    return {'ow': 'overwrite in place', 'rn': 'write a copy and rename', 'log': 'append to a log',
            'sq': 'SQLite database'}[d.split('_')[0]]


def _firm(choice, W, O, kappa):
    """The range of prices of persist time over which `choice` stays the least W + kappa x O, and who wins
    outside it."""
    lo, hi = 0.0, float('inf')
    for d in W:
        if d == choice:
            continue
        dW, dO = W[choice] - W[d], O[d] - O[choice]       # choice wins while dW <= kappa * dO
        if dO > 0:
            lo = max(lo, dW / dO)
        elif dO < 0:
            hi = min(hi, (W[d] - W[choice]) / (O[choice] - O[d]))
    pick = lambda k: min(W, key=lambda d: (W[d] + k * O[d], O[d]))
    below = pick(lo * 0.5) if lo > 0 else None
    above = pick(hi * 1.5) if hi < float('inf') else None
    return lo, hi, below, above


def _intervals(W, O, lo=0.0, hi=1000.0):
    """The argmin of W + kappa * O over kappa in [lo, hi], as (from, to, design) intervals; the breakpoints are where
    two designs' cost lines cross."""
    ks = {lo, hi}
    ds = list(W)
    for i, a in enumerate(ds):
        for b in ds[i + 1:]:
            if O[a] != O[b]:
                k = (W[b] - W[a]) / (O[a] - O[b])
                if lo < k < hi:
                    ks.add(k)
    ks = sorted(ks)
    pick = lambda k: min(ds, key=lambda d: (W[d] + k * O[d], O[d]))
    out = []
    for x, y in zip(ks, ks[1:]):
        d = pick((x + y) / 2)
        if out and out[-1][2] == d:
            out[-1] = (out[-1][0], y, d)
        else:
            out.append((x, y, d))
    return out


class _Line:
    """Writes a line in pieces, so values appear as they are computed; collects whole lines for `out` if given."""
    def __init__(self, out):
        self.out, self.buf = out, ''

    def part(self, s):
        if self.out is None:
            sys.stdout.write(s)
            sys.stdout.flush()
        else:
            self.buf += s

    def end(self, s=''):
        if self.out is None:
            print(s, flush=True)
        else:
            self.out(self.buf + s)
            self.buf = ''


def decide_live(kappa=KAPPA, fss=None, out=None):
    """FaultRegret run in full, now, from the raw evidence: every crash outcome of the paper's campaign replayed
    through the development seasons against fault-free twins, the worst case over file systems, the priced
    overhead, the argmin and its sensitivity to kappa. Nothing is read from the evaluation's stored results."""
    ln = _Line(out)
    say_ = ln.end
    fss = fss or FS
    t0 = time.time()
    m4 = lambda v: '0' if abs(v) < 5e-5 else (('%.4f' % v) if abs(v) < 1 else ('%.2f' % v))
    short = lambda d: NAME[d].replace('periodic fsync every', 'fsync every').replace(', sync ', ' ')[:27]
    say_('fr decide   kappa $%g/s   file systems %d   evidence: raw' % (kappa, len(fss)))
    say_()
    say_('[1/5] load')
    t = time.time()
    rows = [r for r in paper_rows() if r['platform'] in fss]
    say_('  crash outcomes   %5s   %d designs x %d fs x %d      %5.1f s'
         % ('{:,}'.format(len(rows)), len(DESIGNS), len(fss), len(rows) // max(1, len(DESIGNS) * len(fss)),
            time.time() - t))
    t = time.time()
    w = world()
    O = w['O_paper']
    say_('  item-seasons     %5s   development split              %5.1f s'
         % ('{:,}'.format(len(w['dev'])), time.time() - t))
    t = time.time()
    say_('  overhead O(d)    %5d   s per item-season, %.1f saves' % (len(O), w['ups']))
    say_()
    say_('[2/5] R(d,f) = mean of C(crash) - C(twin) over crashes x seasons, $/item-season')
    say_('  %-27s' % 'design' + ''.join('%8s' % FSNAME[f].replace('ext4 ', '')[:7] for f in fss) + '%9s' % 'W')
    M = {}
    for d in DESIGNS:
        ln.part('  %-27s' % short(d))
        M[d] = {}
        for f in fss:
            M[d][f] = float(regret_vector([r for r in rows if r['design'] == d and r['platform'] == f], 'dev').mean())
            ln.part('%8s' % m4(M[d][f]))
        ln.end('%9s' % m4(max(M[d].values())))
    W = {d: max(M[d].values()) for d in DESIGNS}
    say_('  %d cells, W(d) = max over fs                       %5.1f s' % (len(DESIGNS) * len(fss), time.time() - t0))
    say_()
    say_('[3/5] J(d) = W(d) + %g * O(d)' % kappa)
    say_('  %3s  %-29s %8s %8s %8s  %s' % ('#', 'design', 'W $', 'O s', 'J $', 'rule'))
    J = {d: W[d] + kappa * O[d] for d in DESIGNS}
    order = sorted(DESIGNS, key=lambda d: (J[d], O[d]))
    ruled = {}
    for k, v in FIXED.items():
        ruled.setdefault(v, []).append({'default': 'Common default', 'textbook': 'Textbook safe',
                                        'sqlite': 'Just use SQLite'}[k])
    zero = [d for d in DESIGNS if all(_lost(r) == 0 for r in rows if r['design'] == d)]
    okay = [d for d in DESIGNS if all(r['status'] == 'ok' for r in rows if r['design'] == d)]
    ruled.setdefault(min(zero, key=lambda d: O[d]), []).append('Zero-data-loss')
    ruled.setdefault(min(okay, key=lambda d: O[d]), []).append('Consistency')
    num = lambda v: ('%.4f' % v) if v < 1 else ('%.2f' % v)
    for i, d in enumerate(order):
        say_(('  %3d  %-29s %8s %8.3f %8s  %s' % (i + 1, NAME[d][:29], m4(W[d]), O[d], num(J[d]),
                                                  ', '.join(ruled.get(d, [])))).rstrip())
    choice = order[0]
    say_()
    say_('[4/5] argmin over kappa in [0, 1000] $/s')
    for a, b, d in _intervals(W, O):
        say_('  [%8s, %8s)  %s' % ('%.4g' % a, '%.4g' % b, NAME[d]))
    say_()
    say_('[5/5] checks at kappa $%g' % kappa)
    tied = [d for d in order[1:] if J[d] - J[choice] < TIE]
    lose = [d for d in order if W[d] >= w['materiality']]
    say_('  tie   |J - J*| < %.3f' % TIE)
    for d in tied or [None]:
        say_('        %s' % (NAME[d] if d else '-'))
    say_('  loss  W >= %.2f' % w['materiality'])
    for d in lose or [None]:
        say_('        %s' % (NAME[d] if d else '-'))
    say_()
    say_('result')
    say_('  J*  %s   W*  %s   O*  %.3f s                          %5.1f s'
         % (num(J[choice]), m4(W[choice]), O[choice], time.time() - t0))
    say_('  d*  %s' % NAME[choice])
    lo, hi, below, above = _firm(choice, W, O, kappa)
    return dict(choice=choice, worst=W, matrix=M, J=J, firm=(lo, hi, below, above))


def decision_lines(dec=None, kappa=KAPPA, top=4):
    """FaultRegret's recorded decision (paper evidence, development seasons), ranked by J = W + kappa * O."""
    dec = dec or decisions(lambda m: None)
    worst, O, ch = dec['worst_dev'], dec['overhead_paper'], dec['choice'][str(kappa)]
    J = {d: worst[d] + kappa * O[d] for d in worst}
    order = sorted(J, key=lambda d: (J[d], O[d]))
    picked = {}
    for rule, label, _ in RULES:
        picked.setdefault(ch[rule], []).append(label)
    show = order[:top] + [d for d in order[top:] if d in picked]
    L = ['DECISIONS (paper evidence, development seasons, kappa $%.3f/s)' % kappa,
         '  %-29s %8s %8s %8s  %s' % ('design', 'W $', 'O s', 'J $', 'chosen by')]
    num = lambda v: ('%.4f' % v) if v < 1 else ('%.2f' % v)
    for i, d in enumerate(show):
        if i == top and len(show) > top:
            L.append('  ...')
        L.append(('  %-29s %8s %8.3f %8s  %s' % (NAME[d][:29], num(worst[d]), O[d], num(J[d]),
                                                 ', '.join(picked.get(d, [])))).rstrip())
    return L


def report_lines():
    dec = decisions(lambda m: None)
    ev = _load('evaluation.json')
    lat = _load('latency.json', {})
    if not ev:
        return setup_lines() + [''] + decision_lines(dec) + ['', 'No results yet: run  fr eval']
    L = setup_lines() + [''] + decision_lines(dec)
    ch = dec['choice'][str(KAPPA)]
    L += ['', 'TABLE 1. WHAT EACH WAY OF CHOOSING PICKS',
          '  %-22s %-34s %8s' % ('rule', 'design chosen', 'persist'),
          '  %-22s %-34s %8s' % ('', '', 's/season')]
    for rule, label, _ in RULES:
        d = ch[rule]
        o = [lat[k]['per_season_s'] for k in lat if k.endswith('|' + d)]
        L.append('  %-22s %-34s %8s' % (label, NAME[d][:34], ('%.2f' % np.mean(o)) if o else '-'))
    fss = [f for f in FS if ev['table'].get('%g|%s|all' % (KAPPA, f))]
    L += ['', 'TABLE 2. COST PER ITEM-SEASON ($) OF EACH RULE\'S CHOICE, BY FILE SYSTEM',
          '  (held-out seasons, fresh crashes; kappa $%.3f per second)' % KAPPA,
          '  %-21s' % 'rule' + ''.join('%12s' % FSNAME[f] for f in fss)]
    for rule, label, _ in RULES:
        cells = [ev['table'].get('%g|%s|all' % (KAPPA, f), {}).get(rule) for f in fss]
        L.append('  %-21s' % label + ''.join('%12s' % (_money(c['J']) if c else '-') for c in cells))
    mat = decisions(lambda m: None)['materiality']
    L += ['', 'TABLE 3. MAXIMUM PERCENT COST IMPROVEMENT OF FAULTREGRET OVER EACH RULE',
          '  (file system where it is highest in parentheses; = a tie within half a',
          '  cent; last column: the largest saving in dollars per item-season at',
          '  kappa $%.3f, * if above the $%.2f materiality threshold)' % (KAPPA, mat),
          '  %-20s %12s %12s %12s %12s' % ('rule', 'kappa $0.01', 'kappa $0.115', 'kappa $1', 'saving')]
    wins = ties = losses = 0
    saving, dear = {}, {}
    for rule, label, _ in RULES[:-1]:
        row = []
        top = top1 = 0.0
        for k in KAPPAS:
            best = None
            for f in fss:
                c = ev['table'].get('%g|%s|all' % (k, f), {})
                if rule not in c or 'faultregret' not in c:
                    continue
                diff = c[rule]['J'] - c['faultregret']['J']
                if k == KAPPA:
                    top = max(top, diff)
                if k == KAPPAS[-1]:
                    top1 = max(top1, diff)
                if diff > TIE:
                    wins += 1
                elif diff < -TIE:
                    losses += 1
                else:
                    ties += 1
                if diff > TIE and (best is None or c[rule]['improvement'] > best[0]):
                    best = (c[rule]['improvement'], f)
            row.append('%5.1f (%s)' % (best[0], FSNAME[best[1]][:5]) if best else '=')
        saving[rule] = top
        dear[rule] = top1
        sv = ('$%.2f %s' % (top, '*' if top > mat else '')) if top > TIE else '='
        L.append('  %-20s %12s %12s %12s %12s' % (label, *row, sv))
    L.append('  * material: above the threshold')
    L += ['', 'TABLE 4. PERCENT COST IMPROVEMENT OF FAULTREGRET BY DEMAND (kappa $%.3f,' % KAPPA,
          '  maximum over file systems)',
          '  %-22s %13s %13s %13s' % ('rule', 'all items', 'stable', 'volatile')]
    for rule, label, _ in RULES[:-1]:
        row = []
        for g in ('all', 'stable', 'volatile'):
            best = None
            for f in fss:
                c = ev['table'].get('%g|%s|%s' % (KAPPA, f, g), {})
                if rule in c and 'faultregret' in c and c[rule]['J'] - c['faultregret']['J'] > TIE:
                    if best is None or c[rule]['improvement'] > best:
                        best = c[rule]['improvement']
            row.append('%5.1f' % best if best is not None else '=')
        L.append('  %-22s %13s %13s %13s' % (label, *row))
    L += ['', 'FIGURE 1. COST PER ITEM-SEASON OF EACH RULE\'S CHOICE (log scale)']
    for f in [x for x in ('xfs', 'btrfs') if x in fss] or fss[:2]:
        L.append('  %s' % FSNAME[f])
        c = ev['table'].get('%g|%s|all' % (KAPPA, f), {})
        for rule, label, _ in RULES:
            if rule not in c:
                continue
            j = c[rule]['J']
            n = 0 if j <= 0.001 else int(round(8 * (math.log10(j) + 3)))   # $0.001 -> 0, $1,000 -> 48
            L.append('    %-20s %-44s %8s' % (label, '#' * max(1, min(44, n)), '$' + _money(j)))
    total = wins + ties + losses
    lab = dict((r, l) for r, l, _ in RULES)
    L += ['', 'SUMMARY',
          '  comparisons    %d   (5 rules x %d fs x 3 kappa)' % (total, len(fss)),
          '  FaultRegret    lower %d   equal %d   higher %d' % (wins, ties, losses),
          '  saving $/item-season       kappa $%.3f    kappa $1' % KAPPA]
    for r in saving:
        f1 = lambda v: (('%.2f' % v) + (' *' if v > mat else '  ')) if v > TIE else '=   '
        L.append('    %-22s %12s %11s' % (lab[r], f1(saving[r]), f1(dear[r])))
    L.append('  * >= materiality $%.2f' % mat)
    cmp_ = _load('e2e_compare.json')
    if cmp_:
        L += ['', 'TABLE 5. END TO END: THE REAL APPLICATION THROUGH WHOLE SEASONS',
              '  (mean regret per item-season, $; priced = Experiment 1\'s pricing of the',
              '  same seasons with the same fresh crashes, 95% interval)',
              '  %-6s %-29s %7s %23s %6s' % ('fs', 'design', 'e2e', 'priced [95% interval]', 'agree')]
        for key, v in sorted(cmp_.items(), key=lambda kv: (FS.index(kv[0].split('|')[0]), DESIGNS.index(kv[0].split('|')[1]))):
            f, d = key.split('|')
            L.append('  %-6s %-29s %7s %23s %6s' % (FSNAME[f][:6], NAME[d][:29], _money(v['e2e']),
                     '%s [%s, %s]' % (_money(v['priced']), _money(v['lo']), _money(v['hi'])), 'yes' if v['agree'] else 'NO'))
        ok = sum(v['agree'] for v in cmp_.values())
        L.append('  agree %d/%d' % (ok, len(cmp_)))
    return L


# ---------------------------------------------------------------- environment and the in-class live sample
def environment():
    """What real power losses need on this machine, and what is missing. After a reboot the file-system modules are
    not loaded and the work area is not mounted, so both are brought back first (as root)."""
    issues = []
    if os.uname().sysname == 'Linux' and os.geteuid() == 0:
        if shutil.which('modprobe'):
            for m in ('loop', 'xfs', 'btrfs'):
                subprocess.run(['modprobe', m], capture_output=True)
        base0 = os.path.dirname(WORK)
        img = os.environ.get('FAULTREGRET_WORK_IMG', '/var/lib/faultregret/rl.img')
        if os.path.exists(img) and shutil.which('mountpoint') and \
                subprocess.run(['mountpoint', '-q', base0]).returncode != 0:
            os.makedirs(base0, exist_ok=True)
            subprocess.run(['mount', '-o', 'loop', img, base0], capture_output=True)
    if os.uname().sysname != 'Linux':
        issues.append('not Linux')
    if os.geteuid() != 0:
        issues.append('not root')
    for t in ('losetup', 'mount', 'mkfs.ext4', 'mkfs.xfs', 'mkfs.btrfs'):
        if not shutil.which(t):
            issues.append('missing ' + t)
    try:
        fs = open('/proc/filesystems').read().split()
        issues += ['kernel lacks %s' % f for f in ('ext4', 'xfs', 'btrfs') if f not in fs]
    except OSError:
        pass
    base = os.path.dirname(WORK)
    ok = False
    if not issues and os.path.isdir(base):
        try:
            os.makedirs(WORK, exist_ok=True)
            a, b = os.path.join(WORK, '.rl'), os.path.join(WORK, '.rl2')
            open(a, 'wb').write(b'\0' * 4096)
            ok = subprocess.run(['cp', '--reflink=always', a, b], capture_output=True).returncode == 0
            for p in (a, b):
                if os.path.exists(p):
                    os.remove(p)
        except OSError:
            ok = False
    if not issues and not ok:
        issues.append('no reflink work area at %s (run scripts/live_setup.sh once)' % base)
    return issues


def live_sample(progress=say):
    """In class: four fresh power losses at once (the common default and FaultRegret's choice, on XFS and Btrfs),
    each priced at once and set beside the corresponding cell of the full evaluation."""
    dec = decisions(lambda m: None)
    fr = dec['choice'][str(KAPPA)]['faultregret']
    lanes = [('xfs', 'rn_none'), ('xfs', fr), ('btrfs', 'rn_none'), ('btrfs', fr)]
    _templates()
    lock = threading.Lock()
    rng = random.Random()
    shown = {}
    progress('fr live   4 runs   1 update/s   cut at t ~ U(40, 100) s\n')

    def one(lane):
        f, d = lane
        tag = '%-6s %-30s' % (FSNAME[f], NAME[d][:30])

        def hook(stage, info):
            if stage == 'running' and info['acked'] and info['acked'] % 15 == 0 and shown.get(lane) != info['acked']:
                shown[lane] = info['acked']
                with lock:
                    progress('  %s update %3d acknowledged' % (tag, info['acked']))
            elif stage == 'stopped':
                with lock:
                    progress('  %s POWER CUT at %.1f s' % (tag, info['t']))
        try:
            r = X.crash_once(WORK, os.path.join(WORK, 'template-%s.img' % f), d, RATE, rng.uniform(*WINDOW),
                             '%s%s-%d-%d' % (f, d, os.getpid(), int(time.time())), f, hook=hook)
        except Exception as e:                             # one failed lane must not stop the other three
            with lock:
                progress('  %s ERROR %s' % (tag, (str(e).splitlines() or [type(e).__name__])[0][:40]))
            r = None
        return lane, r

    with ThreadPoolExecutor(len(lanes)) as ex:
        res = list(ex.map(one, lanes))
    ev = _load('evaluation.json', {})
    progress('\n  %-6s %-30s %-18s %9s %9s' % ('fs', 'design', 'recovered', 'this cut', 'eval'))
    for (f, d), r in res:
        if r is None:
            progress('  %-6s %-30s %-18s %9s %9s' % (FSNAME[f], NAME[d][:30], 'error', '-', '-'))
            continue
        what = ('unusable (%s)' % r['status'] if r['status'] != 'ok' else '%d / %d updates' % (r['recovered'], r['acked']))
        reg = float(regret_vector([r], 'held').mean())
        cell = ev.get('cells', {}).get('%s|%s|all' % (f, d))
        progress('  %-6s %-30s %-18s %9s %9s' % (FSNAME[f], NAME[d][:30], what, '$' + _money(reg),
                                                 ('$' + _money(cell['regret'])) if cell else '-'))
    progress('\n  regret $/item-season, held-out seasons; eval = same cell, full evaluation')
    old = _load('live_sample.json', [])
    _save('live_sample.json', old + [r for _, r in res if r is not None])
