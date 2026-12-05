#!/bin/sh
# Removes the rack monitor from the Raspberry Pi.
#
#   sudo sh uninstall.sh            remove the services, programs and agent plugin;
#                                   keeps /etc/rack-monitor and /opt/pyenergenie
#   sudo sh uninstall.sh --purge    also remove /etc/rack-monitor and the rackmon user
set -eu

[ "$(id -u)" -eq 0 ] || { echo "Run as root:  sudo sh uninstall.sh" >&2; exit 1; }

PURGE=0
if [ "${1:-}" = "--purge" ]; then
    PURGE=1
fi

for unit in rack-display rack-energenie rack-dht22; do
    systemctl disable --now "$unit.service" >/dev/null 2>&1 || true
    rm -f "/etc/systemd/system/$unit.service"
done
systemctl daemon-reload

rm -f /etc/tmpfiles.d/rack-monitor.conf
rm -rf /opt/rack-monitor /run/rack-monitor
rm -f /usr/lib/check_mk_agent/plugins/rack_monitor

if [ "$PURGE" -eq 1 ]; then
    rm -rf /etc/rack-monitor
    if id rackmon >/dev/null 2>&1; then
        userdel rackmon
    fi
fi

echo "Removed the rack monitor services, programs and Check_MK agent plugin."
if [ "$PURGE" -eq 0 ]; then
    echo "Kept /etc/rack-monitor (your settings). Use --purge to remove it and the rackmon user."
fi
if [ -d /opt/pyenergenie ]; then
    echo "Left /opt/pyenergenie in place (it may be used by other things); delete it by hand if unused."
fi
echo "The server-side plugin (rack_monitor.py) is on the Checkmk server and must be removed there."
