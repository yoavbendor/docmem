"""Private disk source cache with a SQLite LRU index and a process-local RAM index."""

import os
import sqlite3
import time
import uuid
from collections import OrderedDict
from pathlib import Path

from filelock import FileLock

DEFAULT_MAX_MRU_SIZE = 5_000_000_000


class SourceCache:
    def __init__(self, root: Path, max_size: int):
        if max_size <= 0:
            raise ValueError('MAX_MRU_SIZE must be a positive number of bytes')
        self.root, self.max_size = Path(root), max_size
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.root.stat().st_mode & 0o077:
            raise ValueError(f'cache directory must be private (chmod 700): {self.root}')
        self.lock = FileLock(str(self.root / '.lock'))
        self.path = self.root / 'index.sqlite3'
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(fd)
        self.index = OrderedDict()
        with self.lock, self._db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS entries (key TEXT PRIMARY KEY, version TEXT NOT NULL, '
                       'filename TEXT NOT NULL, size INTEGER NOT NULL, touched INTEGER NOT NULL)')
            db.commit()
            self._reload(db)
            known = {item[1] for item in self.index.values()}
            for path in self.root.glob('*.data'):
                if path.name not in known:
                    path.unlink()
            while self.disk_bytes() > self.max_size and self.index:
                victim, (_, filename, _) = self.index.popitem(last=False)
                db.execute('DELETE FROM entries WHERE key=?', (victim,))
                (self.root / filename).unlink(missing_ok=True)
            db.commit()
            self._reload(db)
            if self.disk_bytes() > self.max_size:
                raise ValueError('MAX_MRU_SIZE is too small for cache metadata')

    def _db(self):
        db = sqlite3.connect(self.path, timeout=30)
        os.chmod(self.path, 0o600)
        return db

    def _reload(self, db):
        self.index = OrderedDict((r[0], (r[1], r[2], r[3])) for r in db.execute(
            'SELECT key, version, filename, size FROM entries ORDER BY touched, key'))

    def disk_bytes(self):
        root_stat = self.root.stat()
        return max(root_stat.st_size, root_stat.st_blocks * 512) + sum(
            max(p.stat().st_size, p.stat().st_blocks * 512)
            for p in self.root.iterdir() if p.is_file())

    def stats(self):
        with self.lock, self._db() as db:
            self._reload(db)
            return {'path': str(self.root), 'entries': len(self.index), 'disk_bytes': self.disk_bytes(),
                    'max_bytes': self.max_size}

    def get(self, key: str, version: str):
        with self.lock, self._db() as db:
            self._reload(db)
            row = self.index.get(key)
            if not row or row[0] != version:
                return None
            path = self.root / row[1]
            try:
                data = path.read_bytes()
            except FileNotFoundError:
                db.execute('DELETE FROM entries WHERE key=?', (key,))
                self._reload(db)
                return None
            if len(data) != row[2]:
                raise ValueError('cached source has an unexpected size')
            db.execute('UPDATE entries SET touched=? WHERE key=?', (time.time_ns(), key))
            self._reload(db)
            return data

    def put(self, key: str, version: str, data: bytes):
        if not key or not version:
            raise ValueError('cache key and upstream version are required')
        with self.lock, self._db() as db:
            self._reload(db)
            if len(data) > self.max_size:
                return False
            old = self.index.get(key)
            filename = uuid.uuid4().hex + '.data'
            path = self.root / filename
            block = os.statvfs(self.root).f_frsize or 1
            allocation = ((len(data) + block - 1) // block) * block
            # Make room before allocating the new file. The actual disk usage,
            # including SQLite metadata and filesystem blocks, is checked below.
            while self.disk_bytes() + allocation > self.max_size and self.index:
                victim, (_, old_name, _) = self.index.popitem(last=False)
                db.execute('DELETE FROM entries WHERE key=?', (victim,))
                (self.root / old_name).unlink(missing_ok=True)
            if self.disk_bytes() + allocation > self.max_size:
                return False
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            try:
                with os.fdopen(fd, 'wb') as f:
                    f.write(data)
                if old and old[1] != filename:
                    (self.root / old[1]).unlink(missing_ok=True)
                db.execute('INSERT OR REPLACE INTO entries VALUES (?, ?, ?, ?, ?)',
                           (key, version, filename, len(data), time.time_ns()))
                db.commit()
                self._reload(db)
                while self.disk_bytes() > self.max_size and self.index:
                    victim, (_, old_name, _) = self.index.popitem(last=False)
                    db.execute('DELETE FROM entries WHERE key=?', (victim,))
                    (self.root / old_name).unlink(missing_ok=True)
                db.commit()
                self._reload(db)
                return key in self.index
            except BaseException:
                path.unlink(missing_ok=True)
                raise


def main(argv=None):
    import argparse
    import json
    from . import sources

    parser = argparse.ArgumentParser(prog='docmem cache')
    parser.add_argument('--db', required=True, type=Path)
    args = parser.parse_args(argv)
    sources.enable_disk_cache(args.db)
    print(json.dumps(sources._disk_cache.stats(), indent=2))
