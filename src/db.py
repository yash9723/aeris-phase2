"""One sqlite file is shared by the user, audit and alert stores (one connection each, shared by FastAPI's threads).

WAL: readers never block the writer. IMMEDIATE: a write transaction takes the file lock when it begins, so two
connections wait their turn (busy timeout) instead of deadlocking when one upgrades a read to a write."""
import sqlite3


def connect(path):
    db = sqlite3.connect(path, check_same_thread=False, timeout=10, isolation_level="IMMEDIATE")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    return db
