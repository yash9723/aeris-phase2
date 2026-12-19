"""One sqlite connection per store is shared by FastAPI's worker threads; every read must take the store's lock.
Unlocked reads raced writes and raised sqlite3.InterfaceError ('bad parameter or other API misuse') in a live run."""
import threading
import traceback

import pytest

from src.alerts import AlertEngine
from src.audit import AuditLog
from src.auth import UserStore


@pytest.mark.req("NFR.1")
def test_stores_survive_concurrent_reads_and_writes(tmp_path):
    db = str(tmp_path / "t.db")
    users, audit, eng = UserStore(db, "x" * 40), AuditLog(db), AlertEngine(db)
    users.create("op_one", "password1", "operator")
    errors, stop = [], threading.Event()

    def loop(fn):
        try:
            while not stop.is_set():
                fn()
        except Exception as e:  # noqa: BLE001 - any error is the failure
            errors.append(traceback.format_exc())
            stop.set()

    n = iter(range(10**9))
    jobs = [lambda: users.list(), lambda: users.check(users.issue({"username": "op_one", "role": "operator"})),
            lambda: audit.record({"username": "op_one"}, "x"), lambda: audit.list(),
            lambda: eng.observe("cam", f"Z{next(n) % 5}", 10, 1.0 + next(n) % 5), lambda: eng.alerts(),
            lambda: eng.tasks_for(), lambda: eng.report()]
    threads = [threading.Thread(target=loop, args=(j,)) for j in jobs * 2]
    for t in threads:
        t.start()
    stop.wait(4)
    stop.set()
    for t in threads:
        t.join()
    assert not errors, "\n".join(errors[:1])
