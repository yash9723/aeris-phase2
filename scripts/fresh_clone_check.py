"""Outside judge for NFR.4: clone the committed code into an empty folder and start it with one command.

    python scripts/fresh_clone_check.py            # python run.py, python run.py --docker, python scripts/setup.py
    python scripts/fresh_clone_check.py --no-docker

Each run passes when GET /login answers 200. The weights (not in git) are copied in, as README step 3 asks.
Writes evidence/setup_check.json.
"""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEIGHTS = os.path.join("dm_count", "pretrained_models")


def kill(proc):
    if proc.poll() is None:
        if os.name == "nt":
            subprocess.call(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            proc.kill()
    proc.wait()


def start_and_probe(label, args, cwd, port, timeout, log, script="run.py", extra_env=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("BACKEND_", "AERIS_", "VIRTUAL_ENV"))}
    env.update(extra_env or {})
    t0, status = time.time(), None
    with open(log, "w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen([sys.executable, script, *args], cwd=cwd, env=env, stdout=fh, stderr=subprocess.STDOUT)
        try:
            while time.time() - t0 < timeout and proc.poll() is None:
                try:
                    status = urllib.request.urlopen(f"http://127.0.0.1:{port}/login", timeout=3).status
                    break
                except OSError:
                    time.sleep(2)
        finally:
            kill(proc)
    return {"command": label, "status": status, "seconds": round(time.time() - t0, 1), "log": os.path.basename(log)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-docker", action="store_true")
    a = ap.parse_args()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    tmp = tempfile.mkdtemp(prefix="aeris-fresh-")
    clone = os.path.join(tmp, "aeris-phase2")
    subprocess.check_call(["git", "clone", "--quiet", ROOT, clone])
    shutil.copytree(os.path.join(ROOT, WEIGHTS), os.path.join(clone, WEIGHTS), dirs_exist_ok=True)
    runs = [start_and_probe("python run.py --port 8011", ["--port", "8011"], clone, 8011, 1800,
                            os.path.join(tmp, "run_py.log"))]
    if not a.no_docker:
        runs.append(start_and_probe("python run.py --docker --port 8012  (docker compose up --build)", ["--docker", "--port", "8012"], clone, 8012, 2400,
                                    os.path.join(tmp, "docker.log")))
        subprocess.call(["docker", "compose", "down"], cwd=clone, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        runs.append(start_and_probe("AERIS_PORT=8013 python scripts/setup.py --no-worker  (weights sha256 checked, docker compose up --build)",
                                    ["--no-worker"], clone, 8013, 2400, os.path.join(tmp, "setup_py.log"),
                                    script=os.path.join("scripts", "setup.py"), extra_env={"AERIS_PORT": "8013"}))
        subprocess.call(["docker", "compose", "down"], cwd=clone, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    out ={"pass": all(r["status"] == 200 for r in runs), "commit": commit, "date": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "os": f"{platform.system()} {platform.release()}", "python": platform.python_version(),
           "clone": "git clone of the committed code into an empty temp folder; weights copied in (README step 3)",
           "runs": runs}
    with open(os.path.join(ROOT, "evidence", "setup_check.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    print(json.dumps(out, indent=2))
    print("logs kept in", tmp)
    return 0 if out["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
