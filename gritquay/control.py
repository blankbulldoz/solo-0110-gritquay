from contextlib import contextmanager
import json
import sqlite3
import time

from gritquay.config import BAYS, control_path
from gritquay.faults import Rejection

SCHEMA = '''
CREATE TABLE IF NOT EXISTS route (
    bay TEXT PRIMARY KEY, site TEXT NOT NULL, generation INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS pace (
    bay TEXT PRIMARY KEY, revision INTEGER NOT NULL, paused INTEGER NOT NULL,
    batch INTEGER NOT NULL, period_ms INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, bay TEXT NOT NULL, kind TEXT NOT NULL,
    at_ns INTEGER NOT NULL, detail TEXT NOT NULL
);
'''


class Control:
    @contextmanager
    def db(self, *, readonly=False):
        path = f'file:{control_path()}?mode=ro' if readonly else control_path()
        conn = sqlite3.connect(path, uri=readonly, timeout=2)
        try:
            conn.row_factory = sqlite3.Row
            with conn:
                yield conn
        finally:
            conn.close()

    def setup(self):
        with self.db() as db:
            db.executescript(SCHEMA)
            db.executemany('INSERT OR IGNORE INTO route VALUES (?, ?, 1)',
                           [(bay, 'north') for bay in BAYS])
            db.executemany('INSERT OR IGNORE INTO pace VALUES (?, 1, 0, 24, 25)',
                           [(bay,) for bay in BAYS])

    def route(self, bay):
        with self.db(readonly=True) as db:
            return dict(db.execute('SELECT * FROM route WHERE bay=?', (bay,)).fetchone())

    def pace(self, bay):
        with self.db(readonly=True) as db:
            row = dict(db.execute('SELECT * FROM pace WHERE bay=?', (bay,)).fetchone())
            return dict(row, paused=bool(row['paused']))

    def move(self, bay, before, target, head):
        with self.db() as db:
            db.execute('UPDATE route SET site=?, generation=generation+1 WHERE bay=?', (target, bay))
            after = dict(bay=bay, site=target, generation=before['generation'] + 1)
            at_ns = self.record(db, bay, 'handover', {'before': before, 'after': after, 'head': head})
        return dict(after, previous=before['site'], head=head, at_ns=at_ns)

    def tune(self, bay, expected, *, paused, batch, period_ms):
        with self.db() as db:
            updated = db.execute('UPDATE pace SET revision=revision+1, paused=?, batch=?, period_ms=? '
                                 'WHERE bay=? AND revision=?', (paused, batch, period_ms, bay, expected))
            if updated.rowcount != 1:
                raise Rejection(409, 'stale_pace')
            state = dict(bay=bay, revision=expected + 1, paused=paused, batch=batch, period_ms=period_ms)
            at_ns = self.record(db, bay, 'pace', state)
        return dict(state, at_ns=at_ns)

    @staticmethod
    def record(db, bay, kind, detail):
        at_ns = time.time_ns()
        db.execute('INSERT INTO history (bay, kind, at_ns, detail) VALUES (?, ?, ?, ?)',
                   (bay, kind, at_ns, json.dumps(detail)))
        return at_ns

    def history(self, bay, after):
        with self.db(readonly=True) as db:
            rows = db.execute('SELECT * FROM history WHERE bay=? AND id>? ORDER BY id LIMIT 100',
                              (bay, after)).fetchall()
            return [dict(row, detail=json.loads(row['detail'])) for row in rows]
