"""Reference persistence mechanisms: 19 ways to keep a small, frequently updated record durable.

Every design has
  setup(st0)   create the store holding the initial state and make it fully durable (warm start)
  persist(st)  generator that yields after every system call (crash points)
  recover(d)   -> (n, status): n = event number of the recovered state; status 'ok', 'empty' (no usable state)
               or 'corrupt' (unparseable)
"""
import json
import os
import sqlite3

STATE, LOG, DB = 'state.json', 'log.jsonl', 'state.db'

# macOS has no fdatasync(2), so Python's os module lacks it; fsync is the nearest call there. Crash campaigns run
# on Linux (LazyFS, or the Docker image on macOS), where the real fdatasync is used.
_fdatasync = getattr(os, 'fdatasync', os.fsync)


def _fsync_dir(d):
    fd = os.open(d, os.O_RDONLY)
    os.fsync(fd); os.close(fd)


def _sync_file(p):
    fd = os.open(p, os.O_RDONLY)
    os.fsync(fd); os.close(fd)


class Overwrite:
    """Rewrite the state file in place (open O_TRUNC, write, [sync], close)."""
    def __init__(self, d, sync):            # sync: None | 'fsync' | 'fdatasync' | 'dsync'
        self.d, self.sync = d, sync

    def setup(self, st0):
        p = os.path.join(self.d, STATE)
        with open(p, 'w') as f:
            f.write(json.dumps(st0)); f.flush(); os.fsync(f.fileno())
        _fsync_dir(self.d)

    def nops(self):
        return 4 if self.sync in ('fsync', 'fdatasync') else 3

    def persist(self, st):
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | (os.O_DSYNC if self.sync == 'dsync' else 0)
        fd = os.open(os.path.join(self.d, STATE), flags, 0o644); yield
        os.write(fd, json.dumps(st).encode()); yield
        if self.sync == 'fsync':
            os.fsync(fd); yield
        elif self.sync == 'fdatasync':
            _fdatasync(fd); yield
        os.close(fd); yield

    @staticmethod
    def recover(d):
        p = os.path.join(d, STATE)
        if not os.path.exists(p) or os.path.getsize(p) == 0:
            return 0, 'empty'
        try:
            return json.loads(open(p).read())['n'], 'ok'
        except Exception:
            return 0, 'corrupt'


class Rename:
    """Write a temporary file, then rename it over the state file."""
    def __init__(self, d, mode):            # mode: 'none' | 'file' (fsync tmp) | 'full' (fsync tmp + dir)
        self.d, self.mode = d, mode

    setup = Overwrite.setup
    recover = staticmethod(Overwrite.recover)

    def nops(self):
        return {'none': 4, 'file': 5, 'full': 6}[self.mode]

    def persist(self, st):
        tmp = os.path.join(self.d, STATE + '.tmp')
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644); yield
        os.write(fd, json.dumps(st).encode()); yield
        if self.mode in ('file', 'full'):
            os.fsync(fd); yield
        os.close(fd); yield
        os.rename(tmp, os.path.join(self.d, STATE)); yield
        if self.mode == 'full':
            _fsync_dir(self.d); yield


class Log:
    """Append one JSON line per event; sync policy: every k events (k=0: never), fsync/fdatasync/O_DSYNC.
    With k > 1 an update is acknowledged before it is durable (periodic fsync): up to k-1 acknowledged updates can be
    lost. This is not group commit, which acknowledges an update only once its batch is durable. The counter starts
    at the durable point recovered at startup, so when crashes recur within k updates and nothing else writes the
    file back, the durable point does not advance."""
    def __init__(self, d, every, call='fsync'):
        self.d, self.every, self.call = d, every, call
        self.k = 0; self.fd = None

    def setup(self, st0):
        p = os.path.join(self.d, LOG)
        with open(p, 'w') as f:
            f.write(json.dumps(st0) + '\n'); f.flush(); os.fsync(f.fileno())
        _fsync_dir(self.d)

    def nops(self):
        return (1 if self.fd is None else 0) + 1 + (1 if self.every and self.call != 'dsync' and (self.k + 1) % self.every == 0 else 0)

    def persist(self, st):
        if self.fd is None:
            flags = os.O_WRONLY | os.O_APPEND | (os.O_DSYNC if self.call == 'dsync' else 0)
            self.fd = os.open(os.path.join(self.d, LOG), flags); yield
        os.write(self.fd, (json.dumps(st) + '\n').encode()); yield
        self.k += 1
        if self.every and self.call != 'dsync' and self.k % self.every == 0:
            (_fdatasync if self.call == 'fdatasync' else os.fsync)(self.fd); yield

    @staticmethod
    def recover(d):
        p = os.path.join(d, LOG)
        if not os.path.exists(p) or os.path.getsize(p) == 0:
            return 0, 'empty'
        n = None
        for ln in open(p, errors='replace').read().split('\n'):
            try:
                n = json.loads(ln)['n']
            except Exception:
                break
        return (n, 'ok') if n is not None else (0, 'corrupt')


class SQLite:
    """One transaction per event; journal mode DELETE or WAL; synchronous OFF, NORMAL or FULL."""
    def __init__(self, d, journal, sync):
        self.d, self.journal, self.sync = d, journal, sync
        self.c = None

    def _open(self):
        c = sqlite3.connect(os.path.join(self.d, DB), isolation_level=None)
        c.execute('PRAGMA journal_mode=%s' % self.journal)
        c.execute('PRAGMA synchronous=%s' % self.sync)
        return c

    def setup(self, st0):
        c = sqlite3.connect(os.path.join(self.d, DB), isolation_level=None)
        c.execute('PRAGMA journal_mode=%s' % self.journal)
        c.execute('PRAGMA synchronous=FULL')
        c.execute('CREATE TABLE s (id INTEGER PRIMARY KEY, n INTEGER, body TEXT)')
        c.execute('INSERT INTO s VALUES (1, ?, ?)', (st0['n'], json.dumps(st0)))
        if self.journal == 'WAL':
            c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        c.close()
        for f in os.listdir(self.d):
            if f.startswith('.fuse_hidden'):
                continue
            try:
                _sync_file(os.path.join(self.d, f))
            except FileNotFoundError:          # transient file removed between listing and sync
                pass
        _fsync_dir(self.d)

    def nops(self):
        return (1 if self.c is None else 0) + 1

    def persist(self, st):
        if self.c is None:
            self.c = self._open(); yield
        self.c.execute('BEGIN')
        self.c.execute('UPDATE s SET n=?, body=? WHERE id=1', (st['n'], json.dumps(st)))
        self.c.execute('COMMIT'); yield

    @staticmethod
    def recover(d):
        p = os.path.join(d, DB)
        if not os.path.exists(p) or os.path.getsize(p) == 0:
            return 0, 'empty'
        try:
            c = sqlite3.connect(p)
            r = c.execute('SELECT n FROM s WHERE id=1').fetchone()
            c.close()
            return (r[0], 'ok') if r else (0, 'empty')
        except sqlite3.OperationalError as e:
            return 0, 'empty' if 'no such table' in str(e) else 'corrupt'
        except Exception:
            return 0, 'corrupt'


SPEC = {
    'ow_none':       ('Overwrite, no sync',              lambda d: Overwrite(d, None)),
    'ow_fsync':      ('Overwrite + fsync',               lambda d: Overwrite(d, 'fsync')),
    'ow_fdatasync':  ('Overwrite + fdatasync',           lambda d: Overwrite(d, 'fdatasync')),
    'ow_dsync':      ('Overwrite, O_DSYNC',              lambda d: Overwrite(d, 'dsync')),
    'rn_none':       ('Rename, no sync',                 lambda d: Rename(d, 'none')),
    'rn_file':       ('Rename + fsync file',             lambda d: Rename(d, 'file')),
    'rn_full':       ('Rename + fsync file and dir',     lambda d: Rename(d, 'full')),
    'log_none':      ('Log, never synced',               lambda d: Log(d, 0)),
    'log_fsync1':    ('Log + fsync each',                lambda d: Log(d, 1)),
    'log_fdatasync1':('Log + fdatasync each',            lambda d: Log(d, 1, 'fdatasync')),
    'log_dsync':     ('Log, O_DSYNC',                    lambda d: Log(d, 1, 'dsync')),
    'log_g10':       ('Log, periodic fsync every 10',    lambda d: Log(d, 10)),
    'log_g100':      ('Log, periodic fsync every 100',   lambda d: Log(d, 100)),
    'sq_del_off':    ('SQLite rollback, sync OFF',       lambda d: SQLite(d, 'DELETE', 'OFF')),
    'sq_del_normal': ('SQLite rollback, sync NORMAL',    lambda d: SQLite(d, 'DELETE', 'NORMAL')),
    'sq_del_full':   ('SQLite rollback, sync FULL',      lambda d: SQLite(d, 'DELETE', 'FULL')),
    'sq_wal_off':    ('SQLite WAL, sync OFF',            lambda d: SQLite(d, 'WAL', 'OFF')),
    'sq_wal_normal': ('SQLite WAL, sync NORMAL',         lambda d: SQLite(d, 'WAL', 'NORMAL')),
    'sq_wal_full':   ('SQLite WAL, sync FULL',           lambda d: SQLite(d, 'WAL', 'FULL')),
}
DESIGNS = list(SPEC)
NAME = {k: v[0] for k, v in SPEC.items()}


def make(name, d):
    return SPEC[name][1](d)


# ---------------- full-state recovery (used by the end-to-end advisor) ----------------
def load_state(name, d):
    """Return the recovered state dict, or None if no usable state."""
    cls = type(make(name, d))
    if cls in (Overwrite, Rename):
        p = os.path.join(d, STATE)
        try:
            return json.loads(open(p).read()) if os.path.exists(p) and os.path.getsize(p) else None
        except Exception:
            return None
    if cls is Log:
        p = os.path.join(d, LOG); st = None
        if not os.path.exists(p):
            return None
        for ln in open(p, errors='replace').read().split('\n'):
            try:
                st = json.loads(ln)
            except Exception:
                break
        return st
    p = os.path.join(d, DB)
    if not os.path.exists(p) or not os.path.getsize(p):
        return None
    try:
        c = sqlite3.connect(p); r = c.execute('SELECT body FROM s WHERE id=1').fetchone(); c.close()
        return json.loads(r[0]) if r else None
    except Exception:
        return None
