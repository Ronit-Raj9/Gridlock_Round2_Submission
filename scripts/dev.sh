#!/usr/bin/env bash
# Start Praharī backend + frontend (no auth). Requires aisehack conda env for backend.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PY:-/home/raj/anaconda3/envs/aisehack/bin/python}"

echo "Starting backend on :8000..."
cd "$ROOT"
"$PY" -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000 &
BACK_PID=$!

trap 'kill $BACK_PID 2>/dev/null' EXIT

sleep 2
if ! curl -sf http://127.0.0.1:8000/ready >/dev/null; then
  echo "Backend failed to start. Use: $PY -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"
  exit 1
fi

echo "Starting frontend on :3000..."
cd "$ROOT/frontend"
exec pnpm dev