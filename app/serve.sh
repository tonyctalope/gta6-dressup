#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
PORT="${PORT:-8766}"
# app/data -> <work>/dressup-data (settings.json or DRESSUP_WORK)
if [[ ! -e data ]]; then
  ln -s "$(python3 -I -c 'import sys; sys.path.insert(0, "../pipeline"); import settings; print(settings.DATA)')" data
fi
if [[ ! -d node_modules/three ]]; then
  echo "three.js manquant : lance « npm install » dans $(pwd)" >&2
  exit 1
fi
if ! curl -fs "http://127.0.0.1:$PORT/index.html" >/dev/null 2>&1; then
  setsid python3 -I tools/serve.py "$PORT" >/dev/null 2>&1 < /dev/null &
  for _ in $(seq 50); do
    curl -fs "http://127.0.0.1:$PORT/index.html" >/dev/null 2>&1 && break
    sleep 0.1
  done
fi
if [[ "${1:-}" != "--no-open" ]]; then
  xdg-open "http://127.0.0.1:$PORT/" >/dev/null 2>&1 &
fi
