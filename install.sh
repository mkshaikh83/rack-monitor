#!/bin/sh
# Installs the rack monitor on the Raspberry Pi. Safe to run again to upgrade;
# an existing /etc/rack-monitor/rack-monitor.conf is never overwritten.
#
#   sudo ./install.sh
#   sudo PYTHON=/usr/bin/python2 ./install.sh     # force a particular Python
set -eu

[ "$(id -u)" -eq 0 ] || { echo "Run as root:  sudo ./install.sh" >&2; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd)
SRC="$HERE/pi"

if [ ! -d "$SRC/opt/rack-monitor" ]; then
    echo "Cannot find $SRC/opt/rack-monitor." >&2
    echo "install.sh must sit next to the 'pi' folder from the zip, like this:" >&2
    echo "  rack-monitor/install.sh  rack-monitor/pi/...  rack-monitor/server/..." >&2
    echo "Unzip the whole archive and run it from inside the rack-monitor folder." >&2
    exit 1
fi

# Use the Python that already has the Adafruit libraries installed.
PYTHON=${PYTHON:-}
if [ -z "$PYTHON" ]; then
    for p in python3 python python2; do
        if command -v "$p" >/dev/null 2>&1 && "$p" -c 'import Adafruit_DHT' >/dev/null 2>&1; then
            PYTHON=$(command -v "$p")
            break
        fi
    done
fi
[ -n "$PYTHON" ] || { echo "No Python with Adafruit_DHT found. Install it, or set PYTHON=/path/to/python" >&2; exit 1; }
echo "Using Python: $PYTHON"

# Unprivileged user for the display service.
id rackmon >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin rackmon

install -d -m 755 /opt/rack-monitor /etc/rack-monitor
install -m 644 "$SRC"/opt/rack-monitor/*.py /opt/rack-monitor/

if [ -f /etc/rack-monitor/rack-monitor.conf ]; then
    echo "Keeping existing /etc/rack-monitor/rack-monitor.conf"
else
    install -m 644 "$SRC/etc/rack-monitor/rack-monitor.conf" /etc/rack-monitor/rack-monitor.conf
fi

# The Energenie radio library. Kept in a root-owned folder (not a home folder)
# because the receiver service runs as root and must not execute code that a
# normal user can edit. Downloaded here only if the configured path is missing.
CONFIGURED_SRC=$(. /etc/rack-monitor/rack-monitor.conf; echo "${PYENERGENIE_SRC:-}")
if [ ! -d "$CONFIGURED_SRC/energenie" ]; then
    if [ "$CONFIGURED_SRC" = "/opt/pyenergenie/src" ] && command -v git >/dev/null 2>&1; then
        echo "Downloading pyenergenie to /opt/pyenergenie ..."
        git clone --depth 1 https://github.com/whaleygeek/pyenergenie.git /opt/pyenergenie \
            || echo "WARNING: could not download pyenergenie; see README.md" >&2
    else
        echo "WARNING: PYENERGENIE_SRC ($CONFIGURED_SRC) does not contain the 'energenie' package." >&2
        echo "         Install pyenergenie there (see README.md) or fix the path in /etc/rack-monitor/rack-monitor.conf" >&2
    fi
fi

install -m 644 "$SRC/etc/tmpfiles.d/rack-monitor.conf" /etc/tmpfiles.d/rack-monitor.conf
systemd-tmpfiles --create /etc/tmpfiles.d/rack-monitor.conf

for unit in rack-dht22 rack-energenie rack-display; do
    sed "s|@PYTHON@|$PYTHON|" "$SRC/etc/systemd/system/$unit.service" > "/etc/systemd/system/$unit.service"
    chmod 644 "/etc/systemd/system/$unit.service"
done

# Check_MK agent plugin.
PLUGINS=/usr/lib/check_mk_agent/plugins
if [ -d "$PLUGINS" ]; then
    install -m 755 "$SRC/usr/lib/check_mk_agent/plugins/rack_monitor" "$PLUGINS/rack_monitor"
else
    echo "WARNING: $PLUGINS not found - install the Check_MK agent, then copy the plugin by hand." >&2
fi

systemctl daemon-reload
systemctl enable --now rack-dht22.service rack-energenie.service rack-display.service

echo
echo "Installed. Check the services with:"
echo "  systemctl status rack-dht22 rack-energenie rack-display"
echo "  journalctl -u rack-dht22 -u rack-energenie -u rack-display -f"
echo "Then install the server plugin on the Check_MK server: server/v2 for Checkmk 2.4+,"
echo "server/v1 for 2.0-2.3 (see README.md)."
