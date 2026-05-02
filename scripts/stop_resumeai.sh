#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="$ROOT_DIR/.runtime/resumeai.pid"

if [[ ! -f "$PID_FILE" ]]; then
  echo "ResumeAI is not running"
  exit 0
fi

app_pid="$(cat "$PID_FILE")"
if kill -0 "$app_pid" 2>/dev/null; then
  kill "$app_pid"
  for _ in {1..10}; do
    if ! kill -0 "$app_pid" 2>/dev/null; then
      break
    fi
    sleep 1
  done
  if kill -0 "$app_pid" 2>/dev/null; then
    kill -9 "$app_pid"
  fi
  echo "Stopped ResumeAI process $app_pid"
else
  echo "ResumeAI process $app_pid was not running"
fi

rm -f "$PID_FILE"
