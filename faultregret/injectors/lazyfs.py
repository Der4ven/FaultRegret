"""Injector plug-in: real power-loss faults with LazyFS (Linux, or Docker on macOS).

A workload of sale events runs in a child process on a LazyFS mount. At a random event and a random
system-call boundary inside that event's persist protocol, the child is killed with SIGKILL and
LazyFS drops its unsynced cache (lazyfs::clear-cache), which is a power loss. The design's recovery
procedure then reads the directory. Persistence models:
  posix      nothing reaches the disk unless fsynced (LazyFS default)
  writeback  all cached data is persisted every W events (lazyfs::cache-checkpoint)
Rows are written in the same format the replay injector reads.
"""
import json
import os
import random
import shutil
import signal
import time

from .designs import DESIGNS, make

EVENTS = 90
W = 10


class LazyFS:
    def __init__(self, mount, fifo='/tmp/faults.fifo', settle=0.12):
        self.mount, self.fifo, self.settle = mount, fifo, settle

    def cmd(self, c):
        with open(self.fifo, 'w') as f:
            f.write(c + '\n')
        time.sleep(self.settle)

    def available(self):
        return os.path.ismount(self.mount) and os.path.exists(self.fifo)


def _state(n):
    return dict(n=n, day=(n - 1) // 30, stock=1000 - n, sales_today=(n - 1) % 30 + 1, history=[30] * 7)


def _child(fs, design, d, stop_event, u, model, wfd):
    ds = make(design, d)
    j = k = None
    for n in range(1, EVENTS + 1):
        if n == stop_event:
            k = ds.nops(n)
            j = 1 + int(u * k)
        ops = 0
        for _ in ds.persist(_state(n)):
            ops += 1
            if n == stop_event and ops == j and j < k:
                os.write(wfd, b'm'); time.sleep(60)
        if n == stop_event:
            os.write(wfd, b'e'); time.sleep(60)
        if model == 'writeback' and n % W == 0:
            fs.cmd('lazyfs::cache-checkpoint')


def crash_once(fs, design, model, rng, k=0):
    """Inject one power loss and return the outcome row."""
    d = os.path.join(fs.mount, 't%d' % k)
    shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    fs.cmd('lazyfs::cache-checkpoint')
    stop_event = rng.randint(31, EVENTS)
    u = rng.random()
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r)
        try:
            _child(fs, design, d, stop_event, u, model, w)
        finally:
            os._exit(0)
    os.close(w)
    where = os.read(r, 1)
    os.kill(pid, signal.SIGKILL); os.waitpid(pid, 0); os.close(r)
    acked = stop_event if where == b'e' else stop_event - 1
    fs.cmd('lazyfs::clear-cache')
    n, status = type(make(design, d)).recover(d)
    shutil.rmtree(d, ignore_errors=True)
    return dict(design=design, model=model, stop_event=stop_event, u=u, mid=(where == b'm'), acked=acked,
                recovered=n, status=status, lost=max(0, acked - n) if status == 'ok' else None)


def campaign(mount, out, trials=80, designs=None, models=('posix', 'writeback'), seed=2026, fifo='/tmp/faults.fifo', log=print):
    """Full experiment: `trials` crashes per design and model, saved to `out` after each design."""
    fs = LazyFS(mount, fifo)
    if not fs.available():
        raise RuntimeError('LazyFS is not mounted at %s (fifo %s). On macOS, use the Docker image.' % (mount, fifo))
    rng = random.Random(seed)
    res, k = [], 0
    for model in models:
        for des in designs or DESIGNS:
            for _ in range(trials):
                k += 1
                res.append(crash_once(fs, des, model, rng, k))
            json.dump(res, open(out, 'w'))
            rows = [x for x in res if x['design'] == des and x['model'] == model]
            log('%-9s %-18s total loss %3d/%d' % (model, des, sum(x['status'] != 'ok' for x in rows), len(rows)))
    return res


# ======================= v2 campaign: warm start, 19 designs, time-based writeback =======================
WARMUP = 110         # events persisted before any crash: every sync period (<=100) and writeback window (<=50) has run
EVENTS2 = 220


def _cmd(fs, c, settle):
    with open(fs.fifo, 'w') as f:
        f.write(c + '\n')
    time.sleep(settle)


def _state2(n):
    return dict(n=n, stock=1000 - n, sales_today=n % 30, history=[30] * 7)


def _child2(fs, design, d, stop_event, u, wb, wfd):
    from .designs2 import make as make2
    ds = make2(design, d)
    for n in range(1, EVENTS2 + 1):
        k = ds.nops() if n == stop_event else None
        j = 1 + int(u * k) if k else None
        ops = 0
        for _ in ds.persist(_state2(n)):
            ops += 1
            if n == stop_event and ops == j and j < k:
                os.write(wfd, b'm'); time.sleep(60)
        if n == stop_event:
            os.write(wfd, b'e'); time.sleep(60)
        if wb and n % wb == 0:
            _cmd(fs, 'lazyfs::cache-checkpoint', 0.003)


def crash_once2(fs, design, model, rng, k=0):
    """model: 'posix' or 'wbN' (all cached data persisted every N events, N = writeback window in events)."""
    from .designs2 import make as make2
    wb = 0 if model == 'posix' else int(model[2:])
    d = os.path.join(fs.mount, 'w%d' % k)
    shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    make2(design, d).setup(_state2(0))                 # warm start: store exists and is durable
    _cmd(fs, 'lazyfs::cache-checkpoint', 0.003)
    stop_event = rng.randint(WARMUP + 1, EVENTS2)
    u = rng.random()
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r)
        try:
            _child2(fs, design, d, stop_event, u, wb, w)
        finally:
            os._exit(0)
    os.close(w)
    where = os.read(r, 1)
    os.kill(pid, signal.SIGKILL); os.waitpid(pid, 0); os.close(r)
    acked = stop_event if where == b'e' else stop_event - 1
    _cmd(fs, 'lazyfs::clear-cache', 0.03)
    n, status = type(make2(design, d)).recover(d)
    shutil.rmtree(d, ignore_errors=True)
    last_wb = (acked // wb) * wb if wb else 0
    return dict(design=design, model=model, stop_event=stop_event, u=u, mid=(where == b'm'), acked=acked,
                recovered=n, status=status, lost=(acked - n) if status == 'ok' else None,
                rolled_back_to_start=(status == 'ok' and n == 0), last_writeback=last_wb)


def campaign2(mount, out, trials=80, designs=None, models=('posix', 'wb2', 'wb10', 'wb50'), seed=2027,
              fifo='/tmp/faults.fifo', log=print):
    from .designs2 import DESIGNS as D2
    fs = LazyFS(mount, fifo)
    if not fs.available():
        raise RuntimeError('LazyFS is not mounted at %s' % mount)
    rng = random.Random(seed)
    res, k = [], 0
    for model in models:
        for des in designs or D2:
            for _ in range(trials):
                k += 1
                res.append(crash_once2(fs, des, model, rng, k))
            json.dump(res, open(out, 'w'))
            rows = [x for x in res if x['design'] == des and x['model'] == model]
            ok = [x for x in rows if x['status'] == 'ok']
            log('%-6s %-15s empty %3d corrupt %2d rollback-to-start %3d mean lost(ok) %5.1f'
                % (model, des, sum(x['status'] == 'empty' for x in rows), sum(x['status'] == 'corrupt' for x in rows),
                   sum(x['rolled_back_to_start'] for x in rows), (sum(x['lost'] for x in ok) / len(ok)) if ok else -1))
    return res
