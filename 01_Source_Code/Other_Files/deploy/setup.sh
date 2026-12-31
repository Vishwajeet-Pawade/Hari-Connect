#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
  echo "ERROR: Run setup.sh as root or with sudo." >&2
  exit 1
fi

APP_USER="${APP_USER:-samadhan}"
APP_HOME="${APP_HOME:-/opt/samadhan}"
APP_DIR="${APP_DIR:-$APP_HOME/app}"
BRANCH="${BRANCH:-main}"
REPO_URL="${REPO_URL:-}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOCAL_REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "==> [1/7] Installing Ubuntu system dependencies..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y python3 python3-venv python3-pip nginx git sqlite3 build-essential curl

echo "==> [2/7] Creating system user ($APP_USER) and app directory ($APP_DIR)..."
if ! id -u "$APP_USER" >/dev/null 2>&1; then
  useradd --system --create-home --home-dir "$APP_HOME" --shell /usr/sbin/nologin "$APP_USER"
fi
mkdir -p "$APP_DIR"

if [[ ! -d "$APP_DIR/.git" ]]; then
  if [[ -n "$REPO_URL" ]]; then
    git clone --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
  elif [[ -d "$LOCAL_REPO_ROOT/.git" && "$LOCAL_REPO_ROOT" != "$APP_DIR" ]]; then
    rm -rf "$APP_DIR"
    cp -a "$LOCAL_REPO_ROOT" "$APP_DIR"
  else
    echo "ERROR: Set REPO_URL or run setup.sh from inside the cloned git repository." >&2
    exit 1
  fi
fi

mkdir -p "$APP_DIR/backend/uploads" "$APP_DIR/backend/chroma_db"
chmod +x "$APP_DIR/deploy/setup.sh" "$APP_DIR/deploy/update.sh" "$APP_DIR/deploy/backup_to_s3.sh"
chown -R "$APP_USER:$APP_USER" "$APP_HOME"

echo "==> [3/7] Creating Python virtual environment and installing backend dependencies..."
sudo -u "$APP_USER" python3 -m venv "$APP_DIR/backend/.venv"
sudo -u "$APP_USER" "$APP_DIR/backend/.venv/bin/pip" install --upgrade pip
sudo -u "$APP_USER" "$APP_DIR/backend/.venv/bin/pip" install -r "$APP_DIR/backend/requirements.txt"

echo "==> [4/7] Preparing backend/.env..."
ENV_FILE="$APP_DIR/backend/.env"
if [[ ! -f "$ENV_FILE" ]]; then
  cp "$APP_DIR/backend/.env.example" "$ENV_FILE"
  chown "$APP_USER:$APP_USER" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  echo "NOTICE: Created $ENV_FILE from .env.example."
fi

echo "==> [5/7] Configuring Nginx reverse proxy..."
cp "$APP_DIR/deploy/nginx-samadhan.conf" /etc/nginx/sites-available/samadhan
ln -sf /etc/nginx/sites-available/samadhan /etc/nginx/sites-enabled/samadhan
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl enable nginx
systemctl reload nginx

echo "==> [6/7] Installing systemd backend, worker, and daily S3 backup services..."
cp "$APP_DIR/deploy/samadhan-backend.service" /etc/systemd/system/samadhan-backend.service
cp "$APP_DIR/deploy/samadhan-worker.service" /etc/systemd/system/samadhan-worker.service
cp "$APP_DIR/deploy/samadhan-backup.service" /etc/systemd/system/samadhan-backup.service
cp "$APP_DIR/deploy/samadhan-backup.timer" /etc/systemd/system/samadhan-backup.timer
systemctl daemon-reload
systemctl enable samadhan-backend.service samadhan-worker.service samadhan-backup.timer

echo "==> [7/7] Checking configuration & running initial migrations..."
if grep -qE "your_admin_pbkdf2_hash_here|your_developer_pbkdf2_hash_here" "$ENV_FILE"; then
  echo ""
  echo "============================================================================"
  echo "ACTION REQUIRED BEFORE STARTING SERVICES:"
  echo "Edit $ENV_FILE and set real values for:"
  echo "  - ADMIN_USERNAME / ADMIN_PASSWORD_HASH (generate via auth.hash_password)"
  echo "  - DEV_USERNAME / DEV_PASSWORD_HASH"
  echo "  - GEMINI_API_KEY, CORS_ORIGINS, PUBLIC_TRACKING_URL, S3_BACKUP_BUCKET"
  echo "Then run:"
  echo "  sudo $APP_DIR/deploy/update.sh $BRANCH"
  echo "============================================================================"
  exit 0
fi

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

systemctl restart samadhan-backend.service samadhan-worker.service
systemctl start samadhan-backup.timer

echo "Checking backend health..."
for i in $(seq 1 15); do
  if curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
    echo "SUCCESS: SamadhanAI backend is healthy on 127.0.0.1:8000 (proxied by Nginx on :80)."
    exit 0
  fi
  sleep 2
done

echo "ERROR: Backend failed health check. Inspect logs with: journalctl -u samadhan-backend -n 100" >&2
exit 1
