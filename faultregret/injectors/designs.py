"""Persistence designs for the reorder advisor's state store.

Each design persists the advisor's state after every sale event. `persist` is a generator
that yields after every system call, so a crash can be injected at any operation boundary.
`recover` reads the directory after a crash and returns (n_events, status), where status is
'ok' (state loaded) or 'corrupt' (nothing usable could be loaded).
"""
import json
import os
import sqlite3

STATE = 'state.json'


def _fsync_dir(d):
    fd = os.open(d, os.O_RDONLY)
    os.fsync(fd)
    os.close(fd)


class Overwrite:
    """Rewrite the state file in place; optionally fsync."""
    def __init__(self, d, fsync):
        self.d, self.fsync = d, fsync
        self.name = 'Overwrite + fsync' if fsync else 'Overwrite, no fsync'
        self.counts = dict(fsync=0, writes=0)

    def nops(self, n):
        return 4 if self.fsync else 3

    def persist(self, st):
        b = json.dumps(st).encode()
        fd = os.open(os.path.join(self.d, STATE), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644); yield
        os.write(fd, b); self.counts['writes'] += 1; yield
        if self.fsync:
            os.fsync(fd); self.counts['fsync'] += 1; yield
        os.close(fd); yield

    @staticmethod
    def recover(d):
        p = os.path.join(d, STATE)
        if not os.path.exists(p) or os.path.getsize(p) == 0:
            return 0, 'empty'
        try:
            st = json.loads(open(p).read())
            return st['n'], 'ok'
        except Exception:
            return 0, 'corrupt'


class AtomicReplace:
    """Write a temporary file, then rename it over the state file."""
    def __init__(self, d, fsync):
        self.d, self.fsync = d, fsync
        self.name = 'Atomic rename + fsync' if fsync else 'Atomic rename, no fsync'
        self.counts = dict(fsync=0, writes=0)

    def nops(self, n):
        return 6 if self.fsync else 4

    def persist(self, st):
        b = json.dumps(st).encode()
        tmp = os.path.join(self.d, STATE + '.tmp')
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644); yield
        os.write(fd, b); self.counts['writes'] += 1; yield
        if self.fsync:
            os.fsync(fd); self.counts['fsync'] += 1; yield
        os.close(fd); yield
        os.rename(tmp, os.path.join(self.d, STATE)); yield
        if self.fsync:
            _fsync_dir(self.d); self.counts['fsync'] += 1; yield

    recover = Overwrite.recover


class AppendLog:
    """Append one JSON line per event; fsync every `every` events (group commit)."""
    def __init__(self, d, every):
        self.d, self.every = d, every
        self.name = 'Append log, fsync each' if every == 1 else 'Append log, fsync every %d' % every
        self.k = 0
        self.fd = None
        self.counts = dict(fsync=0, writes=0)

    def nops(self, n):
        return (1 if self.fd is None else 0) + 1 + (1 if (self.k + 1) % self.every == 0 else 0)

    def persist(self, st):
        if self.fd is None:
            self.fd = os.open(os.path.join(self.d, 'log.jsonl'), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644); yield
        os.write(self.fd, (json.dumps(st) + '\n').encode()); self.counts['writes'] += 1; yield
        self.k += 1
        if self.k % self.every == 0:
            os.fsync(self.fd); self.counts['fsync'] += 1; yield

    @staticmethod
    def recover(d):
        p = os.path.join(d, 'log.jsonl')
        if not os.path.exists(p) or os.path.getsize(p) == 0:
            return 0, 'empty'
        try:
            lines = open(p).read().split('\n')
        except Exception:
            return 0, 'corrupt'
        n = None
        for ln in lines:
            try:
                n = json.loads(ln)['n']
            except Exception:
                break
        return (n, 'ok') if n is not None else (0, 'corrupt')


class SQLite:
    """One transaction per event in SQLite."""
    def __init__(self, d, mode):
        self.d, self.mode = d, mode
        self.name = {'wal_normal': 'SQLite WAL, sync NORMAL', 'wal_full': 'SQLite WAL, sync FULL', 'delete_off': 'SQLite journal, sync OFF'}[mode]
        self.c = None
        self.counts = dict(fsync=0, writes=0)

    def nops(self, n):
        return (1 if self.c is None else 0) + 1

    def persist(self, st):
        if self.c is None:
            self.c = sqlite3.connect(os.path.join(self.d, 'state.db'), isolation_level=None)
            if self.mode.startswith('wal'):
                self.c.execute('PRAGMA journal_mode=WAL')
                self.c.execute('PRAGMA synchronous=%s' % ('NORMAL' if self.mode == 'wal_normal' else 'FULL'))
            else:
                self.c.execute('PRAGMA journal_mode=DELETE')
                self.c.execute('PRAGMA synchronous=OFF')
            self.c.execute('CREATE TABLE IF NOT EXISTS s (id INTEGER PRIMARY KEY, n INTEGER, body TEXT)')
            yield
        self.c.execute('BEGIN')
        self.c.execute('INSERT OR REPLACE INTO s VALUES (1, ?, ?)', (st['n'], json.dumps(st)))
        self.c.execute('COMMIT'); self.counts['writes'] += 1; yield

    @staticmethod
    def recover(d):
        p = os.path.join(d, 'state.db')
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


def make(name, d):
    return {
        'overwrite_nofsync': lambda: Overwrite(d, False),
        'overwrite_fsync': lambda: Overwrite(d, True),
        'rename_nofsync': lambda: AtomicReplace(d, False),
        'rename_fsync': lambda: AtomicReplace(d, True),
        'log_fsync1': lambda: AppendLog(d, 1),
        'log_fsync10': lambda: AppendLog(d, 10),
        'sqlite_wal_normal': lambda: SQLite(d, 'wal_normal'),
        'sqlite_wal_full': lambda: SQLite(d, 'wal_full'),
        'sqlite_off': lambda: SQLite(d, 'delete_off'),
    }[name]()


DESIGNS = ['overwrite_nofsync', 'overwrite_fsync', 'rename_nofsync', 'rename_fsync', 'log_fsync1', 'log_fsync10',
           'sqlite_off', 'sqlite_wal_normal', 'sqlite_wal_full']
