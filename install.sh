#!/bin/sh
# Installs or updates Deltaboard (unofficial) on Debian, Raspberry Pi OS or Ubuntu.
#   sudo ./install.sh              install or update, then guided setup if needed
#   sudo ./install.sh --uninstall  remove everything, asks before deleting settings and history
set -eu

APP=/opt/deltaboard
DATA=/var/lib/deltaboard
UNIT=/etc/systemd/system/deltaboard.service
CLI=/usr/local/bin/deltaboard
NAME=deltaboard
HERE=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)

die() { echo "$*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "Please run with sudo: sudo ./install.sh"
command -v systemctl >/dev/null || die "systemd is required. Without it, use Docker."

if [ "${1:-}" = "--uninstall" ]; then
  systemctl disable --now "$NAME" 2>/dev/null || true
  rm -f "$UNIT" "$CLI"
  rm -rf "$APP"
  systemctl daemon-reload
  if [ -d "$DATA" ]; then
    printf 'Also delete settings and history in %s? [y/N] ' "$DATA"
    read -r answer || answer=n
    case "$answer" in [yYjJ]*) rm -rf "$DATA" ;; *) echo "Kept: $DATA" ;; esac
  fi
  if [ ! -d "$DATA" ] && id "$NAME" >/dev/null 2>&1; then userdel "$NAME"; fi
  echo "Removed."
  exit 0
fi
[ $# = 0 ] || die "Unknown option: $1"
[ "$HERE" != "$APP" ] || die "Please run install.sh from the downloaded folder, not from $APP."

command -v apt-get >/dev/null || die "This script needs apt (Debian, Raspberry Pi OS, Ubuntu). Otherwise use Docker."
tries=0
until apt-get update -qq; do # right after booting the system often updates itself and holds the lock
  tries=$((tries + 1))
  [ "$tries" -lt 12 ] || die "apt-get update failed, see above."
  echo "Trying again in 10 seconds ..."
  sleep 10
done
DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 install -y -qq python3 python3-venv bluez dbus >/dev/null
python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' ||
  die "Python 3.12 or newer is required, found $(python3 -V). Update the system (Debian 13, Ubuntu 24.04) or use Docker."

id "$NAME" >/dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin "$NAME"
systemctl stop "$NAME" 2>/dev/null || true
mkdir -p "$APP"
rm -rf "$APP/deltaboard" "$APP/venv"
cp -r "$HERE/deltaboard" "$HERE/requirements.txt" "$HERE/LICENSE" "$HERE/NOTICE" "$HERE/install.sh" "$APP/"
find "$APP/deltaboard" -name __pycache__ -prune -exec rm -rf {} +
chmod -R u=rwX,go=rX "$APP"
python3 -m venv "$APP/venv"
"$APP/venv/bin/pip" install -q --disable-pip-version-check -r "$APP/requirements.txt"
install -d -o "$NAME" -g "$NAME" -m 700 "$DATA"
install -m 644 "$HERE/deltaboard.service" "$UNIT"

cat > "$CLI" <<'SCRIPT'
#!/bin/sh
# deltaboard setup | uninstall | log
set -eu
case "${1:-}" in
  log) exec journalctl -u deltaboard -n 50 -f ;;
  setup|uninstall) [ "$(id -u)" = 0 ] || { echo "Please run with sudo." >&2; exit 1; } ;;
  *) echo "Usage: deltaboard setup | uninstall | log"; exit 1 ;;
esac
[ "$1" = setup ] || { cd /; sh /opt/deltaboard/install.sh --uninstall; exit; }
systemctl stop deltaboard # it would hold the only Bluetooth connection
cd /opt/deltaboard
code=0
runuser -u deltaboard -- venv/bin/python -B -m deltaboard setup || code=$?
if [ -f /var/lib/deltaboard/config.json ]; then systemctl start deltaboard; fi
exit "$code"
SCRIPT
chmod 755 "$CLI"

systemctl daemon-reload
systemctl enable -q "$NAME"
if [ -f "$DATA/config.json" ]; then
  systemctl start "$NAME"
  echo "Updated."
else
  "$CLI" setup || die "Installed, but not set up yet. Continue later with: sudo deltaboard setup"
fi
echo "Open in the browser: http://$(hostname -I | cut -d' ' -f1):8080"
