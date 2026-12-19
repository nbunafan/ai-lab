"""SQLite storage. Route revisions are immutable, ticket decisions are conditional writes."""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import json
import sqlite3
import uuid

ROOT=Path(__file__).parent
DEFAULT_DB = ROOT/".local"/"studio.sqlite"


class Conflict(Exception):
    pass


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def pack(data):
    return json.dumps(data, ensure_ascii=False,separators=(",",":"))


class Store:
    def __init__(self, path=DEFAULT_DB):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.session() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS journeys(
                  id TEXT PRIMARY KEY, parent TEXT REFERENCES journeys(id),
                  created TEXT NOT NULL, result TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS tickets(
                  id TEXT PRIMARY KEY, created TEXT NOT NULL, result TEXT NOT NULL,
                  state TEXT NOT NULL DEFAULT 'pending', version INTEGER NOT NULL DEFAULT 0,
                  decision TEXT);
                CREATE TABLE IF NOT EXISTS events(
                  ticket TEXT NOT NULL REFERENCES tickets(id), version INTEGER NOT NULL,
                  updated TEXT NOT NULL, decision TEXT NOT NULL,
                  PRIMARY KEY(ticket, version));
            """)

    @contextmanager
    def session(self):
        db = sqlite3.connect(self.path,timeout=5)
        db.row_factory=sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        finally:
            db.close()

    def write_plan(self, result, parent=None):
        uid = uuid.uuid4().hex
        created = stamp()
        with self.session() as db:
            if parent and not db.execute("SELECT 1 FROM journeys WHERE id=?", (parent,)).fetchone():
                raise KeyError("行程不存在。")
            db.execute("INSERT INTO journeys(id,parent,created,result) VALUES(?,?,?,?)",
                       (uid,parent,created,pack(result)))
        return dict(id=uid,created=created,parent=parent,**result)

    def history(self):
        with self.session() as db:
            rows=db.execute("SELECT * FROM journeys ORDER BY rowid DESC LIMIT 30").fetchall()
        return [dict(id=r["id"],created=r["created"],parent=r["parent"],**json.loads(r["result"])) for r in rows]

    def add_ticket(self,analysis):
        uid=uuid.uuid4().hex
        with self.session() as db:
            db.execute("INSERT INTO tickets(id,created,result) VALUES(?,?,?)",(uid,stamp(),pack(analysis)))
        return self.get_ticket(uid)

    @staticmethod
    def ticket(row):
        return dict(id=row["id"],created=row["created"],state=row["state"],version=row["version"],
                    decision=json.loads(row["decision"]) if row["decision"] else None,**json.loads(row["result"]))

    def get_ticket(self, uid):
        with self.session() as db:
            r=db.execute("SELECT * FROM tickets WHERE id=?",(uid,)).fetchone()
            if r is None:
                raise KeyError("工单不存在。")
            return self.ticket(r)

    def queue(self):
        with self.session() as db:
            return [self.ticket(r) for r in db.execute("SELECT * FROM tickets ORDER BY rowid DESC LIMIT 150")]

    def decide(self, uid, expected, decision):
        state = decision["action"]
        body=pack(decision)
        with self.session() as db:
            tx = db.execute("""UPDATE tickets SET decision=?,state=?,version=version+1
                               WHERE id=? AND version=?""",(body,state,uid,expected))
            if tx.rowcount!=1:
                if db.execute("SELECT 1 FROM tickets WHERE id=?",(uid,)).fetchone():
                    raise Conflict("工单已被修改，请先刷新再核对。")
                raise KeyError("工单不存在。")
            db.execute("INSERT INTO events VALUES(?,?,?,?)",(uid,expected+1,stamp(),body))
            row=db.execute("SELECT * FROM tickets WHERE id=?",(uid,)).fetchone()
        return self.ticket(row)

    def feedback(self):
        with self.session() as db:
            rows=db.execute("""SELECT e.ticket,e.version,e.updated,e.decision,t.result
                               FROM events e JOIN tickets t ON e.ticket=t.id ORDER BY e.rowid DESC""").fetchall()
        # Only process labels leave this function. Original messages and free-form notes are omitted.
        out=[]
        for r in rows:
            decision=json.loads(r["decision"])
            prediction=json.loads(r["result"])
            out.append(dict(id=r["ticket"], version=r["version"], time=r["updated"],
                            predicted_team=prediction["group"], top=prediction["top"][0]["id"],
                            draft=bool(prediction["suggestion"]), action=decision["action"],
                            final_team=decision["group"], source=decision["source"]))
        return out
