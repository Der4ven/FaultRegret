"""End-to-end validation: the advisor runs as a real process on LazyFS.

The driver owns the world (true stock, real M5 demand). The advisor process owns its decision state (recorded
stock, recorded daily sales, smoothed level), persists it through a persistence design after every sale, and
places an order every evening. On a crash day the driver kills the advisor with SIGKILL at a random system-call
boundary inside the persist call of a random sale, drops LazyFS's unsynced cache (power loss), and restarts the
advisor, which recovers whatever state the store holds (or restarts from its configuration if none is usable).
Nothing is sampled or mapped: regret = cost of this run - cost of the same season without crashes.
"""
import json
import math
import os
import random
import shutil
import signal
import time

import numpy as np
from scipy.stats import norm

from .injectors.designs2 import load_state, make

HIST = 28


class Advisor:
    def __init__(self, cfg, state=None):
        self.cfg = cfg
        if state is None:
            state = dict(n=0, u=0, recI=cfg['stock0'], hist=[cfg['base']] * HIST, lvl=cfg['base'], today=0.0)
        self.s = state

    def sale(self):
        self.s['n'] += 1; self.s['u'] = self.s.get('u', 0) + 1; self.s['recI'] -= 1; self.s['today'] += 1

    def end_of_day(self, delivered_tomorrow_unknown=None):
        s, c = self.s, self.cfg
        s['hist'] = s['hist'][1:] + [s['today']]
        s['lvl'] = 0.2 * s['today'] + 0.8 * s['lvl']
        s['today'] = 0.0
        s['u'] = s.get('u', 0) + 1
        sd = max(float(np.std(s['hist'], ddof=1)), 1.0)
        f = max(s['lvl'], 0.0)
        q = float(max(0, math.ceil(f + c['z'] * sd - s['recI'])))     # whole units
        s['recI'] += q                         # order arrives next morning
        return q

    def count(self, true_stock):
        self.s['recI'] = float(true_stock); self.s['u'] = self.s.get('u', 0) + 1


def _child(design, d, cfg, state, rpipe, wpipe, crash_at):
    """Advisor process: reads commands, persists after every state change. crash_at = (op index) for the next sale."""
    ds = make(design, d)
    adv = Advisor(cfg, state)
    rf = os.fdopen(rpipe, 'r'); wf = os.fdopen(wpipe, 'w')
    for line in rf:
        cmd = line.split()
        if cmd[0] == 'sale':
            adv.sale()
            crash = len(cmd) > 1
            if crash:                                   # crash point drawn from this process's own protocol state
                kk = ds.nops(); j = 1 + int(float(cmd[1]) * kk)
            k = 0
            for _ in ds.persist(adv.s):
                k += 1
                if crash and k == j and j < kk:
                    wf.write('m\n'); wf.flush(); time.sleep(60)
            if crash:
                wf.write('e\n'); wf.flush(); time.sleep(60)
        elif cmd[0] == 'eod':
            q = adv.end_of_day()
            for _ in ds.persist(adv.s): pass
            wf.write('%r\n' % float(q)); wf.flush()
        elif cmd[0] == 'count':
            adv.count(float(cmd[1]))
            for _ in ds.persist(adv.s): pass
        elif cmd[0] == 'checkpoint':
            with open(cfg['fifo'], 'w') as f:
                f.write('lazyfs::cache-checkpoint\n')
            time.sleep(0.003)
        wf.write('ok\n'); wf.flush()


class Proc:
    def __init__(self, design, d, cfg, state, crash_at=None):
        r1, w1 = os.pipe(); r2, w2 = os.pipe()
        self.pid = os.fork()
        if self.pid == 0:
            os.close(w1); os.close(r2)
            try:
                _child(design, d, cfg, state, r1, w2, crash_at)
            finally:
                os._exit(0)
        os.close(r1); os.close(w2)
        self.w = os.fdopen(w1, 'w'); self.r = os.fdopen(r2, 'r')

    def send(self, s):
        self.w.write(s + '\n'); self.w.flush()
        return self.r.readline().strip()

    def kill(self):
        os.kill(self.pid, signal.SIGKILL); os.waitpid(self.pid, 0)
        for f in (self.w, self.r):
            try: f.close()
            except Exception: pass

    def stop(self):
        try:
            self.w.close()
        except Exception:
            pass
        os.waitpid(self.pid, 0)


_ACK = {}


def _open_ack(fifo):
    """Open the LazyFS completion fifo for reading once, before any command: LazyFS's fault worker blocks on
    opening that fifo until a reader exists and processes no command until then."""
    cpath = fifo.replace('.fifo', '_completed.fifo')
    if cpath not in _ACK and os.path.exists(cpath):
        _ACK[cpath] = os.open(cpath, os.O_RDWR | os.O_NONBLOCK)
    return _ACK.get(cpath)


def _clear_cache(fifo, timeout=10.0):
    """Power loss: ask LazyFS to drop its unsynced cache and wait for its completion notice when the
    completion fifo exists (fifo name with _completed), so recovery never reads before the cache is dropped."""
    fd = _open_ack(fifo)
    if fd is not None:
        try:
            while os.read(fd, 4096): pass                 # drain stale notices
        except BlockingIOError:
            pass
    with open(fifo, 'w') as f: f.write('lazyfs::clear-cache\n')
    if fd is None:
        time.sleep(0.03); return
    buf, t0 = b'', time.time()
    while b'finished::clear-cache' not in buf:
        try:
            buf += os.read(fd, 4096)
        except BlockingIOError:
            time.sleep(0.0005)
        if time.time() - t0 > timeout:
            raise RuntimeError('LazyFS did not acknowledge clear-cache')


def run_episode(ep, design, model, mount, fifo, lam=1 / 30, seed=0, margin=0.237, carry=0.25, count_every=14,
                crashes=True, workdir='e2e'):
    """One season of one item, real process on LazyFS. Returns (cost, n_crashes, outcomes)."""
    D, price, base, prev = ep['D'], float(ep['price']), float(ep['base']), ep['prev']
    T = len(D)
    cs = margin * price; ch = carry * (1 - margin) * price / 365.0
    z = norm.ppf(cs / (cs + ch))
    sd0 = max(float(np.std(prev[-HIST:], ddof=1)), 1.0)
    stock0 = float(math.ceil(base + z * sd0))
    cfg = dict(base=base, stock0=stock0, z=z, fifo=fifo)
    wb = 0 if model == 'posix' else int(model[2:])
    rng = random.Random(seed)
    _open_ack(fifo)
    d = os.path.join(mount, workdir); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    init = dict(n=0, u=0, recI=stock0, hist=[base] * HIST, lvl=base, today=0.0)
    make(design, d).setup(init)
    with open(fifo, 'w') as f: f.write('lazyfs::cache-checkpoint\n')
    time.sleep(0.003)
    p = Proc(design, d, cfg, init)
    I = stock0; q_prev = 0.0; cost = 0.0; ncrash = 0; outs = []; updates = 0; crash_log = []; issued_u = 0
    for t in range(T):
        I += q_prev
        sales = int(min(I, D[t]))
        short = D[t] - sales
        crash_at = None
        if crashes and rng.random() < lam and sales > 0:
            crash_at = rng.randrange(sales)
        for e in range(sales):
            if crash_at is not None and e == crash_at:
                p.w.write('sale %r\n' % rng.random()); p.w.flush()
                p.r.readline()                           # 'm' or 'e'
                p.kill()
                _clear_cache(fifo)
                st = load_state(design, d)
                outs.append('restart' if st is None else 'recovered')
                crash_log.append(dict(day=t, p=e, issued_u=issued_u + 1, rec_u=(st or {}).get('u'), usable=st is not None))
                if st is None:
                    st = dict(init); st['hist'] = list(init['hist'])
                p = Proc(design, d, cfg, st)
                ncrash += 1
            else:
                p.send('sale')
            updates += 1; issued_u += 1
            if wb and updates % wb == 0:
                p.send('checkpoint')
        I -= sales
        if (t + 1) % count_every == 0:                  # physical count before the evening order (as in pricing)
            p.send('count %r' % float(I)); issued_u += 1
        q = float(p.send('eod').split('\n')[0]); p.r.readline()
        updates += 1; issued_u += 1
        if wb and updates % wb == 0:
            p.send('checkpoint')
        q_prev = q
        cost += cs * short + ch * I
    p.stop()
    shutil.rmtree(d, ignore_errors=True)
    run_episode.last_crashes = crash_log
    return cost, ncrash, outs
