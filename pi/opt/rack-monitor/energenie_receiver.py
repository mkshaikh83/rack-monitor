#!/usr/bin/env python3
"""Receive Energenie Mi|Home radio messages and save each sensor's readings.

Every sensor that reports gets a file named energenie_<sensor id> in the data
directory, one "<name> <value> <unit>" line per record, for example:

    REAL_POWER 142 W

The OLED display and the Check_MK agent plugin read those files.
"""

import os
import sys
import time

# The pyenergenie library lives outside /opt/rack-monitor; add it to the path.
_src = os.environ.get("PYENERGENIE_SRC")
if _src and _src not in sys.path:
    sys.path.insert(0, _src)

from energenie import Registry, Devices, OpenThings, radio  # noqa: E402

from rack_common import (DATA_DIR, energenie_file, get_logger,  # noqa: E402
                         install_signal_handlers, write_atomic)

log = get_logger("energenie")


def format_records(records):
    """Turn decoded records into 'name value unit' lines."""
    return ["%s %s %s" % (rec["paramname"], rec.get("value"), rec["paramunit"])
            for rec in records]


def handle_message(msg):
    header = msg["header"]
    sensor_id = hex(header["sensorid"])
    lines = format_records(msg["recs"])

    log.debug("mfrid=%s prodid=%s sensorid=%s: %s",
              hex(header["mfrid"]), hex(header["productid"]), sensor_id, "; ".join(lines))

    # Messages without records (e.g. join requests) carry no readings, so keep
    # the previous values instead of overwriting them with nothing.
    if lines:
        write_atomic(energenie_file(sensor_id), "\n".join(lines) + "\n")


def receive_loop():
    radio.receiver()
    while True:
        if not radio.is_receive_waiting():
            time.sleep(0.05)       # do not spin a CPU core at 100%
            continue

        payload = radio.receive()
        try:
            decoded = OpenThings.decode(payload)
        except OpenThings.OpenThingsException as e:
            log.warning("could not decode payload: %s", e)
            continue

        handle_message(decoded)
        Registry.update(decoded)   # keeps pyenergenie's list of known devices current


def main():
    install_signal_handlers()
    log.info("starting: writing sensor files to %s", DATA_DIR)
    radio.init()
    OpenThings.init(Devices.CRYPT_PID)
    try:
        receive_loop()
    finally:
        radio.finished()


if __name__ == "__main__":
    main()
