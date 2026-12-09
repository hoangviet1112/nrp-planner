#!/usr/bin/env bash
# Khởi động công cụ web trên Linux/macOS: http://127.0.0.1:8000
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q -e "core[dev]" -r backend/requirements.txt
if command -v npm >/dev/null; then (cd frontend && [ -d node_modules ] || npm install --no-audit --no-fund; npm run build); fi
cd backend && exec python -m uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8000}"
