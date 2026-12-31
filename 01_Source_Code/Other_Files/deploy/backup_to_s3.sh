#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/samadhan/app}"
VENV_PYTHON="$APP_DIR/backend/.venv/bin/python"

if [[ ! -x "$VENV_PYTHON" ]]; then
  echo "ERROR: Python virtualenv not found at $VENV_PYTHON" >&2
  exit 1
fi

exec "$VENV_PYTHON" "$APP_DIR/deploy/backup_to_s3.py"
