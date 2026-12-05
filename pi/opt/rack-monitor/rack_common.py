"""Helpers shared by the rack monitor scripts.

Settings come from environment variables, which systemd fills in from
/etc/rack-monitor/rack-monitor.conf. Works on Python 2.7 and 3.
"""

import logging
import os
import signal
import sys
import time

DATA_DIR = os.environ.get("RACK_DATA_DIR", "/run/rack-monitor")
TEMPERATURE_FILE = os.path.join(DATA_DIR, "temperature")
HUMIDITY_FILE = os.path.join(DATA_DIR, "humidity")


def env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def get_logger(name):
    """Log to stderr; systemd stores it in the journal with timestamps."""
    level = getattr(logging, os.environ.get("RACK_LOG_LEVEL", "INFO").upper(), logging.INFO)
    logging.basicConfig(stream=sys.stderr, level=level,
                        format="%(name)s: %(levelname)s: %(message)s")
    return logging.getLogger(name)


def install_signal_handlers():
    """Turn SIGTERM (systemctl stop) into a normal exit so cleanup code runs."""
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(0))


def energenie_file(sensor_id):
    """Path of the data file for an Energenie sensor, e.g. .../energenie_0x354."""
    try:
        sensor_id = hex(int(str(sensor_id), 0))
    except ValueError:
        sensor_id = str(sensor_id)
    return os.path.join(DATA_DIR, "energenie_" + sensor_id)


def write_atomic(path, text):
    """Replace a file in one step so readers never see it empty or half-written."""
    if not os.path.isdir(DATA_DIR):
        os.makedirs(DATA_DIR)
    tmp_path = "%s.tmp%d" % (path, os.getpid())
    with open(tmp_path, "w") as f:
        f.write(text)
    os.rename(tmp_path, path)


def file_age(path):
    """Seconds since the file was last updated, or None if it does not exist."""
    try:
        return time.time() - os.path.getmtime(path)
    except OSError:
        return None


def read_first_line(path, max_age=None):
    """First line of a file, or None if missing, empty or older than max_age."""
    age = file_age(path)
    if age is None or (max_age is not None and age > max_age):
        return None
    try:
        with open(path) as f:
            return f.readline().strip() or None
    except IOError:
        return None
