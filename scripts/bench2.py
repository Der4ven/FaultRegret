"""Overhead of the 19 persistence designs on the host file system (no FUSE).
Per design: per-update latency (median, p99) over N updates after a warm start, synchronous calls per update
(strace), and bytes written to storage per update (/proc/self/io)."""
import json, os, shutil, statistics, subprocess, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from faultregret.injectors.designs2 import DESIGNS, make

N = int(os.environ.get('N', 3000))
ROOT = os.environ.get('ROOT', '/tmp/fr-benchdir')


def io():
    d = dict(l.split(': ') for l in open('/proc/self/io').read().strip().split('\n'))
    return int(d['write_bytes']), int(d['wchar'])


def run_one(name):
    d = os.path.join(ROOT, name); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    ds = make(name, d); ds.setup(dict(n=0, stock=1000, sales_today=0, history=[30] * 7))
    for n in range(1, 51):                   # warm-up
        for _ in ds.persist(dict(n=n, stock=1000 - n, sales_today=n % 30, history=[30] * 7)): pass
    os.sync(); b0, c0 = io(); lat = []
    for n in range(51, 51 + N):
        st = dict(n=n, stock=1000 - n, sales_today=n % 30, history=[30] * 7)
        t = time.perf_counter()
        for _ in ds.persist(st): pass
        lat.append((time.perf_counter() - t) * 1e6)
    os.sync(); b1, c1 = io()
    lat.sort()
    return dict(design=name, median_us=statistics.median(lat), p99_us=lat[int(0.99 * len(lat))], mean_us=sum(lat) / len(lat),
                storage_bytes_per_update=(b1 - b0) / N, write_bytes_per_update=(c1 - c0) / N)


def syscalls(name):
    code = ("import sys;sys.path.insert(0,%r);from scripts.bench2 import run_one;import os;os.environ['N']='500';run_one(%r)"
            % (os.path.join(os.path.dirname(__file__), '..'), name))
    out = subprocess.run(['strace', '-f', '-c', '-e', 'trace=fsync,fdatasync,write,pwrite64,rename,openat',
                          sys.executable, '-c', code], capture_output=True, text=True, env=dict(os.environ, N='500')).stderr
    calls = {}
    for ln in out.split('\n'):
        p = ln.split()
        if len(p) >= 5 and p[-1] in ('fsync', 'fdatasync', 'write', 'pwrite64', 'rename', 'openat'):
            calls[p[-1]] = int(p[3]) if len(p) == 6 else int(p[3])
    return calls


if __name__ == '__main__':
    res = []
    for name in DESIGNS:
        r = run_one(name)
        c = syscalls(name)
        r['syncs_per_update'] = (c.get('fsync', 0) + c.get('fdatasync', 0)) / 550.0
        if name.endswith('dsync') and 'fdatasync' not in name:    # O_DSYNC: every write is synchronous
            r['syncs_per_update'] = c.get('write', 0) / 550.0; r['sync_note'] = 'O_DSYNC writes'
        r['syscalls'] = c
        res.append(r)
        print('%-15s median %7.1f us  p99 %7.1f us  syncs/update %.2f  storage B/update %7.0f'
              % (name, r['median_us'], r['p99_us'], r['syncs_per_update'], r['storage_bytes_per_update']), flush=True)
    json.dump(res, open(sys.argv[1] if len(sys.argv) > 1 else 'bench_v2.json', 'w'), indent=1)
