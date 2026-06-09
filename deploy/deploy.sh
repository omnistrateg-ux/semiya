#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# Деплой «Семейной ячейки» на VPS одной командой (идемпотентно, можно повторять).
#
#   ./deploy/deploy.sh [user@host] [домен]
#
# По умолчанию: root@176.126.166.94 (Hoster.kg, Бишкек) и домен sslip.io,
# который указывает на IP сервера без настройки DNS.
# Требования к серверу: Ubuntu/Debian, доступ по SSH-ключу.
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

SERVER="${1:-root@176.126.166.94}"
HOST_IP="${SERVER#*@}"
DOMAIN="${2:-${HOST_IP//./-}.sslip.io}"
SRC_DIR="$(cd "$(dirname "$0")/.." && pwd)"

echo "── Сервер: $SERVER"
echo "── Домен:  https://$DOMAIN"

echo "── [1/6] Проверка SSH…"
ssh -o ConnectTimeout=10 "$SERVER" "echo ok: \$(hostname) \$(. /etc/os-release && echo \$PRETTY_NAME)"

echo "── [2/6] Системные пакеты (python, caddy, sqlite, rsync)…"
ssh "$SERVER" bash -s <<'EOSYS'
set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-pip sqlite3 rsync curl debian-keyring debian-archive-keyring apt-transport-https >/dev/null
if ! command -v caddy >/dev/null; then
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key | gpg --yes --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -qq && apt-get install -y -qq caddy >/dev/null
fi
id -u semiya >/dev/null 2>&1 || useradd --system --create-home --home-dir /opt/semiya --shell /usr/sbin/nologin semiya
mkdir -p /opt/semiya/app /opt/semiya/data /opt/semiya/backups
EOSYS

echo "── [3/6] Код → сервер (rsync)…"
rsync -az --delete \
  --exclude '.git' --exclude '.venv' --exclude '__pycache__' \
  --exclude '*.db' --exclude '*.db-*' --exclude '.pytest_cache' \
  "$SRC_DIR/" "$SERVER:/opt/semiya/app/"

echo "── [4/6] Окружение, зависимости, секреты, миграции…"
ssh "$SERVER" bash -s "$DOMAIN" <<'EOAPP'
set -e
DOMAIN="$1"
cd /opt/semiya
[ -d venv ] || python3 -m venv venv
./venv/bin/pip install -q --upgrade pip
./venv/bin/pip install -q -e ./app

# .env создаётся один раз: секреты при повторном деплое не перезаписываются.
if [ ! -f .env ]; then
  cat > .env <<EOF
FAMILY_CELL_DATABASE_URL=sqlite:////opt/semiya/data/family_cell.db
FAMILY_CELL_JWT_SECRET=$(head -c 32 /dev/urandom | base64)
FAMILY_CELL_BASE_URL=https://$DOMAIN
FAMILY_CELL_MEDIA_DIR=/opt/semiya/data/media
FAMILY_CELL_VAPID_SUBJECT=mailto:admin@$DOMAIN
EOF
  # VAPID-ключи для Web Push (генерируются один раз).
  ./venv/bin/python app/scripts/gen_vapid.py >> .env
  chmod 600 .env
fi
# base_url обновляем при каждом деплое (на случай смены домена).
sed -i "s|^FAMILY_CELL_BASE_URL=.*|FAMILY_CELL_BASE_URL=https://$DOMAIN|" .env

cd app && set -a && . ../.env && set +a && ../venv/bin/python -m alembic upgrade head
chown -R semiya:semiya /opt/semiya
EOAPP

echo "── [5/6] systemd + Caddy (HTTPS) + бэкапы…"
ssh "$SERVER" bash -s "$DOMAIN" <<'EOSRV'
set -e
DOMAIN="$1"
cp /opt/semiya/app/deploy/semiya.service /etc/systemd/system/semiya.service
sed "s/{DOMAIN}/$DOMAIN/" /opt/semiya/app/deploy/Caddyfile.tmpl > /etc/caddy/Caddyfile
install -m 755 /opt/semiya/app/deploy/backup.sh /opt/semiya/backup.sh
( crontab -l 2>/dev/null | grep -v semiya/backup.sh; echo "20 3 * * * /opt/semiya/backup.sh" ) | crontab -
systemctl daemon-reload
systemctl enable --now semiya
systemctl restart semiya
systemctl reload caddy || systemctl restart caddy
EOSRV

echo "── [6/6] Проверка…"
sleep 3
ssh "$SERVER" "systemctl is-active semiya caddy && curl -s http://127.0.0.1:8001/health"
echo
echo "✅ Готово: https://$DOMAIN"
echo "   Логи:  ssh $SERVER journalctl -u semiya -f"
