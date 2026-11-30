"""Probe LazyFS: which operations reach the backing file system immediately, and what survives a power loss."""
import os, time, json, sys
M, R, FIFO = '/tmp/lfs.mnt', '/tmp/lfs.root', '/tmp/faults.fifo'
def cmd(c, s=0.2):
    with open(FIFO, 'w') as f: f.write(c + '\n')
    time.sleep(s)
def fsync_path(p):
    fd = os.open(p, os.O_RDONLY); os.fsync(fd); os.close(fd)
def fresh(name):
    d = os.path.join(M, name); os.makedirs(d, exist_ok=True)
    p = os.path.join(d, 'state')
    with open(p, 'w') as f: f.write('OLD'); f.flush(); os.fsync(f.fileno())
    fsync_path(d); cmd('lazyfs::cache-checkpoint')
    return d, p
def view(d):
    out = {}
    for base in (d, d.replace(M, R)):
        tag = 'mount' if base == d else 'backing'
        out[tag] = {f: open(os.path.join(base, f)).read() for f in sorted(os.listdir(base))}
    return out
res = {}
# 1. rename without sync, then power loss
d, p = fresh('t1'); t = p + '.tmp'
with open(t, 'w') as f: f.write('NEW')
os.rename(t, p); res['rename_nosync:before_crash'] = view(d)
cmd('lazyfs::clear-cache'); res['rename_nosync:after_crash'] = view(d)
# 2. rename without sync, writeback checkpoint, then power loss
d, p = fresh('t2'); t = p + '.tmp'
with open(t, 'w') as f: f.write('NEW')
os.rename(t, p); cmd('lazyfs::cache-checkpoint'); cmd('lazyfs::clear-cache'); res['rename_nosync+checkpoint:after_crash'] = view(d)
# 3. writeback checkpoint between write and rename
d, p = fresh('t3'); t = p + '.tmp'
with open(t, 'w') as f: f.write('NEW')
cmd('lazyfs::cache-checkpoint'); os.rename(t, p); cmd('lazyfs::clear-cache'); res['write,checkpoint,rename:after_crash'] = view(d)
# 4. overwrite with O_TRUNC, no sync
d, p = fresh('t4')
with open(p, 'w') as f: f.write('NEW')
res['overwrite_nosync:before_crash'] = view(d)
cmd('lazyfs::clear-cache'); res['overwrite_nosync:after_crash'] = view(d)
# 5. fsync tmp, rename, no dir fsync
d, p = fresh('t5'); t = p + '.tmp'
with open(t, 'w') as f: f.write('NEW'); f.flush(); os.fsync(f.fileno())
os.rename(t, p); cmd('lazyfs::clear-cache'); res['fsync_tmp,rename:after_crash'] = view(d)
json.dump(res, open(sys.argv[1], 'w'), indent=1)
for k, v in res.items(): print(k, v)
