#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu 24.04 server for Frolls. Run as root:
#
#   bash setup-server.sh <domain> <git clone url>
#
# Installs PostgreSQL, Caddy, Python and Node; creates the `frolls` user, database and folders;
# writes backend/.env.production with a random database password; builds and starts the app
# (deploy/frolls.service) and the nightly backup (deploy/frolls-backup.timer). Point the
# domain's DNS A record at the server first, or Caddy cannot get the HTTPS certificate.
# Later versions: `sudo -u frolls python3 scripts/publish.py` from /opt/frolls (docs/deploy.md).
set -euo pipefail

DOMAIN=${1:?usage: setup-server.sh <domain> <git clone url>}
REPO=${2:?usage: setup-server.sh <domain> <git clone url>}
APP=/opt/frolls
DATA=/var/lib/frolls

apt-get update
apt-get install -y ca-certificates curl git python3 python3-venv postgresql caddy ufw
if ! command -v node >/dev/null || [ "$(node -p 'process.versions.node.split(".")[0]')" -lt 22 ]; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
  apt-get install -y nodejs
fi

id frolls >/dev/null 2>&1 || useradd --system --create-home --home-dir /home/frolls --shell /bin/bash frolls
install -d -o frolls -g frolls "$APP" "$DATA" "$DATA/uploads" "$DATA/backups"
[ -d "$APP/.git" ] || sudo -u frolls git clone "$REPO" "$APP"

# Database: a password only this machine knows; CREATEDB for the nightly restore test.
if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='frolls'" | grep -q 1; then
  DB_PASSWORD=$(openssl rand -hex 24)
  sudo -u postgres psql -c "CREATE ROLE frolls LOGIN CREATEDB PASSWORD '$DB_PASSWORD'"
  sudo -u postgres createdb -O frolls frolls
  sed -e "s|https://frolls.example.com|https://$DOMAIN|g" \
      -e "s|frolls:CHANGE-ME@|frolls:$DB_PASSWORD@|" \
      "$APP/backend/.env.production.example" > "$APP/backend/.env.production"
  chown frolls:frolls "$APP/backend/.env.production"
  chmod 600 "$APP/backend/.env.production"
fi

sudo -u frolls python3 -m venv "$APP/backend/.venv"
sudo -u frolls "$APP/backend/.venv/bin/python" -m pip install -q -e "$APP/backend"
sudo -u frolls bash -c "cd $APP && backend/.venv/bin/python scripts/publish.py --no-pull --no-restart"

# The publish script restarts the service; that one command needs no password.
echo "frolls ALL=(root) NOPASSWD: /usr/bin/systemctl restart frolls" > /etc/sudoers.d/frolls
chmod 440 /etc/sudoers.d/frolls

install -m 644 "$APP/deploy/frolls.service" "$APP/deploy/frolls-backup.service" \
  "$APP/deploy/frolls-backup.timer" /etc/systemd/system/
sed "s|frolls.example.com|$DOMAIN|" "$APP/deploy/Caddyfile" > /etc/caddy/Caddyfile
systemctl daemon-reload
systemctl enable --now frolls frolls-backup.timer
systemctl reload caddy

ufw allow OpenSSH
ufw allow 80,443/tcp
ufw --force enable

echo "Frolls is starting on https://$DOMAIN (check: curl -s https://$DOMAIN/health)"
