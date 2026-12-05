import json
import sqlite3
from contextlib import contextmanager
from threading import RLock


class Store:
    def __init__(self, path):
        self.path = path
        self.lock = RLock()
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS items(
                    id INTEGER PRIMARY KEY, kind TEXT, title TEXT, due INTEGER, priority INTEGER DEFAULT 0,
                    state TEXT DEFAULT 'open', notified INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS notices(
                    id INTEGER PRIMARY KEY, title TEXT, text TEXT, created INTEGER, dismissed INTEGER DEFAULT 0,
                    dedupe TEXT UNIQUE, spoken INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS drafts(
                    id INTEGER PRIMARY KEY, recipients TEXT, subject TEXT, body TEXT, state TEXT DEFAULT 'draft',
                    account TEXT NOT NULL DEFAULT 'default'
                );
                UPDATE drafts SET state='uncertain' WHERE state='sending';
            """)
            for table, field, definition in (("drafts", "account", "TEXT NOT NULL DEFAULT 'default'"),
                                              ("notices", "spoken", "INTEGER DEFAULT 0")):
                if field not in {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {field} {definition}")

    @contextmanager
    def db(self):
        with self.lock:
            db = sqlite3.connect(self.path, timeout=5)
            db.row_factory = sqlite3.Row
            try:
                with db:
                    yield db
            finally:
                db.close()

    def items(self):
        with self.db() as db:
            rows = db.execute("SELECT id,kind,title,due,priority,notified FROM items WHERE state='open' "
                              "ORDER BY due IS NULL,due,priority DESC,id")
            return [dict(row) for row in rows]

    def insert(self, kind, title, due, priority=0):
        with self.db() as db:
            return db.execute("INSERT INTO items(kind,title,due,priority) VALUES(?,?,?,?)",
                              (kind, title, due, priority)).lastrowid

    def change(self, item, kinds, state):
        with self.db() as db:
            row = db.execute("SELECT kind,state FROM items WHERE id=?", (item,)).fetchone()
            if row is None or row["kind"] not in kinds or row["state"] != "open":
                raise ValueError("Der Eintrag ist nicht mehr offen oder fehlt.")
            db.execute("UPDATE items SET state=? WHERE id=?", (state, item))

    def reschedule_timer(self, item, now, due):
        with self.db() as db:
            row = db.execute(
                "UPDATE items SET due=? WHERE id=? AND kind='timer' AND state='open' "
                "AND notified=0 AND due>? RETURNING title", (due, item, now),
            ).fetchone()
            if row is None:
                raise ValueError("Der zuletzt gesetzte Timer läuft nicht mehr.")
            return row["title"]

    def due(self, now):
        titles = {"timer": "Timer abgelaufen", "reminder": "Erinnerung", "event": "Termin beginnt", "task": "Aufgabe fällig"}
        with self.db() as db:
            due = list(db.execute("SELECT id,kind,title FROM items WHERE state='open' AND notified=0 AND due<=? ORDER BY due,id", (now,)))
            for row in due:
                db.execute("INSERT INTO notices(title,text,created,dedupe) VALUES(?,?,?,?)",
                           (titles[row["kind"]], row["title"], now, f"item:{row['id']}"))
                db.execute("UPDATE items SET notified=1,state=? WHERE id=?",
                           ("done" if row["kind"] in {"timer", "reminder"} else "open", row["id"]))
            return bool(due)

    def brief(self, now, date, text):
        with self.db() as db:
            return db.execute("INSERT OR IGNORE INTO notices(title,text,created,dedupe) VALUES(?,?,?,?)",
                              ("Morgen-Briefing", text, now, f"brief:{date}")).rowcount > 0

    def snapshot(self):
        with self.lock:
            with self.db() as db:
                notices = [dict(row) for row in db.execute(
                    "SELECT id,title,text,created FROM notices WHERE dismissed=0 ORDER BY id")]
            return {"items": self.items(), "notices": notices}

    def dismiss(self, item):
        with self.db() as db:
            db.execute("UPDATE notices SET dismissed=1 WHERE id=?", (item,))

    def unspoken(self):
        with self.db() as db:
            rows = list(db.execute("SELECT id,title,text FROM notices WHERE dismissed=0 AND spoken=0 ORDER BY id"))
            db.executemany("UPDATE notices SET spoken=1 WHERE id=?", ((row["id"],) for row in rows))
            return rows

    def draft(self, recipients, subject, body, account):
        with self.db() as db:
            return db.execute("INSERT INTO drafts(recipients,subject,body,account) VALUES(?,?,?,?)",
                              (json.dumps(recipients), subject, body, account)).lastrowid

    def drafts(self, item=None):
        with self.db() as db:
            if item is not None:
                rows = db.execute("SELECT * FROM drafts WHERE id=?", (item,))
            else:
                rows = db.execute("SELECT id,recipients,subject,state,account FROM drafts ORDER BY id DESC LIMIT 20")
            return [{**dict(row), "recipients": json.loads(row["recipients"])} for row in rows]

    def claim(self, draft):
        with self.db() as db:
            updated = db.execute("UPDATE drafts SET state='sending' WHERE id=? AND state='draft' "
                                 "AND account=? AND subject=? AND body=? AND recipients=?",
                                 (draft["id"], draft["account"], draft["subject"], draft["body"], json.dumps(draft["recipients"])))
            if not updated.rowcount:
                raise ValueError("Der Entwurf ist bereits verarbeitet oder nicht mehr aktuell.")

    def mail_state(self, item, state):
        with self.db() as db:
            db.execute("UPDATE drafts SET state=? WHERE id=?", (state, item))
