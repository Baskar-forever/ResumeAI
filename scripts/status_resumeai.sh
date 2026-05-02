#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="$ROOT_DIR/.runtime/resumeai.pid"

if [[ ! -f "$PID_FILE" ]]; then
  echo "ResumeAI is not running"
  exit 1
fi

app_pid="$(cat "$PID_FILE")"
if ! kill -0 "$app_pid" 2>/dev/null; then
  echo "ResumeAI PID file exists but process $app_pid is not running"
  exit 1
fi

echo "ResumeAI is running with PID $app_pid"
curl -fsS http://127.0.0.1:8000/api/health || true
