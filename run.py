"""One-command setup and start (NFR.4). Standard library only, so it runs before anything is installed.

    python run.py                 # venv + install (first run only), .env with fresh secrets, server on :8000
    python run.py --worker        # same, plus the vision worker counting the 3 demo feeds (GPU if PyTorch sees one)
    python run.py --docker        # .env, then docker compose up --build (add --worker for the GPU worker container)

Safe to run again: it skips what is already done and never overwrites .env.
"""
import argparse
import hashlib
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(ROOT, ".venv")
PY = os.path.join(VENV, "Scripts", "python.exe") if os.name == "nt" else os.path.join(VENV, "bin", "python")
WEIGHTS = os.path.join(ROOT, "dm_count", "pretrained_models")


def step(msg):
    print(f"[run.py] {msg}", flush=True)


def make_env():
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    from init_env import init_env
    pw = init_env(ROOT)
    if pw:
        step(f"wrote .env with new secrets. Demo users operator1, supervisor1, field1, field2, admin1 - password: {pw}")
    else:
        step(".env exists, left unchanged")


def install():
    if not os.path.exists(PY):
        step("creating .venv")
        subprocess.check_call([sys.executable, "-m", "venv", VENV])
    req = open(os.path.join(ROOT, "requirements.txt"), "rb").read()
    stamp, digest = os.path.join(VENV, ".requirements.sha256"), hashlib.sha256(req).hexdigest()
    if os.path.exists(stamp) and open(stamp).read() == digest:
        step("requirements already installed")
        return
    step("installing requirements.txt (first run only)")
    subprocess.check_call([PY, "-m", "pip", "install", "-q", "-r", "requirements.txt"], cwd=ROOT)
    with open(stamp, "w") as fh:
        fh.write(digest)


def wait_healthy(port, proc, timeout=120):
    for _ in range(timeout):
        if proc.poll() is not None:
            sys.exit(f"server exited with code {proc.returncode}")
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2)
            return
        except OSError:
            time.sleep(1)
    sys.exit("server did not become healthy")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--docker", action="store_true", help="run with docker compose instead of a local venv")
    ap.add_argument("--worker", action="store_true", help="also start the vision worker on the 3 demo feeds")
    ap.add_argument("--port", type=int, default=int(os.environ.get("BACKEND_PORT", 8000)))
    a = ap.parse_args(argv)

    make_env()
    if not all(os.path.exists(os.path.join(WEIGHTS, f)) for f in ("model_nwpu.pth", "face_yunet.onnx")):
        step("model weights missing in dm_count/pretrained_models/ - the server runs, the vision worker needs them "
             "(README, step 3)")
    if a.docker:
        cmd = ["docker", "compose"] + (["--profile", "gpu"] if a.worker else []) + ["up", "--build"]
        step(" ".join(cmd) + f"  -> http://localhost:{a.port}/login")
        return subprocess.call(cmd, cwd=ROOT, env={**os.environ, "AERIS_HTTP_PORT": str(a.port)})

    install()
    env = {**os.environ, "BACKEND_PORT": str(a.port)}
    env.setdefault("AERIS_NO_MEDIAMTX", "1")      # no live drone video server unless asked for
    step(f"starting the server: http://localhost:{a.port}/login")
    server = subprocess.Popen([PY, "lite_server.py"], cwd=ROOT, env=env)
    worker = None
    try:
        if a.worker:
            wait_healthy(a.port, server)
            step("starting the vision worker")
            worker = subprocess.Popen([PY, "vision_worker.py", "--server", f"http://127.0.0.1:{a.port}"], cwd=ROOT, env=env)
        return server.wait()
    except KeyboardInterrupt:
        return 0
    finally:
        for p in (worker, server):
            if p and p.poll() is None:
                p.terminate()


if __name__ == "__main__":
    sys.exit(main())
