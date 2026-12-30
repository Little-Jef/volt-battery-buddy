#!/bin/sh
# Installs (or removes) the startup service that sets the charge limit again.
# Usage:  sudo sh install_service.sh 100|80|70|auto     or:  sudo sh install_service.sh remove
set -e
here=$(dirname "$(readlink -f "$0")")
unit=/etc/systemd/system/volt-charge-limit.service
[ "$(id -u)" = 0 ] || { echo "This needs admin rights."; exit 1; }
case "$1" in
    remove)
        systemctl disable volt-charge-limit.service || true
        rm -f "$unit" /etc/volt-charge-limit /usr/local/lib/volt/battery_limit.py
        rmdir /usr/local/lib/volt 2>/dev/null || true
        systemctl daemon-reload
        echo "Removed. The current limit stays until the next restart."
        exit 0 ;;
    100|80|70|auto) ;;
    *) sed -n '2,3p' "$0"; exit 1 ;;
esac
# A copy only root can change, because it runs as root without asking.
install -d -o root -g root -m 755 /usr/local/lib/volt
install -o root -g root -m 755 "$here/src/volt_buddy/power/battery_limit.py" /usr/local/lib/volt/battery_limit.py
install -o root -g root -m 644 "$here/volt-charge-limit.service" "$unit"
echo "$1" > /etc/volt-charge-limit
chmod 644 /etc/volt-charge-limit
systemctl daemon-reload
systemctl enable volt-charge-limit.service
systemctl restart volt-charge-limit.service
echo "Installed."
