"""Start lite_server on a free local port with a throwaway database and fictional demo users.

    with local_server() as (url, password, worker_token): ...

Used by scripts/lighthouse_audit.py and eval/load_test.py so the audits never touch data/aeris.db."""
import contextlib
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@contextlib.contextmanager
def local_server(extra_env=None):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:   # Windows: sqlite file may still be locked
        password = secrets.token_urlsafe(12)
        env = dict(os.environ, AERIS_DB=os.path.join(tmp, "audit.db"), AERIS_NO_MEDIAMTX="1", DEMO_PASSWORD=password,
                   SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_urlsafe(36),
                   WORKER_TOKEN=os.environ.get("WORKER_TOKEN") or secrets.token_urlsafe(36))
        env.update(extra_env or {})
        proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "lite_server:app", "--host", "127.0.0.1",
                                 "--port", str(port), "--log-level", "warning"], cwd=ROOT, env=env)
        url = f"http://127.0.0.1:{port}"
        try:
            for _ in range(120):
                try:
                    if requests.get(url + "/health", timeout=1).ok:
                        break
                except requests.RequestException:
                    time.sleep(0.5)
            else:
                raise RuntimeError("server did not start")
            yield url, password, env["WORKER_TOKEN"]
        finally:
            proc.terminate()
            proc.wait(10)


def login(url, user, password):
    s = requests.Session()
    s.post(url + "/login", json={"username": user, "password": password}, timeout=10).raise_for_status()
    return s
