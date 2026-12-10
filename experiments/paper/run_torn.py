"""Exploratory E3: torn writes. LazyFS splits one write into 3 parts, persists a random subset, then crashes."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get('FAULTREGRET_ROOT', os.path.abspath(os.path.join(HERE, '..', '..')))
import json, os, random, shutil, subprocess, sys, time
sys.path.insert(0, ROOT)
from faultregret.injectors.designs2 import make, load_state
from faultregret.injectors import designs2 as D2

MNT, LROOT, FIFO = '/tmp/lfs3.mnt', '/tmp/lfs3.root', '/tmp/faults3.fifo'
CFG = HERE + '/lazyfs3.toml'
open(CFG, 'w').write(open(ROOT + '/docker/lazyfs.toml').read().replace('/tmp/faults.fifo', FIFO))
TARGET = {'ow_fsync': 'state.json', 'ow_none': 'state.json', 'rn_full': 'state.json.tmp', 'log_fsync1': 'log.jsonl',
          'log_g10': 'log.jsonl', 'sq_del_full': 'state.db', 'sq_wal_full': 'state.db-wal', 'sq_wal_normal': 'state.db-wal'}

def mount():
    subprocess.run(['fusermount3', '-u', '-z', MNT], capture_output=True)
    os.makedirs(MNT, exist_ok=True); os.makedirs(LROOT, exist_ok=True)
    if os.path.exists(FIFO): os.remove(FIFO)
    p = subprocess.Popen([os.environ.get('LAZYFS_BIN', 'lazyfs'), MNT, '--config-path', CFG, '-o', 'allow_other', '-o', 'modules=subdir',
                          '-o', 'subdir=' + LROOT, '-f'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=HERE)
    for _ in range(100):
        if os.path.ismount(MNT) and os.path.exists(FIFO): return p
        time.sleep(0.05)
    raise RuntimeError('mount failed')

def trial(design, rng, k):
    p = mount()
    d = os.path.join(MNT, 't%d' % k); shutil.rmtree(os.path.join(LROOT, 't%d' % k), ignore_errors=True); os.makedirs(d, exist_ok=True)
    ds = make(design, d); ds.setup(dict(n=0, stock=1000, sales_today=0, history=[30] * 7))
    occ = rng.randint(3, 40)
    persist = rng.choice([[1], [2], [3], [1, 2], [1, 3], [2, 3]])
    with open(FIFO, 'w') as f:
        f.write('lazyfs::torn-op::file=%s::persist=%s::parts=3::occurrence=%d\n' % (os.path.join(LROOT, 't%d' % k, TARGET[design]), ','.join(map(str, persist)), occ))
    time.sleep(0.01)
    n_issued = 0
    try:
        for n in range(1, 200):
            for _ in ds.persist(dict(n=n, stock=1000 - n, sales_today=n % 30, history=[30] * 7)): pass
            n_issued = n
    except Exception:
        pass
    p.kill(); p.wait(); subprocess.run(['fusermount3', '-u', '-z', MNT], capture_output=True)
    bd = os.path.join(LROOT, 't%d' % k)
    n, status = type(make(design, bd)).recover(bd)
    st = load_state(design, bd)
    shutil.rmtree(bd, ignore_errors=True)
    fired = n_issued < 199
    return dict(design=design, occurrence=occ, persist=persist, fired=fired, issued=n_issued, recovered=n, status=status, usable=st is not None)

rng = random.Random(5); res = []
for design in TARGET:
    for k in range(40):
        res.append(trial(design, rng, len(res)))
    rr = [r for r in res if r['design'] == design]
    print('%-14s fired %2d  ok %2d empty %2d corrupt %2d  unusable %2d' % (design, sum(r['fired'] for r in rr), sum(r['status'] == 'ok' for r in rr),
          sum(r['status'] == 'empty' for r in rr), sum(r['status'] == 'corrupt' for r in rr), sum(not r['usable'] for r in rr)), flush=True)
    json.dump(res, open(HERE + '/torn_results.json', 'w'), indent=1)
json.dump(res, open(HERE + '/torn_results.json', 'w'), indent=1)
