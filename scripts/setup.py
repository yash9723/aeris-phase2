"""One-command Docker setup (NFR.4). Standard library only; needs Python 3 and Docker.

    python3 scripts/setup.py              # .env, weight check, then docker compose up --build
    python3 scripts/setup.py -d           # same, in the background
    python3 scripts/setup.py --check      # .env + weight check, print the docker command, start nothing
    python3 scripts/setup.py --gpu | --cpu | --no-worker    # force the worker profile
    AERIS_PORT=8001 python3 scripts/setup.py                # host port if 8000 is taken

1. Writes .env with fresh random secrets and prints the demo password (never overwrites an existing .env).
2. Checks the model weights against their sha256; downloads the YuNet face detector if it is missing.
3. Picks the worker: GPU if nvidia-smi works, else CPU. Without the DM-Count weights: control room only.
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from init_env import init_env  # noqa: E402

WEIGHTS = os.path.join(ROOT, "dm_count", "pretrained_models")
FILES = {  # name: (sha256, download URL or None for a manual download)
    "model_nwpu.pth": ("f2a0c92ac22b5c6aee08b59ad9f002561e75da07555b58c20dd699db8aac59b2", None),
    "face_yunet.onnx": ("8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
                        "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/"
                        "face_detection_yunet_2023mar.onnx"),
}


def say(msg):
    print(f"[setup] {msg}", flush=True)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def check_weights(folder=WEIGHTS, files=FILES):
    """Return the names of the weight files that are present with the right sha256."""
    os.makedirs(folder, exist_ok=True)
    good = set()
    for name, (digest, url) in files.items():
        path = os.path.join(folder, name)
        if not os.path.exists(path) and url:
            say(f"downloading {name}")
            try:
                urllib.request.urlretrieve(url, path + ".part")
                if sha256(path + ".part") != digest:
                    raise ValueError("sha256 mismatch")
                os.replace(path + ".part", path)
            except (OSError, ValueError) as e:
                say(f"could not download {name}: {e}")
                if os.path.exists(path + ".part"):
                    os.remove(path + ".part")
        if not os.path.exists(path):
            say(f"{name} missing - see README, step 3")
        elif sha256(path) != digest:
            say(f"{name} has the wrong sha256 - replace it (README, step 3)")
        else:
            good.add(name)
    return good


def gpu_works():
    try:
        return subprocess.run(["nvidia-smi"], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-d", "--detach", action="store_true", help="run in the background")
    ap.add_argument("--check", action="store_true", help="steps 1-2 only; print the docker command")
    worker = ap.add_mutually_exclusive_group()
    worker.add_argument("--gpu", action="store_true", help="GPU worker")
    worker.add_argument("--cpu", action="store_true", help="CPU worker (about 1 fps per feed)")
    worker.add_argument("--no-worker", action="store_true", help="control room only")
    a = ap.parse_args(argv)
    port = os.environ.get("AERIS_PORT", "8000")

    pw = init_env(ROOT)
    say(f"wrote .env. Demo users operator1, supervisor1, field1, field2, admin1 - password: {pw}" if pw
        else ".env exists, left unchanged")
    good = check_weights()

    if a.no_worker:
        profile = None
    elif "model_nwpu.pth" not in good:
        profile = None
        say("no DM-Count weights: starting the control room only (no counting)")
    else:
        profile = "gpu" if a.gpu else "cpu" if a.cpu else "gpu" if gpu_works() else "cpu"
    cmd = ["docker", "compose"] + (["--profile", profile] if profile else []) + ["up", "--build"] + (["-d"] if a.detach else [])
    say(f"{' '.join(cmd)}  -> http://localhost:{port}/login  (worker: {profile or 'none'})")
    if a.check:
        return 0
    if not shutil.which("docker"):
        sys.exit("Docker is not installed or not on PATH")
    return subprocess.call(cmd, cwd=ROOT, env={**os.environ, "AERIS_HTTP_PORT": port})


if __name__ == "__main__":
    sys.exit(main())
