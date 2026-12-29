#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

echo "Starting DispatchOS Backend (http://127.0.0.1:8000)..."
PYTHONPATH=backend .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload &
BACKEND_PID=$!

cleanup() {
  echo ""
  echo "Stopping DispatchOS..."
  kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT

echo "Starting DispatchOS Frontend (http://127.0.0.1:5173)..."
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173
