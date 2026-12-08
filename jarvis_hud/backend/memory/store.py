import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    id INTEGER PRIMARY KEY CHECK(id=1), folder TEXT NOT NULL DEFAULT '', generation INTEGER NOT NULL DEFAULT 0
);
INSERT OR IGNORE INTO settings(id) VALUES(1);
CREATE TABLE IF NOT EXISTS facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, updated TEXT NOT NULL, vector BLOB
);
CREATE TABLE IF NOT EXISTS files (
    path TEXT PRIMARY KEY, mtime INTEGER NOT NULL, size INTEGER NOT NULL, error TEXT
);
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT NOT NULL REFERENCES files(path) ON DELETE CASCADE,
    locator TEXT NOT NULL, text TEXT NOT NULL, vector BLOB
);
CREATE INDEX IF NOT EXISTS chunks_path ON chunks(path);
"""
STOP = set("was wie wer wann welche welcher welchen meinem meinen meine meinein dein deine der die das den dem des ein eine und oder ist sind steht nach bitte mir über fuer für von zum zur mit habe haben kann soll sagt this that what where when from with does about tell your mine".split())


def keywords(text):
    return {word for word in re.findall(r"[^\W_]{3,}", text.casefold()) if word not in STOP}


class Store:
    def __init__(self, path: Path):
        self.path = path
        self.lock = RLock()
        self.corpus = {}
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def db(self):
        with self.lock:
            connection = sqlite3.connect(self.path, timeout=5)
            connection.row_factory = sqlite3.Row
            try:
                connection.execute("PRAGMA foreign_keys=ON")
                connection.execute("PRAGMA secure_delete=ON")
                with connection:
                    yield connection
            finally:
                connection.close()

    def facts(self):
        with self.db() as db:
            return [dict(row) for row in db.execute("SELECT id,text,updated FROM facts ORDER BY updated DESC,id DESC")]

    def save(self, text, item=None):
        now = datetime.now(timezone.utc).isoformat()
        with self.db() as db:
            if item is None:
                existing = db.execute("SELECT id FROM facts WHERE text=? LIMIT 1", (text,)).fetchone()
                if existing:
                    return existing["id"]
                item = db.execute("INSERT INTO facts(text,updated) VALUES(?,?)", (text, now)).lastrowid
            elif not db.execute("UPDATE facts SET text=?,updated=?,vector=NULL WHERE id=?", (text, now, item)).rowcount:
                raise ValueError("Die Erinnerung existiert nicht mehr.")
            self.corpus.pop("facts", None)
        return item

    def delete(self, item):
        with self.db() as db:
            if not db.execute("DELETE FROM facts WHERE id=?", (item,)).rowcount:
                raise ValueError("Die Erinnerung existiert nicht mehr.")
            self.corpus.pop("facts", None)

    def config(self):
        with self.db() as db:
            return tuple(db.execute("SELECT folder,generation FROM settings WHERE id=1").fetchone())

    def configure(self, folder):
        with self.db() as db:
            if db.execute("SELECT folder FROM settings WHERE id=1").fetchone()[0] != folder:
                db.execute("DELETE FROM files")
                db.execute("UPDATE settings SET folder=?,generation=generation+1 WHERE id=1", (folder,))
                self.corpus.pop("chunks", None)

    def status(self):
        with self.db() as db:
            folder = db.execute("SELECT folder FROM settings WHERE id=1").fetchone()[0]
            count = db.execute("SELECT COUNT(*) FROM files WHERE error IS NULL").fetchone()[0]
            chunks = db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
            pending = sum(db.execute(f"SELECT COUNT(*) FROM {table} WHERE vector IS NULL").fetchone()[0]
                          for table in ("facts", "chunks"))
            skipped = [dict(row) for row in db.execute("SELECT path,error FROM files WHERE error IS NOT NULL ORDER BY path LIMIT 20")]
            skipped_count = db.execute("SELECT COUNT(*) FROM files WHERE error IS NOT NULL").fetchone()[0]
            return dict(folder=folder, files=count, chunks=chunks, pending=pending, skipped=skipped, skipped_count=skipped_count)

    def reconcile(self, generation, discovered):
        with self.db() as db:
            if db.execute("SELECT generation FROM settings").fetchone()[0] != generation:
                return []
            rows = {r["path"]: (r["mtime"], r["size"]) for r in db.execute("SELECT path,mtime,size FROM files")}
            outdated = [(path,) for path, stamp in rows.items() if stamp != discovered.get(path)]
            if outdated:
                db.executemany("DELETE FROM files WHERE path=?", outdated)
                self.corpus.pop("chunks", None)
            return [(path, stamp) for path, stamp in discovered.items() if rows.get(path) != stamp]

    def index(self, generation, path, stamp, chunks, error):
        with self.db() as db:
            if db.execute("SELECT generation FROM settings").fetchone()[0] != generation:
                return
            db.execute("INSERT INTO files(path,mtime,size,error) VALUES(?,?,?,?)", (path, *stamp, error))
            db.executemany("INSERT INTO chunks(path,locator,text) VALUES(?,?,?)",
                           ((path, locator, text) for locator, text in chunks))
            self.corpus.pop("chunks", None)

    def pending(self, table):
        with self.db() as db:
            fields = "id,text" if table == "facts" else "id,text,path"
            return [dict(row) for row in db.execute(f"SELECT {fields} FROM {table} WHERE vector IS NULL LIMIT 32")]

    def andere_dimension_zuruecksetzen(self, dim):
        """Vektoren eines anderen Suchmodells verwerfen (z. B. nach Wechsel Cloud ↔ lokal); sie werden neu berechnet."""
        with self.db() as db:
            for table in ("facts", "chunks"):
                db.execute(f"UPDATE {table} SET vector=NULL WHERE vector IS NOT NULL AND length(vector) != ?", (dim * 4,))
                self.corpus.pop(table, None)

    def set_vectors(self, table, rows, vectors):
        with self.db() as db:
            db.executemany(f"UPDATE {table} SET vector=? WHERE id=? AND text=? AND vector IS NULL",
                           ((value.tobytes(), row["id"], row["text"]) for row, value in zip(rows, vectors, strict=True)))
            self.corpus.pop(table, None)

    def entries(self, table):
        if table not in self.corpus:
            with self.db() as db:
                fields = "id,text,vector" if table == "facts" else "id,text,vector,path,locator"
                self.corpus[table] = ([dict(row) for row in db.execute(f"SELECT {fields} FROM {table}")], {})
        return self.corpus[table]

    def search(self, table, query, vector, limit):
        with self.lock:
            rows, indexes = self.entries(table)
            similarities = {}
            if vector is not None:
                import faiss
                import numpy as np

                dim = vector.size
                if dim not in indexes:
                    ids = [i for i, row in enumerate(rows) if len(row["vector"] or b"") == dim * 4]
                    index = faiss.IndexFlatIP(dim)
                    if ids:
                        index.add(np.stack([np.frombuffer(rows[i]["vector"], dtype=np.float32) for i in ids]))
                    indexes[dim] = index, ids
                index, ids = indexes[dim]
                if ids:
                    scores, positions = index.search(vector.reshape(1, -1), min(len(ids), limit * 8))
                    similarities = {ids[i]: float(score) for score, i in zip(scores[0], positions[0], strict=True)}

            terms = keywords(query)
            ranked = []
            for i, row in enumerate(rows):
                searchable = row["text"].casefold()
                name = Path(row["path"]).stem.casefold() if "path" in row else ""
                haystack = f"{name}\n{searchable}"
                matches = sum(term in haystack or (len(term) > 6 and term.endswith("en") and term[:-2] in haystack)
                              for term in terms)
                semantic = similarities.get(i, 0)
                if matches or semantic >= (0.50 if table == "facts" else 0.53):
                    weight = (1.3 * matches / max(1, len(terms))) + semantic
                    ranked.append((weight, i, matches))
            ranked.sort(reverse=True)
            return [{**{k: v for k, v in rows[i].items() if k != "vector"}, "matches": hits}
                    for _, i, hits in ranked[:limit]]

    def has_entries(self):
        with self.db() as db:
            return db.execute("SELECT EXISTS(SELECT 1 FROM facts) OR EXISTS(SELECT 1 FROM chunks)").fetchone()[0]
