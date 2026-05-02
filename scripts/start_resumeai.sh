#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
RUNTIME_DIR="$ROOT_DIR/.runtime"
LOG_DIR="$RUNTIME_DIR/logs"
PID_FILE="$RUNTIME_DIR/resumeai.pid"
LOG_FILE="$LOG_DIR/resumeai.log"

mkdir -p "$LOG_DIR"

if [[ -f "$PID_FILE" ]]; then
  existing_pid="$(cat "$PID_FILE")"
  if kill -0 "$existing_pid" 2>/dev/null; then
    echo "ResumeAI is already running with PID $existing_pid"
    exit 0
  fi
  rm -f "$PID_FILE"
fi

if [[ ! -x "$BACKEND_DIR/venv/bin/python" ]]; then
  echo "Missing backend virtual environment at $BACKEND_DIR/venv"
  exit 1
fi

if [[ ! -d "$BACKEND_DIR/.playwright/chromium-1140" ]]; then
  echo "Missing Playwright Chromium under $BACKEND_DIR/.playwright"
  exit 1
fi

cd "$FRONTEND_DIR"
npm run build >/dev/null

export PLAYWRIGHT_BROWSERS_PATH="$BACKEND_DIR/.playwright"

cd "$BACKEND_DIR"
setsid "$BACKEND_DIR/venv/bin/python" -m uvicorn main:app --host 0.0.0.0 --port 8000 >>"$LOG_FILE" 2>&1 < /dev/null &
app_pid=$!
echo "$app_pid" >"$PID_FILE"

sleep 3
if kill -0 "$app_pid" 2>/dev/null; then
  echo "ResumeAI started on http://127.0.0.1:8000 with PID $app_pid"
else
  echo "ResumeAI failed to start. Check $LOG_FILE"
  rm -f "$PID_FILE"
  exit 1
fi
