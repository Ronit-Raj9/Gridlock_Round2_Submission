#!/usr/bin/env bash
# One command: optional infra (postgres + valkey) + backend + frontend.
# Contest/offline: flags stay OFF in backend/.env — app uses artifacts + file audit.
# To wire DB/cache: set PRAHARI_ENABLE_DB / PRAHARI_ENABLE_VALKEY=true in backend/.env.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PY:-/home/raj/anaconda3/envs/aisehack/bin/python}"

cd "$ROOT"

echo "Starting postgres + valkey (docker compose)..."
docker compose up postgres valkey -d

echo "Waiting for postgres..."
for _ in $(seq 1 30); do
  if docker compose exec -T postgres pg_isready -U prahari >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo "Waiting for valkey..."
for _ in $(seq 1 20); do
  if docker compose exec -T valkey valkey-cli ping 2>/dev/null | grep -q PONG; then
    break
  fi
  sleep 1
done

echo "Starting backend on :8000..."
"$PY" -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000 &
BACK_PID=$!

cleanup() {
  kill "$BACK_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

sleep 2
if ! curl -sf http://127.0.0.1:8000/ready >/dev/null; then
  echo "Backend failed to start. Try:"
  echo "  $PY -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"
  exit 1
fi

echo "Starting frontend on :3000..."
cd "$ROOT/frontend"
exec pnpm dev