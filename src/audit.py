"""R4.4 append-only audit log: who did what, when, to what. Admin-only to read.

Sensitive values (passwords, tokens, secrets) are never written: detail keys are filtered.
"""
import json
import threading
import time

from src.db import connect

_BLOCKED = ("password", "token", "secret", "cookie", "authorization")


class AuditLog:
    def __init__(self, db_path, clock=time.time):
        self.clock = clock
        self.db = connect(db_path)
        self.db.executescript(
            "CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, username TEXT, role TEXT,"
            " action TEXT, target TEXT, detail TEXT, ip TEXT);"
            # append-only: the database itself refuses edits and deletes
            "CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'audit is append-only'); END;"
            "CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'audit is append-only'); END;")
        self.lock = threading.Lock()

    def record(self, user, action, target="", detail=None, ip=""):
        clean = {k: v for k, v in (detail or {}).items() if not any(b in k.lower() for b in _BLOCKED)}
        with self.lock, self.db:
            self.db.execute("INSERT INTO audit(at,username,role,action,target,detail,ip) VALUES(?,?,?,?,?,?,?)",
                            (self.clock(), (user or {}).get("username", "anonymous"), (user or {}).get("role", ""),
                             action, str(target)[:200], json.dumps(clean, default=str)[:2000], ip or ""))

    def list(self, limit=200, action=None):
        q, a = "SELECT * FROM audit", []
        if action:
            q, a = q + " WHERE action=?", [action]
        with self.lock:
            return [dict(r) for r in self.db.execute(q + " ORDER BY id DESC LIMIT ?", (*a, min(int(limit), 1000)))]
