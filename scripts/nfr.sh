#!/usr/bin/env bash
# One command for the NFR demo: tests + coverage, then the load test, then the evidence table.
#   bash scripts/nfr.sh          full (~6 min)      bash scripts/nfr.sh --quick   12 s load stages
set -euo pipefail
cd "$(dirname "$0")/.."
PY=$([ -x .venv/bin/python ] && echo .venv/bin/python || command -v python3 || command -v python)
"$PY" -m pytest --cov=src --cov=vision_worker --cov-report=term-missing:skip-covered --cov-report=json:evidence/coverage.json
"$PY" eval/load_test.py ${1:+"$1"}
"$PY" scripts/build_proof.py
