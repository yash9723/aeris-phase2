"""Create .env from .env.example with fresh random secrets. Never overwrites an existing .env.

    python scripts/init_env.py      # then: docker compose up --build

Prints the generated demo password once so you can log in as the fictional demo users
(operator1, supervisor1, field1, field2, admin1). It is stored only in your local .env (gitignored).
"""
import os
import re
import secrets
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRESH = ("SECRET_KEY", "WORKER_TOKEN", "DEMO_PASSWORD")


def init_env(root=ROOT):
    env, example = os.path.join(root, ".env"), os.path.join(root, ".env.example")
    if os.path.exists(env):
        return None
    text = open(example, encoding="utf-8").read()
    values = {k: secrets.token_urlsafe(36 if k != "DEMO_PASSWORD" else 12) for k in FRESH}
    for k, v in values.items():
        text, n = re.subn(rf"(?m)^{k}=.*$", f"{k}={v}", text)
        if not n:
            text += f"\n{k}={v}\n"
    with open(env, "x", encoding="utf-8") as fh:      # "x": fail rather than clobber a racing write
        fh.write(text)
    return values["DEMO_PASSWORD"]


if __name__ == "__main__":
    pw = init_env()
    if pw is None:
        sys.exit(".env already exists - left unchanged.")
    print(f"Wrote .env with new secrets.\nDemo users operator1, supervisor1, field1, field2, admin1 - password: {pw}")
