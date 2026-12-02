"""Persistent breadth-first frontier, stored transactionally in SQLite."""

import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone


class CrawlQueue:
    """One row per source; pending rows are retained until indexing and discovery finish."""

    def __init__(self, kb):
        self.kb = kb
        self.path = kb.root / 'crawl_queue.sqlite3'
        # Serialize one-time import with other docmem queue operations.
        with kb.writing(), self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
            db.execute('''CREATE TABLE IF NOT EXISTS sources (
                key TEXT PRIMARY KEY, kind TEXT NOT NULL, source TEXT NOT NULL,
                depth INTEGER NOT NULL, sequence INTEGER NOT NULL, status TEXT NOT NULL,
                error TEXT NOT NULL)''')
            initialized = db.execute("SELECT value FROM meta WHERE key = 'initialized'").fetchone()
            if not initialized:
                if 'crawl_queue' in kb._db.table_names(limit=None):
                    rows = kb._rows(kb._db.open_table('crawl_queue'))
                    db.executemany('INSERT INTO sources VALUES (:key,:kind,:source,:depth,:sequence,:status,:error)', rows)
                db.execute("INSERT INTO meta VALUES ('initialized', '1')")

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def rows(self):
        with self._connect() as db:
            return [dict(row) for row in db.execute('SELECT * FROM sources ORDER BY sequence')]

    def enqueue(self, key, kind, source, depth):
        return bool(self.enqueue_many([(key, kind, source)], depth))

    def enqueue_many(self, sources, depth):
        sources = list(sources)
        if depth < 0 or any(not key or not kind or not source for key, kind, source in sources):
            raise ValueError('crawl source, kind, key and non-negative depth are required')
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            sequence = db.execute('SELECT COALESCE(MAX(sequence), -1) + 1 FROM sources').fetchone()[0]
            added = 0
            for key, kind, source in sources:
                result = db.execute('INSERT OR IGNORE INTO sources VALUES (?, ?, ?, ?, ?, ?, ?)',
                                    (key, kind, source, depth, sequence, 'pending', ''))
                if result.rowcount:
                    sequence += 1
                    added += 1
            return added

    def next(self):
        with self._connect() as db:
            row = db.execute("SELECT * FROM sources WHERE status = 'pending' ORDER BY sequence LIMIT 1").fetchone()
            return dict(row) if row else None

    def add_heads(self, sources):
        sources = list(dict.fromkeys(sources))
        if any(not key or not kind or not source for key, kind, source in sources):
            raise ValueError('crawl source, kind and key are required')
        if len({key for key, _, _ in sources}) != len(sources):
            raise ValueError('conflicting sources for the same crawl key')
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            start = db.execute('SELECT COALESCE(MIN(sequence), 0) FROM sources').fetchone()[0] - len(sources)
            for i, (key, kind, source) in enumerate(sources):
                old = db.execute('SELECT kind FROM sources WHERE key = ?', (key,)).fetchone()
                if old and old['kind'] != kind:
                    raise ValueError(f'crawl key {key!r} has a different source type')
                db.execute('''INSERT INTO sources VALUES (?, ?, ?, 0, ?, 'pending', '')
                    ON CONFLICT(key) DO UPDATE SET source=excluded.source, depth=0,
                    sequence=excluded.sequence, status='pending', error='' ''',
                    (key, kind, source, start + i))

    def reset_to_heads(self, sources):
        """Replace the frontier with the explicitly requested roots, atomically."""
        sources = list(dict.fromkeys(sources))
        if any(not key or not kind or not source for key, kind, source in sources):
            raise ValueError('crawl source, kind and key are required')
        if len({key for key, _, _ in sources}) != len(sources):
            raise ValueError('conflicting sources for the same crawl key')
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DELETE FROM sources')
            db.executemany('INSERT INTO sources VALUES (?, ?, ?, 0, ?, ?, ?)',
                           [(key, kind, source, i, 'pending', '')
                            for i, (key, kind, source) in enumerate(sources)])

    def update(self, key, status, error=''):
        if status not in ('pending', 'done', 'failed'):
            raise ValueError(f'unknown crawl status {status!r}')
        if status == 'failed' and not error:
            raise ValueError('failed sources require an error')
        with self._connect() as db:
            result = db.execute('UPDATE sources SET status = ?, error = ? WHERE key = ?', (status, error, key))
            if not result.rowcount:
                raise KeyError(key)

    def complete(self, key, *, title, revision, discovered):
        if discovered < 0:
            raise ValueError('discovered must be non-negative')
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM sources WHERE key = ?', (key,)).fetchone()
            if row is None:
                raise KeyError(key)
            db.execute("UPDATE sources SET status = 'done', error = '' WHERE key = ?", (key,))
            if row['status'] != 'done':
                db.execute("""INSERT INTO meta VALUES ('completed', '1') ON CONFLICT(key)
                    DO UPDATE SET value = CAST(value AS INTEGER) + 1""")
        event = {'time': datetime.now(timezone.utc).isoformat(), 'event': 'indexed',
                 'kind': row['kind'], 'source': row['source'], 'title': title,
                 'revision': revision, 'depth': row['depth'], 'discovered': discovered}
        try:
            with (self.kb.root / 'crawl.log').open('a', encoding='utf-8') as out:
                out.write(json.dumps(event, ensure_ascii=False) + '\n')
        except OSError:
            logging.getLogger(__name__).warning('could not write crawl log', exc_info=True)

    def maintenance_due(self, interval):
        with self._connect() as db:
            data = dict(db.execute("SELECT key, value FROM meta WHERE key IN ('completed', 'compacted')"))
            completed = int(data.get('completed', 0))
            return completed if completed - int(data.get('compacted', 0)) >= interval else None

    def maintenance_done(self, completed):
        with self._connect() as db:
            db.execute("""INSERT INTO meta VALUES ('compacted', ?) ON CONFLICT(key)
                DO UPDATE SET value=excluded.value""", (str(completed),))

    def revisit_all(self):
        with self._connect() as db:
            db.execute("UPDATE sources SET status = 'pending', error = ''")

    def retry_failed(self):
        with self._connect() as db:
            db.execute("UPDATE sources SET status = 'pending', error = '' WHERE status = 'failed'")

    def revisit_done(self):
        with self._connect() as db:
            db.execute("UPDATE sources SET status = 'pending', error = '' WHERE status = 'done'")
