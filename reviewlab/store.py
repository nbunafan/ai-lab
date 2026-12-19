"""Versioned decisions for a group of mistakes, e.g. sad -> neutral for one model."""
import sqlite3
from contextlib import closing
from pathlib import Path

STATES = ("todo", "reviewing", "done")


class StaleVersion(Exception):
    """Another reviewer saved a different version."""


class Reviews:
    def __init__(self, filename, dataset):
        self.file = Path(filename)
        self.dataset = dataset
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.file)) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS reviews(
                model TEXT, actual INTEGER, predicted INTEGER,
                state TEXT NOT NULL CHECK(state IN ('todo','reviewing','done')),
                note TEXT NOT NULL, version INTEGER NOT NULL,
                PRIMARY KEY(model,actual,predicted))""")

    def all(self):
        with closing(sqlite3.connect(self.file)) as db:
            db.row_factory = sqlite3.Row
            return [dict(r) for r in db.execute("SELECT * FROM reviews ORDER BY model,actual,predicted")]

    def save(self, payload):
        keys = {"model", "actual", "predicted", "state", "note", "version"}
        if not isinstance(payload, dict) or set(payload) != keys:
            raise ValueError("Invalid review fields")
        m, i, j = payload["model"], payload["actual"], payload["predicted"]
        v, note = payload["version"], payload["note"]
        if (not isinstance(m, str) or m not in self.dataset.models
                or any(type(k) is not int or not 0 <= k < 7 for k in (i, j))
                or i == j or not self.dataset.metrics[m]["matrix"][i][j]):
            raise ValueError("Select a nonempty error group")
        if (payload["state"] not in STATES or not isinstance(note, str) or len(note) > 240
                or "\x00" in note or type(v) is not int or not 0 <= v < 2**31):
            raise ValueError("Invalid status, note or version")
        row = dict(payload, note=note.strip(), version=v + 1)
        with closing(sqlite3.connect(self.file, timeout=4)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT version FROM reviews WHERE model=? AND actual=? AND predicted=?",
                             (m, i, j)).fetchone()
            if (old[0] if old else 0) != v:
                raise StaleVersion
            db.execute("""INSERT INTO reviews VALUES(:model,:actual,:predicted,:state,:note,:version)
                       ON CONFLICT(model,actual,predicted) DO UPDATE SET
                       state=excluded.state, note=excluded.note, version=excluded.version""", row)
        return row
