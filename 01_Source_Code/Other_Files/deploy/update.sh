#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
  echo "ERROR: Run update.sh as root or with sudo." >&2
  exit 1
fi

APP_USER="${APP_USER:-samadhan}"
APP_HOME="${APP_HOME:-/opt/samadhan}"
APP_DIR="${APP_DIR:-$APP_HOME/app}"
BRANCH="${1:-main}"
ENV_FILE="$APP_DIR/backend/.env"

if [[ ! -d "$APP_DIR/.git" ]]; then
  echo "ERROR: Git repository not found at $APP_DIR. Run setup.sh first." >&2
  exit 1
fi

if grep -qE "your_admin_pbkdf2_hash_here|your_developer_pbkdf2_hash_here" "$ENV_FILE" 2>/dev/null; then
  echo "ERROR: Refusing deploy because $ENV_FILE still has placeholder admin/developer password hashes." >&2
  exit 1
fi

echo "==> [1/6] Taking pre-update safety backup..."
mkdir -p "$APP_HOME/pre_update_backups"
chown "$APP_USER:$APP_USER" "$APP_HOME/pre_update_backups"
STAMP="$(date -u +%Y%m%d-%H%M%S)"
if [[ -f "$APP_DIR/backend/grievance.db" ]]; then
  sudo -u "$APP_USER" "$APP_DIR/backend/.venv/bin/python" -c "
from pathlib import Path
import sys
sys.path.insert(0, '$APP_DIR/deploy')
from backup_to_s3 import create_backup_archive
res = create_backup_archive(
    Path('$APP_HOME/pre_update_backups/pre-update-$STAMP.tar.gz'),
    Path('$APP_DIR/backend/grievance.db'),
    Path('$APP_DIR/backend/chroma_db'),
    Path('$APP_DIR/backend/uploads'),
)
print('Local pre-update snapshot:', res['archive_path'], res['size_bytes'], 'bytes')
"
fi
if grep -qE '^S3_BACKUP_BUCKET=[^[:space:]]+' "$ENV_FILE" 2>/dev/null; then
  sudo -u "$APP_USER" "$APP_DIR/deploy/backup_to_s3.sh" || echo "WARNING: S3 pre-update backup failed; local snapshot kept."
fi

echo "==> [2/6] Pulling latest code on branch $BRANCH..."
sudo -u "$APP_USER" git -C "$APP_DIR" fetch origin --prune
sudo -u "$APP_USER" git -C "$APP_DIR" checkout "$BRANCH"
sudo -u "$APP_USER" git -C "$APP_DIR" pull --ff-only origin "$BRANCH"
chmod +x "$APP_DIR/deploy/setup.sh" "$APP_DIR/deploy/update.sh" "$APP_DIR/deploy/backup_to_s3.sh"
mkdir -p "$APP_DIR/backend/uploads" "$APP_DIR/backend/chroma_db"
chown -R "$APP_USER:$APP_USER" "$APP_DIR/backend/uploads" "$APP_DIR/backend/chroma_db"

echo "==> [3/6] Updating Python packages..."
sudo -u "$APP_USER" "$APP_DIR/backend/.venv/bin/pip" install -r "$APP_DIR/backend/requirements.txt"

echo "==> [4/6] Running database migrations..."
cd "$APP_DIR/backend"
sudo -u "$APP_USER" bash -c '
  set -e
  if [[ -f grievance.db ]]; then
    cur=$(.venv/bin/alembic current 2>/dev/null || true)
    if [[ -z "$cur" ]]; then
      .venv/bin/alembic stamp 0001_initial
    fi
  fi
  .venv/bin/alembic upgrade head
'

echo "==> [5/6] Syncing Nginx and systemd unit files..."
cp "$APP_DIR/deploy/nginx-samadhan.conf" /etc/nginx/sites-available/samadhan
ln -sf /etc/nginx/sites-available/samadhan /etc/nginx/sites-enabled/samadhan
nginx -t
systemctl reload nginx

cp "$APP_DIR/deploy/samadhan-backend.service" /etc/systemd/system/samadhan-backend.service
cp "$APP_DIR/deploy/samadhan-worker.service" /etc/systemd/system/samadhan-worker.service
cp "$APP_DIR/deploy/samadhan-backup.service" /etc/systemd/system/samadhan-backup.service
cp "$APP_DIR/deploy/samadhan-backup.timer" /etc/systemd/system/samadhan-backup.timer
systemctl daemon-reload
systemctl enable samadhan-backup.timer
systemctl start samadhan-backup.timer

echo "==> [6/6] Restarting backend and worker services..."
systemctl restart samadhan-backend.service
systemctl restart samadhan-worker.service

for i in $(seq 1 15); do
  if curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
    echo "SUCCESS: Updated to $(sudo -u "$APP_USER" git -C "$APP_DIR" rev-parse --short HEAD) and verified /api/health."
    exit 0
  fi
  sleep 2
done

echo "ERROR: Backend failed health check after update. Check: journalctl -u samadhan-backend -n 100" >&2
exit 1
