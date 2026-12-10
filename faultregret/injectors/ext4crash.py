"""Injector plug-in: power loss on a real ext4 file system with default mount options (block-level snapshot).

Each trial copies a pre-formatted image, attaches it to a loop device and mounts it with
the kernel's defaults (data=ordered, auto_da_alloc, 5 s journal commit, 30 s dirty-page expiry). The design's
workload persists one update every 1/rate seconds in a child process. At a uniformly drawn crash time the child is
stopped, and the loop device's backing image is cloned atomically (reflink): the clone holds exactly the blocks the device has accepted,
so pages still dirty in the page cache, and an uncommitted journal transaction, are lost, as at a power cut. The
copy is attached to a second loop device and mounted (the journal is replayed, as after a reboot), and the design's
recovery procedure reads it. This is the prefix-of-the-block-stream crash model of CrashMonkey, taken at one instant
instead of recorded and replayed, and it inherits the kernel's real writeback and journalling behaviour.

Not modelled: a volatile disk cache that ignores flushes, partially written sectors, and fsync failures.
Rows use the same format as the LazyFS campaign, with `model` = 'ext4@<rate>'.
"""
import json
import mmap
import os
import random
import shutil
import signal
import struct
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

from .designs2 import make as make2

IMG_MB = 24
# platform -> (mkfs command, image size in MB, mount options); defaults unless named
PLATFORMS = {
    'ext4':             (['mkfs.ext4', '-q', '-F'], 24, None),
    'ext4-noautoalloc': (['mkfs.ext4', '-q', '-F'], 24, 'noauto_da_alloc'),
    'ext4-writeback':   (['mkfs.ext4', '-q', '-F'], 24, 'data=writeback'),
    'xfs':              (['mkfs.xfs', '-q', '-f'], 320, 'nouuid'),        # nouuid: copies share the template's UUID
    'btrfs':            (['mkfs.btrfs', '-q', '-f'], 128, None),
}


def _sh(*a):
    return subprocess.run(a, check=True, capture_output=True, text=True).stdout.strip()


def _copy(src, dst):
    _sh('cp', '--sparse=always', src, dst)


def _snapshot(src, dst):
    """Atomic point-in-time copy of a live loop device's backing file. A reflink clone takes the file's I/O lock and
    flushes its dirty pages first, so it holds exactly the writes the loop device had completed and none it had
    not; a plain copy would read blocks at different times and could combine a newer journal commit with older
    data, a state no power cut produces. The work directory must be on a file system with reflink (XFS, Btrfs)."""
    _sh('cp', '--reflink=always', src, dst)


def template(path, platform='ext4'):
    if not os.path.exists(path):
        mk, mb, _ = PLATFORMS[platform]
        _sh('truncate', '-s', '%dM' % mb, path)
        _sh(*(mk + [path]))
    return path


def _state(n):
    return dict(n=n, stock=1000 - n, sales_today=n % 30, history=[30] * 7)


def _child(design, d, rate, shm, warm):
    ds = make2(design, d)
    n = 0
    t0 = time.monotonic()
    while True:
        n += 1
        for _ in ds.persist(_state(n)):
            pass
        shm.seek(0); shm.write(struct.pack('qd', n, time.monotonic()))   # n acknowledged
        nxt = t0 + n / rate
        dt = nxt - time.monotonic()
        if dt > 0:
            time.sleep(dt)


def _peek(rd, limit=64):
    """What the recovered store directory holds after the power cut: each file's size and first bytes."""
    out = []
    if not os.path.isdir(rd):
        return out
    for name in sorted(os.listdir(rd)):
        p = os.path.join(rd, name)
        try:
            size = os.path.getsize(p)
            with open(p, 'rb') as f:
                head = f.read(limit)
        except OSError:
            continue
        out.append(dict(name=name, size=size, head=head.decode('utf-8', 'replace')))
    return out


def _wait_and_cut(pid, shm, crash_at, t_start, hook, say, img, snap):
    """Let the workload run until crash_at, freeze it and take the atomic snapshot: the power cut. Returns the number
    of updates acknowledged when it was frozen."""
    if hook is None:
        time.sleep(max(0.0, crash_at - (time.monotonic() - t_start)))
    else:                                              # same wait, reporting the updates acknowledged so far
        while True:
            left = crash_at - (time.monotonic() - t_start)
            if left <= 0:
                break
            time.sleep(min(0.5, left))
            shm.seek(0); a, _ = struct.unpack('qd', shm.read(16))
            say('running', dict(acked=int(a), t=round(time.monotonic() - t_start, 1)))
    os.kill(pid, signal.SIGSTOP)
    shm.seek(0); acked, t_ack = struct.unpack('qd', shm.read(16))
    say('stopped', dict(acked=int(acked), t=round(time.monotonic() - t_start, 1)))
    _snapshot(img, snap)                               # the power cut: what the device holds now
    say('snapshot', dict(bytes=os.path.getsize(snap)))
    return acked


def _release_stale(*paths):
    """Detach loop devices (and unmount their mount points) still backed by these image paths, left behind by an
    interrupted trial; mkfs.btrfs refuses an image a loop device still names."""
    try:
        listing = subprocess.run(['losetup', '-l', '-n', '-O', 'NAME,BACK-FILE'], capture_output=True, text=True).stdout
    except OSError:
        return
    for line in listing.splitlines():
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        dev, back = parts[0], parts[1].replace('(deleted)', '').strip()
        if back in paths:
            tgt = subprocess.run(['findmnt', '-n', '-o', 'TARGET', '-S', dev], capture_output=True, text=True).stdout
            for t in tgt.split():
                subprocess.run(['umount', '-l', t], capture_output=True)
            subprocess.run(['losetup', '-d', dev], capture_output=True)


def crash_once(work, tmpl, design, rate, crash_at, k, platform='ext4', hook=None, peek=False):
    """One power loss. `hook(stage, info)`, if given, reports progress for a live demonstration; `peek` adds what
    the recovered store directory holds. Without them the trial is exactly the one the paper's campaigns ran."""
    def say(stage, info):                              # a display hook must never break a trial
        if hook is not None:
            try:
                hook(stage, info)
            except Exception:
                pass
    img, snap = os.path.join(work, 'live%s.img' % k), os.path.join(work, 'snap%s.img' % k)
    mnt, rmnt = os.path.join(work, 'm%s' % k), os.path.join(work, 'r%s' % k)
    os.makedirs(mnt, exist_ok=True); os.makedirs(rmnt, exist_ok=True)
    _release_stale(img, snap)
    for p in (img, snap):
        if os.path.exists(p):
            os.remove(p)
    if platform == 'btrfs':                            # fresh file system per trial: btrfs tracks devices by fsid
        _sh('truncate', '-s', '%dM' % PLATFORMS[platform][1], img); _sh(*(PLATFORMS[platform][0] + [img]))
    else:
        _sh('cp', '--reflink=always', tmpl, img)
    opts = PLATFORMS[platform][2]
    loop = _sh('losetup', '-f', '--show', img)
    _sh(*(['mount'] + (['-o', opts] if opts else []) + [loop, mnt]))
    d = os.path.join(mnt, 'store'); os.makedirs(d)
    make2(design, d).setup(_state(0))                  # warm start: store exists and is durable
    fd = os.open(d, os.O_RDONLY); os.fsync(fd); os.close(fd)
    say('mounted', dict(platform=platform, options=opts or 'defaults', crash_at=round(crash_at, 1)))
    shm = mmap.mmap(-1, 16)
    pid = os.fork()
    if pid == 0:
        try:
            _child(design, d, rate, shm, 0)
        finally:
            os._exit(0)
    t_start = time.monotonic()
    try:
        acked = _wait_and_cut(pid, shm, crash_at, t_start, hook, say, img, snap)
    except BaseException:                              # leave nothing running or mounted behind
        try:
            os.kill(pid, signal.SIGKILL); os.waitpid(pid, 0)
        except OSError:
            pass
        subprocess.run(['umount', '-l', mnt]); subprocess.run(['losetup', '-d', loop])
        for p in (img, snap):
            if os.path.exists(p):
                os.remove(p)
        raise
    os.kill(pid, signal.SIGKILL); os.waitpid(pid, 0)
    if platform == 'btrfs':                            # the copy has the live device's fsid: retire the live one first
        subprocess.run(['umount', mnt]); subprocess.run(['losetup', '-d', loop])
        for _ in range(50):
            if loop not in _sh('losetup', '-a'):
                break
            time.sleep(0.1)
        subprocess.run(['btrfs', 'device', 'scan', '--forget'], capture_output=True)
    else:
        subprocess.run(['umount', '-l', mnt]); subprocess.run(['losetup', '-d', loop])
    rloop = _sh('losetup', '-f', '--show', snap)
    status, n, seen = 'empty', 0, None
    try:
        _sh(*(['mount'] + (['-o', opts] if opts else []) + [rloop, rmnt]))   # journal replay, as after a reboot
        say('remounted', dict())
        rd = os.path.join(rmnt, 'store')
        if peek:
            seen = _peek(rd)
        n, status = type(make2(design, rd)).recover(rd) if os.path.isdir(rd) else (0, 'empty')
    except subprocess.CalledProcessError:
        status = 'corrupt'
    finally:
        subprocess.run(['umount', '-l', rmnt]); subprocess.run(['losetup', '-d', rloop])
        for p in (img, snap):
            try:
                os.remove(p)
            except OSError:
                pass
    issued = int(crash_at * rate) + 1                  # events started by the crash time (the next may be in flight)
    row = dict(design=design, model='%s@%g' % (platform, rate), platform=platform, rate=rate, crash_at=round(crash_at, 3), acked=int(acked),
                stop_event=int(max(acked, min(issued, acked + 1))), recovered=int(n), status=status,
                lost=(int(acked) - int(n)) if status == 'ok' else None,
                lost_seconds=round((int(acked) - int(n)) / rate, 3) if status == 'ok' else None,
                rolled_back_to_start=(status == 'ok' and n == 0))
    if peek:
        row['files'] = seen or []
    say('recovered', row)
    return row


def campaign(out, designs, rates, trials=16, window=(40.0, 100.0), parallel=16, seed=2028, work='/mnt/rl/e4work', log=print,
             platform='ext4'):
    os.makedirs(work, exist_ok=True)
    tmpl = template(os.path.join(work, 'template-%s.img' % platform), platform)
    rng = random.Random(seed)
    jobs = [(des, r, rng.uniform(*window)) for r in rates for des in designs for _ in range(trials)]
    res = json.load(open(out)) if os.path.exists(out) else []
    done = {(x['design'], x['rate'], x['crash_at']) for x in res if x.get('platform', 'ext4') == platform}
    jobs = [j for j in jobs if (j[0], j[1], round(j[2], 3)) not in done]
    t0 = time.time()
    with ThreadPoolExecutor(parallel) as ex:
        futs = [ex.submit(crash_once, work, tmpl, des, r, c, '%s-%d' % (platform, i), platform) for i, (des, r, c) in enumerate(jobs)]
        for i, f in enumerate(futs):
            res.append(f.result())
            if (i + 1) % 20 == 0 or i + 1 == len(futs):
                json.dump(res, open(out, 'w'))
                log('%d/%d trials, %.0f s' % (i + 1, len(futs), time.time() - t0))
    json.dump(res, open(out, 'w'))
    return res
