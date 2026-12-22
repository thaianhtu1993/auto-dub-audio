#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python || ! -f frontend/dist/index.html ]]; then
  echo "Setup is incomplete. Follow the one-time setup in README.md first." >&2
  exit 1
fi
export DUB_INPUT="${DUB_INPUT:-$HOME/Movies}"
export DUB_OUTPUT="${DUB_OUTPUT:-$DUB_INPUT/Dubbed}"
if [[ ! -d "$DUB_INPUT" ]]; then
  echo "Movie folder missing: $DUB_INPUT. See README.md to choose a folder." >&2
  exit 1
fi
echo "Movies: $DUB_INPUT"
echo "Exports: $DUB_OUTPUT"
echo "Once startup completes, open http://127.0.0.1:8000 in Windows."
exec .venv/bin/python -m uvicorn backend.api.app:app --host 127.0.0.1 --port 8000
