"""Overhead of each persistence design on the same real platforms as the crash campaign.

latency: per-update persist latency (median, p99, p99.9) at full speed, 2,000 updates, one design at a time.
bytes:   bytes the block device received per update at a fixed update rate (1, 10, 100 per second) over 120 s,
         including what writeback and journal commits write later (counted after unmount).
"""
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

sys.path.insert(0, os.environ.get('FR_CORE', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'fr-core')))  # framework-core branch checkout
from faultregret.mechanisms.storage import DESIGNS, make
from faultregret.injectors.blockcrash import PLATFORMS, template, _sh, _copy, _state

WORK = '/mnt/rl/benchwork'


def _mount(platform, tag):
    img = os.path.join(WORK, 'b%s.img' % tag); mnt = os.path.join(WORK, 'bm%s' % tag)
    os.makedirs(mnt, exist_ok=True)
    if platform == 'btrfs':
        _sh('truncate', '-s', '%dM' % PLATFORMS[platform][1], img); _sh(*(PLATFORMS[platform][0] + [img]))
    else:
        _copy(template(os.path.join(WORK, 'template-%s.img' % platform), platform), img)
    loop = _sh('losetup', '-f', '--show', img)
    opts = PLATFORMS[platform][2]
    _sh(*(['mount'] + (['-o', opts] if opts else []) + [loop, mnt]))
    d = os.path.join(mnt, 'store'); os.makedirs(d)
    return img, mnt, loop, d


def _close(ds):
    """Release a design's open file or database so the file system can be unmounted."""
    if getattr(ds, 'fd', None) is not None:
        os.close(ds.fd); ds.fd = None
    if getattr(ds, 'c', None) is not None:
        ds.c.close(); ds.c = None


def _unmount(img, mnt, loop):
    subprocess.run(['umount', mnt]); subprocess.run(['losetup', '-d', loop]); os.remove(img)


def _sectors_written(loop):
    return int(open('/sys/block/%s/stat' % os.path.basename(loop)).read().split()[6])


def latency(platform, design, n=2000):
    img, mnt, loop, d = _mount(platform, 'lat')
    ds = make(design, d); ds.setup(_state(0))
    lat = []
    for i in range(1, n + 1):
        t = time.perf_counter()
        for _ in ds.persist(_state(i)):
            pass
        lat.append(time.perf_counter() - t)
    _close(ds)
    _unmount(img, mnt, loop)
    a = np.array(lat) * 1e6
    return dict(platform=platform, design=design, n=n, p50_us=float(np.median(a)), p99_us=float(np.percentile(a, 99)),
                p999_us=float(np.percentile(a, 99.9)), max_us=float(a.max()), mean_us=float(a.mean()))


def bytes_per_update(platform, design, rate, seconds=120, tag=''):
    img, mnt, loop, d = _mount(platform, tag)
    ds = make(design, d); ds.setup(_state(0))
    subprocess.run(['sync', '-f', d])
    s0 = _sectors_written(loop)
    t0 = time.monotonic(); n = 0
    while time.monotonic() - t0 < seconds:
        n += 1
        for _ in ds.persist(_state(n)):
            pass
        dt = t0 + n / rate - time.monotonic()
        if dt > 0:
            time.sleep(dt)
    _close(ds)
    subprocess.run(['umount', mnt], check=True)                    # flushes what is still dirty: counted, as it would be written
    s1 = _sectors_written(loop)
    subprocess.run(['losetup', '-d', loop]); os.remove(img)
    return dict(platform=platform, design=design, rate=rate, updates=n, bytes=(s1 - s0) * 512,
                bytes_per_update=(s1 - s0) * 512 / n)


if __name__ == '__main__':
    os.makedirs(WORK, exist_ok=True)
    out = os.path.join(os.path.dirname(__file__), 'bench_platforms.json')
    res = json.load(open(out)) if os.path.exists(out) else dict(latency=[], bytes=[])
    what = sys.argv[1]
    if what == 'latency':
        for p in ['ext4', 'ext4-noautoalloc', 'ext4-writeback', 'xfs', 'btrfs']:
            for des in DESIGNS:
                r = latency(p, des); res['latency'].append(r); json.dump(res, open(out, 'w'), indent=1)
                print('%-17s %-15s p50 %8.0f  p99 %8.0f  p99.9 %8.0f us' % (p, des, r['p50_us'], r['p99_us'], r['p999_us']), flush=True)
    else:
        jobs = [(p, des, r) for p in ['ext4'] for r in (1.0, 10.0, 100.0) for des in DESIGNS]
        with ThreadPoolExecutor(12) as ex:
            for r in ex.map(lambda a: bytes_per_update(a[1][0], a[1][1], a[1][2], tag='by%d' % a[0]), enumerate(jobs)):
                res['bytes'].append(r); json.dump(res, open(out, 'w'), indent=1)
                print('%-6s %-15s %5.0f/s  %8.0f B/update' % (r['platform'], r['design'], r['rate'], r['bytes_per_update']), flush=True)
