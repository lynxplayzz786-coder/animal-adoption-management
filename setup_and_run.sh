#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

echo "=================================================="
echo "  PawsHome - Auto Setup and Launcher (Linux/Mac)"
echo "=================================================="

PY_BIN="$(command -v python3 || command -v python || true)"
if [ -z "$PY_BIN" ]; then
  echo "[ERROR] Python 3.11+ is not installed."
  exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  echo "[1/4] Creating virtual environment (.venv)..."
  "$PY_BIN" -m venv .venv
fi

if [ ! -f ".venv/.deps_installed" ]; then
  echo "[2/4] Installing required packages (first run only)..."
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
  touch .venv/.deps_installed
fi

echo "[3/4] Preparing database and sample shelter data..."
.venv/bin/flask --app wsgi seed-data

echo "[4/4] Starting PawsHome at http://127.0.0.1:5000 ..."
(sleep 2 && (command -v xdg-open >/dev/null && xdg-open http://127.0.0.1:5000 || command -v open >/dev/null && open http://127.0.0.1:5000 || true)) &
.venv/bin/flask --app wsgi run
