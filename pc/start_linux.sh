#!/usr/bin/env bash
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && (.venv/bin/pip install fast-simplification || true)
fi
(sleep 2; xdg-open http://localhost:8765 >/dev/null 2>&1) &
.venv/bin/python serwer.py
