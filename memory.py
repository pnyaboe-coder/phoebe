"""Long-term memory, history and reminders, stored in a local SQLite file."""
import sqlite3
import threading
import time

from config import BASE


class Memory:
    def __init__(self, path=None):
        self.db = sqlite3.connect(str(path or BASE / "phoebe.db"), check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock:
            self.db.executescript(
                """
                CREATE TABLE IF NOT EXISTS facts(id INTEGER PRIMARY KEY, text TEXT UNIQUE, ts REAL);
                CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, ts REAL, role TEXT, text TEXT);
                CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY, due REAL, text TEXT, done INTEGER DEFAULT 0);
                """
            )
            self.db.commit()

    # ---- facts (long-term memory)
    def add_fact(self, text):
        with self.lock:
            self.db.execute("INSERT OR IGNORE INTO facts(text, ts) VALUES(?,?)", (text.strip(), time.time()))
            self.db.commit()

    def facts(self):
        with self.lock:
            return [r[0] for r in self.db.execute("SELECT text FROM facts ORDER BY id")]

    def forget(self, keyword):
        with self.lock:
            cur = self.db.execute("DELETE FROM facts WHERE lower(text) LIKE ?", (f"%{keyword.lower().strip()}%",))
            self.db.commit()
            return cur.rowcount

    # ---- history
    def log(self, role, text):
        with self.lock:
            self.db.execute("INSERT INTO history(ts, role, text) VALUES(?,?,?)", (time.time(), role, text))
            self.db.commit()

    def history(self, limit=200):
        with self.lock:
            rows = self.db.execute("SELECT ts, role, text FROM history ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return list(reversed(rows))

    def recent(self, n=6):
        """Last n chat turns as (role, text) for conversation context."""
        return [(r, t) for _, r, t in self.history(n)]

    def clear_history(self):
        with self.lock:
            self.db.execute("DELETE FROM history")
            self.db.commit()

    # ---- reminders
    def add_reminder(self, due_ts, text):
        with self.lock:
            self.db.execute("INSERT INTO reminders(due, text) VALUES(?,?)", (due_ts, text))
            self.db.commit()

    def due_reminders(self):
        with self.lock:
            rows = self.db.execute(
                "SELECT id, text FROM reminders WHERE done=0 AND due<=?", (time.time(),)
            ).fetchall()
            for rid, _ in rows:
                self.db.execute("UPDATE reminders SET done=1 WHERE id=?", (rid,))
            self.db.commit()
        return [t for _, t in rows]

    def upcoming(self):
        with self.lock:
            return self.db.execute("SELECT due, text FROM reminders WHERE done=0 ORDER BY due").fetchall()
