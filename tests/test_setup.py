"""NFR.4: one-command setup and a README with run steps, environment variables and test commands.
The fresh-clone run itself is scripts/fresh_clone_check.py -> evidence/setup_check.json."""
import hashlib
import importlib.util
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()


def section(title):
    m = re.search(rf"^## {title}\n(.*?)(?=^## )", README, re.S | re.M)
    assert m, f"README has no '## {title}' section"
    return m.group(1)


@pytest.mark.req("NFR.4")
def test_readme_has_one_command_run_steps_env_vars_and_test_command():
    run = section("Set up and run")
    assert "python run.py" in run and "docker compose up" in run and "python scripts/setup.py" in run
    env = section("Environment variables")
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    from init_env import FRESH
    keys = set(re.findall(r"^\| `([A-Z0-9_]+)`", env, re.M)) | set(re.findall(r"/ `([A-Z0-9_]+)` \|", env))
    used = {"AERIS_DB", "AERIS_NO_MEDIAMTX", "ADMIN_USERNAME", "ADMIN_PASSWORD", "VIEWER_USERNAME", "VIEWER_PASSWORD",
            "BACKEND_PORT", "TRUSTED_PROXY_IPS", "AERIS_SERVER", *FRESH}
    assert used <= keys, used - keys
    assert "python -m pytest" in section("Run the tests")


@pytest.mark.req("NFR.4")
def test_run_py_and_compose_are_the_one_command():
    out = subprocess.run([sys.executable, "run.py", "--help"], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0 and "--docker" in out.stdout and "--worker" in out.stdout
    compose = open(os.path.join(ROOT, "docker-compose.yml"), encoding="utf-8").read()
    assert re.search(r"^  app:\n(?:    .*\n)*?    env_file: \.env\n(?:    .*\n)*?    ports:\n      - \"\$\{AERIS_HTTP_PORT:-8000\}:8000\"", compose, re.M)


def load_setup():
    spec = importlib.util.spec_from_file_location("aeris_setup", os.path.join(ROOT, "scripts", "setup.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.req("NFR.4")
def test_setup_py_downloads_missing_weights_and_rejects_a_bad_sha256(tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"weights")
    ok = hashlib.sha256(b"weights").hexdigest()
    files = {"good.onnx": (ok, src.as_uri()), "bad.onnx": ("0" * 64, src.as_uri()), "manual.pth": (ok, None)}
    folder = tmp_path / "w"
    assert load_setup().check_weights(str(folder), files) == {"good.onnx"}
    assert sorted(p.name for p in folder.iterdir()) == ["good.onnx"]   # bad download removed, no .part left


@pytest.mark.req("NFR.4")
@pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, "dm_count", "pretrained_models", "face_yunet.onnx")),
                    reason="would download YuNet")
def test_setup_py_check_prints_the_docker_command_with_port_and_profile():
    out = subprocess.run([sys.executable, "scripts/setup.py", "--check", "--no-worker", "-d"], cwd=ROOT,
                         capture_output=True, text=True, timeout=120, env={**os.environ, "AERIS_PORT": "8013"})
    assert out.returncode == 0, out.stderr
    assert "docker compose up --build -d  -> http://localhost:8013/login  (worker: none)" in out.stdout
