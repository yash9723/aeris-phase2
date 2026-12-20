"""NFR.4: one-command setup and a README with run steps, environment variables and test commands.
The fresh-clone run itself is scripts/fresh_clone_check.py -> evidence/setup_check.json."""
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
    assert "python run.py" in run and "docker compose up" in run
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
