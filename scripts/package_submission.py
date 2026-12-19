"""Portal files in dist/: HWA26-FGDS_code.zip (a fresh clone, .git included: tracked files only, so no .env, venv,
node_modules or model weights) and screenshots.zip. Commit first: uncommitted work is not in the clone.

    python scripts/package_submission.py
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"


def main():
    DIST.mkdir(exist_ok=True)
    if subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip():
        print("warning: uncommitted changes are NOT in the code zip")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        repo = Path(tmp) / "aeris-phase2"
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(ROOT), str(repo)], check=True)
        subprocess.run(["git", "remote", "set-url", "origin", "https://github.com/yash9723/aeris-phase2.git"], cwd=repo, check=True)
        code = shutil.make_archive(str(DIST / "HWA26-FGDS_code"), "zip", tmp, "aeris-phase2")
    shots = shutil.make_archive(str(DIST / "screenshots"), "zip", ROOT, "screenshots")
    for f in (code, shots, DIST / "HWA26-FGDS_docs.pdf"):
        f = Path(f)
        print(f"{f.name:28} {f.stat().st_size / 1e6:6.1f} MB" if f.exists() else f"{f.name:28} missing")


if __name__ == "__main__":
    main()
